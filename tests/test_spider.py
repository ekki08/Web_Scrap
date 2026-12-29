import csv
import json
import os
import re

from core.Logger_manager import LoggerManager
from core.storage import Storage
from spiders.keyword_spider import KeywordSpider, file_label, main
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
    saved = [f for f in os.listdir(storage.today_dir) if f.endswith(".csv")]
    with open(os.path.join(storage.today_dir, saved[0]), encoding="utf-8", newline="") as f:
        assert next(csv.DictReader(f))["url"] == "https://news.com/a"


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


def saved_files(tmp_path, keywords, **options):
    """Run a one-page crawl; return {file name without the time: keywords inside}."""
    pages = {"https://news.com/": "<p>Trump spoke about the interest rate.</p>"}
    logger = LoggerManager(name="test_files", base_dir=str(tmp_path / "logs"))
    storage = Storage(base_dir=str(tmp_path / "out"), day="2026-01-01")
    spider = KeywordSpider(keywords, urls=["https://news.com/"], logger=logger, storage=storage,
                           request_manager=FakeRequestManager(pages), **options)
    spider.run()
    logger.close()

    result = {}
    for name in os.listdir(storage.today_dir):
        if name.startswith("_"):
            continue
        with open(os.path.join(storage.today_dir, name), encoding="utf-8", newline="") as f:
            rows = json.load(f) if name.endswith(".json") else list(csv.DictReader(f))
        result[re.sub(r"_\d{6}\.", ".", name)] = [row["keyword"] for row in rows]
    return result


def test_one_keyword_names_the_file(tmp_path):
    assert saved_files(tmp_path, "Trump") == {"trump.csv": ["Trump"]}


def test_several_keywords_share_one_file(tmp_path):
    assert saved_files(tmp_path, ["Trump", "interest rate", "oil"]) == {
        "mentions.csv": ["Trump", "interest rate"]}


def test_json_copy_is_optional(tmp_path):
    assert saved_files(tmp_path, "Trump", save_json=True) == {
        "trump.csv": ["Trump"], "trump.json": ["Trump"]}


def test_split_gives_one_file_per_keyword(tmp_path):
    # "oil" was never found, so it has no file.
    assert saved_files(tmp_path, ["Trump", "interest rate", "oil"], split_files=True) == {
        "trump.csv": ["Trump"], "interest_rate.csv": ["interest rate"]}


def test_page_limit_is_shared_between_sites(tmp_path):
    pages = {}
    for site in ("https://a.com", "https://b.com", "https://c.com"):
        pages[site + "/"] = "".join(f'<a href="/{i}">x</a>' for i in range(20))
        pages.update({f"{site}/{i}": "<p>gold</p>" for i in range(20)})
    rm = FakeRequestManager(pages, blocked={"https://a.com/0"})
    logger = LoggerManager(name="test_share", base_dir=str(tmp_path / "logs"))
    spider = KeywordSpider("gold", urls=["https://a.com/", "https://b.com/", "https://c.com/"],
                           logger=logger, storage=Storage(base_dir=str(tmp_path / "out"), day="2026-01-01"),
                           request_manager=rm)
    spider.run(max_pages=12)
    logger.close()

    summary = spider.site_summary()
    assert sum(n["ok"] for n in summary.values()) == 12
    assert all(3 <= n["ok"] <= 5 for n in summary.values())
    assert summary["a.com"]["blocked"] == 1
    assert summary["b.com"]["matched"] == summary["b.com"]["ok"] - 1  # all but the homepage


def test_topic_wordings_and_recheck_when_they_change(tmp_path):
    pages = {"https://news.com/": "<p>The Federal Reserve met.</p>"}

    def crawl(match):
        rm = FakeRequestManager(pages)
        logger = LoggerManager(name="test_topic", base_dir=str(tmp_path / "logs"))
        spider = KeywordSpider([{"name": "Fed", "match": match}], urls=["https://news.com/"],
                               logger=logger, request_manager=rm,
                               storage=Storage(base_dir=str(tmp_path / "out"), day="2026-01-01"))
        data = spider.run()
        logger.close()
        return [d["keyword"] for d in data], len(rm.fetched)

    assert crawl(["Fed"]) == ([], 1)
    assert crawl(["Fed"]) == ([], 0)                       # already checked today
    assert crawl(["Fed", "Federal Reserve"]) == (["Fed"], 1)  # new wording -> checked again


def test_keyword_option_uses_wordings_from_config(tmp_path, monkeypatch):
    config = tmp_path / "k.json"
    config.write_text(json.dumps({"keywords": [{"name": "Fed", "match": ["Federal Reserve"]}, "oil"]}))
    used = {}
    logger = LoggerManager(name="test_cli", base_dir=str(tmp_path / "logs"))
    monkeypatch.setattr("spiders.keyword_spider.LoggerManager", lambda name: logger)
    monkeypatch.setattr("spiders.keyword_spider.Storage", lambda: Storage(base_dir=str(tmp_path / "out")))
    monkeypatch.setattr(KeywordSpider, "run", lambda self, **kw: used.update(self.topics))
    main(["--config", str(config), "--keyword", "fed", "gold"])
    logger.close()
    assert used == {"Fed": {"match": ["Federal Reserve"], "case_sensitive": False},
                    "gold": {"match": ["gold"], "case_sensitive": False}}


def test_skipped_sections_are_not_followed(tmp_path):
    pages = {"https://news.com/": '<a href="/personal-finance/best-cd-rates-of-2026">g</a><a href="/a">a</a>',
             "https://news.com/a": "<p>gold</p>"}

    def crawl(**options):
        rm = FakeRequestManager(pages)
        logger = LoggerManager(name="test_skip", base_dir=str(tmp_path / "logs"))
        spider = KeywordSpider("gold", urls=["https://news.com/"], logger=logger, request_manager=rm,
                               storage=Storage(base_dir=str(tmp_path / "out"), day="2026-01-01"),
                               skip_paths=["/personal-finance/"], **options)
        spider.run()
        logger.close()
        return rm.fetched

    assert crawl() == ["https://news.com/", "https://news.com/a"]
    assert crawl() == []  # links remembered from the first run are filtered too
