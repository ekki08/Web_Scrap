import csv
from datetime import date

from core.export import export


class FakeCursor:
    def __init__(self, seen):
        self.seen = seen

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params):
        self.seen.append(params)
        self.description = [("crawl_date",), ("title",)]

    def fetchall(self):
        return [(date(2026, 12, 30), "Café, gold")]


class FakeDb:
    def __init__(self):
        self.seen = []

    def connect(self):
        return self

    def cursor(self):
        return FakeCursor(self.seen)


def test_export_writes_both_files(tmp_path):
    db = FakeDb()
    written = export(db, date(2026, 12, 30), out_dir=str(tmp_path))
    assert db.seen == [(date(2026, 12, 30),)] * 2
    assert sorted(p.name for p in tmp_path.iterdir()) == ["articles.csv", "keyword_daily.csv"]
    assert list(written.values()) == [1, 1]
    with open(tmp_path / "articles.csv", encoding="utf-8-sig", newline="") as f:
        assert list(csv.DictReader(f)) == [{"crawl_date": "2026-12-30", "title": "Café, gold"}]
