import json
import os
from datetime import date, datetime

from core.db_storage import PostgresStorage, item_to_row
from core.Logger_manager import LoggerManager
from core.storage import Storage
from spiders.keyword_spider import KeywordSpider
from tests.fakes import FakeRequestManager

ITEM = {"scraped_at": "2026-12-10T09:30:00", "url": "https://news.com/a", "domain": "news.com",
        "title": "A", "keyword": "gold", "count": 3, "paragraphs": ["Gold rose.", "Gold fell."]}


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))

    def executemany(self, sql, rows):
        if self.conn.fail:
            raise RuntimeError("db down")
        self.conn.executed.append((sql, list(rows)))


class FakeConn:
    def __init__(self, fail=False):
        self.executed, self.commits, self.rollbacks, self.closed, self.fail = [], 0, 0, False, fail

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


def make_db(conn):
    return PostgresStorage(dsn="postgresql://test", connect=lambda dsn: conn)


def test_item_to_row():
    row = item_to_row(ITEM)
    assert row[0] == datetime(2026, 12, 10, 9, 30)
    assert row[1] == date(2026, 12, 10)
    assert row[2:7] == ("https://news.com/a", "news.com", "A", "gold", 3)
    assert json.loads(row[7]) == ["Gold rose.", "Gold fell."]


def test_schema_and_upsert():
    conn = FakeConn()
    db = make_db(conn)
    db.ensure_schema()
    assert "CREATE TABLE IF NOT EXISTS keyword_mentions" in conn.executed[0][0]
    assert db.save_items([ITEM, dict(ITEM, url="https://news.com/b")]) == 2
    sql, rows = conn.executed[1]
    assert "ON CONFLICT (url, keyword, scrape_date) DO UPDATE" in sql
    assert len(rows) == 2 and conn.commits == 2
    assert db.save_items([]) == 0
    db.close()
    assert conn.closed


def test_rollback_on_error():
    conn = FakeConn(fail=True)
    try:
        make_db(conn).save_items([ITEM])
        assert False, "should raise"
    except RuntimeError:
        pass
    assert conn.rollbacks == 1 and conn.commits == 0


def _spider(tmp_path, conn):
    pages = {"https://news.com/": '<a href="/a">a</a>', "https://news.com/a": "<p>gold</p>"}
    logger = LoggerManager(name="test_db_spider", base_dir=str(tmp_path / "logs"))
    spider = KeywordSpider("gold", urls=["https://news.com/"], logger=logger,
                           storage=Storage(base_dir=str(tmp_path / "out"), day="2026-01-01"),
                           request_manager=FakeRequestManager(pages), db=make_db(conn))
    return spider, logger


def test_spider_writes_to_db(tmp_path):
    conn = FakeConn()
    spider, logger = _spider(tmp_path, conn)
    spider.run(max_pages=5)
    logger.close()
    assert conn.executed[0][1][0][2] == "https://news.com/a"


def test_db_failure_keeps_files(tmp_path):
    spider, logger = _spider(tmp_path, FakeConn(fail=True))
    spider.run(max_pages=5)
    paths = spider.save_data()
    logger.close()
    assert paths and all(os.path.exists(p) for p in paths)  # files written even though the DB failed


def test_non_utf8_server_error_is_readable():
    raw = "FATAL:  autenticación password falló «postgres»".encode("cp1252")

    def bad_connect(dsn):
        raw.decode("utf-8")  # raises UnicodeDecodeError like psycopg2 on Windows

    db = PostgresStorage(dsn="postgresql://test", connect=bad_connect)
    try:
        db.connect()
        assert False, "should raise"
    except ConnectionError as e:
        assert "«postgres»" in str(e) and "password" in str(e)


def test_pages_without_a_match_are_logged(tmp_path):
    conn = FakeConn()
    spider, logger = _spider(tmp_path, conn)
    spider.run(max_pages=5)
    logger.close()
    sql, rows = conn.executed[-1]
    assert "INSERT INTO crawl_log" in sql
    assert [(r[2], r[4], r[5]) for r in rows] == [
        ("https://news.com/", "gold", "ok"), ("https://news.com/a", "gold", "ok")]
