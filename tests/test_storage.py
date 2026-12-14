import csv
import json

from core.storage import Storage


def test_csv_joins_lists_and_json_roundtrip(tmp_path):
    s = Storage(base_dir=str(tmp_path), day="2026-01-01")
    rows = [{"url": "https://a.com", "paragraphs": ["one", "two"]}]
    csv_path = s.save_csv("out.csv", rows)
    json_path = s.save_json("out.json", rows)

    with open(csv_path, encoding="utf-8") as f:
        assert list(csv.DictReader(f))[0]["paragraphs"] == "one | two"
    with open(json_path, encoding="utf-8") as f:
        assert json.load(f) == rows
    assert s.save_csv("empty.csv", []) is None


def test_daily_history_persists(tmp_path):
    first = Storage(base_dir=str(tmp_path), day="2026-01-01")
    first.load_scraped()
    first.mark_scraped("https://a.com/1")

    same_day = Storage(base_dir=str(tmp_path), day="2026-01-01")
    assert same_day.load_scraped() == {"https://a.com/1"}

    next_day = Storage(base_dir=str(tmp_path), day="2026-01-02")
    assert next_day.load_scraped() == set()
