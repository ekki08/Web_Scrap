import json
import os
import re

from core.Logger_manager import LoggerManager
from core.storage import Storage
from spiders.keyword_spider import KeywordSpider, file_label
from tests.fakes import FakeRequestManager

PAGES = {
    "https://news.com/": '<p>Home</p><a href="/a">a</a><a href="/b">b</a>'
                         '<a href="/private">p</a><a href="https://elsewhere.com/">x</a>',
    "https://news.com/a": "<title>A</title><p>Gold prices rose today.</p>",
    "https://news.com/b": "<p>Nothing relevant.</p>",
    "https://news.com/private": "<p>gold</p>",
}


def make_spider(tmp_path, rm):
    logger = LoggerManager(name="test_spider", base_dir=str(tmp_path / "logs"))
    storage = Storage(base_dir=str(tmp_path / "out"), day="2026-01-01")
    spider = KeywordSpider("gold", urls=["https://news.com/", "bad url"],
                           logger=logger, storage=storage, request_manager=rm)
    return spider, logger, storage


def test_crawl_collects_matches_and_respects_rules(tmp_path):
    rm = FakeRequestManager(PAGES, blocked={"https://news.com/private"})
    spider, logger, storage = make_spider(tmp_path, rm)
    data = spider.run(max_pages=10)
    logger.close()

    assert rm.fetched == ["https://news.com/", "https://news.com/a", "https://news.com/b"]
    assert [d["url"] for d in data] == ["https://news.com/a"]
    assert data[0]["title"] == "A" and data[0]["count"] == 1
    assert spider.stats["blocked_robots"] == 1
    assert spider.stats["invalid"] == 1
    saved = [f for f in os.listdir(storage.today_dir) if f.endswith(".json") and not f.startswith("_")]
    with open(os.path.join(storage.today_dir, saved[0]), encoding="utf-8") as f:
        assert json.load(f)[0]["url"] == "https://news.com/a"


def test_second_run_same_day_skips_scraped_pages(tmp_path):
    spider, logger, _ = make_spider(tmp_path, FakeRequestManager(PAGES))
    spider.run(max_pages=10)
    logger.close()

    rm2 = FakeRequestManager(PAGES)
    spider2, logger2, _ = make_spider(tmp_path, rm2)
    spider2.run(max_pages=10)
    logger2.close()
    assert rm2.fetched == []                       # nothing fetched twice
    assert spider2.stats["skipped_today"] == 4     # start page + the 3 pages it linked to


def test_new_keyword_rechecks_pages_without_recrawl_flag(tmp_path):
    spider, logger, _ = make_spider(tmp_path, FakeRequestManager(PAGES))
    spider.run(max_pages=10)
    logger.close()

    rm2 = FakeRequestManager(PAGES)
    logger2 = LoggerManager(name="test_new_kw", base_dir=str(tmp_path / "logs"))
    spider2 = KeywordSpider(["gold", "relevant"], urls=["https://news.com/"], logger=logger2,
                            storage=Storage(base_dir=str(tmp_path / "out"), day="2026-01-01"),
                            request_manager=rm2)
    data = spider2.run(max_pages=10)
    logger2.close()
    assert len(rm2.fetched) == 4                   # every page re-checked for the new keyword
    assert {d["keyword"] for d in data} == {"gold", "relevant"}


def test_repeat_run_continues_to_new_pages(tmp_path):
    spider, logger, _ = make_spider(tmp_path, FakeRequestManager(PAGES))
    spider.run(max_pages=2)                        # only "/" and "/a"
    logger.close()

    rm2 = FakeRequestManager(PAGES)
    spider2, logger2, _ = make_spider(tmp_path, rm2)
    spider2.run(max_pages=10)
    logger2.close()
    assert rm2.fetched == ["https://news.com/b", "https://news.com/private"]


def test_max_pages_limit(tmp_path):
    rm = FakeRequestManager(PAGES)
    spider, logger, _ = make_spider(tmp_path, rm)
    spider.run(max_pages=2)
    logger.close()
    assert len(rm.fetched) == 2


def test_multiple_keywords_one_crawl(tmp_path):
    pages = {
        "https://news.com/": '<a href="/a">a</a><a href="/b">b</a>',
        "https://news.com/a": "<title>A</title><p>Gold and oil rallied.</p>",
        "https://news.com/b": "<p>Only oil here.</p>",
    }
    rm = FakeRequestManager(pages)
    logger = LoggerManager(name="test_multi", base_dir=str(tmp_path / "logs"))
    spider = KeywordSpider(["gold", "OIL", "gold"], urls=["https://news.com/"], logger=logger,
                           storage=Storage(base_dir=str(tmp_path / "out"), day="2026-01-01"),
                           request_manager=rm)
    data = spider.run(max_pages=10)
    logger.close()

    assert spider.keywords == ["gold", "OIL"]            # duplicate removed
    assert len(rm.fetched) == 3                          # each page fetched once
    assert sorted((d["url"], d["keyword"]) for d in data) == [
        ("https://news.com/a", "OIL"), ("https://news.com/a", "gold"), ("https://news.com/b", "OIL")]


def test_file_label():
    assert file_label("Trump") == "trump"
    assert file_label("Interest Rate") == "interest_rate"
    assert file_label("S&P 500!") == "s_p_500"
    assert file_label("???") == "keyword"


def test_each_keyword_gets_its_own_file(tmp_path):
    pages = {"https://news.com/": "<p>Trump spoke about the interest rate.</p>"}
    logger = LoggerManager(name="test_files", base_dir=str(tmp_path / "logs"))
    storage = Storage(base_dir=str(tmp_path / "out"), day="2026-01-01")
    spider = KeywordSpider(["Trump", "interest rate", "oil"], urls=["https://news.com/"],
                           logger=logger, storage=storage, request_manager=FakeRequestManager(pages))
    spider.run()
    logger.close()

    saved = [f for f in os.listdir(storage.today_dir) if not f.startswith("_")]
    # "oil" was never found, so it has no file.
    assert sorted(re.sub(r"_\d{6}\.", ".", f) for f in saved) == [
        "interest_rate.csv", "interest_rate.json", "trump.csv", "trump.json"]
    trump = next(f for f in saved if re.fullmatch(r"trump_\d{6}\.json", f))
    with open(os.path.join(storage.today_dir, trump), encoding="utf-8") as f:
        assert [item["keyword"] for item in json.load(f)] == ["Trump"]
