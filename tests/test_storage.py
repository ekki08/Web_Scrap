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
    first.load_history()
    first.mark_scraped("https://a.com/1", ["Gold"], ["https://a.com/2"])

    same_day = Storage(base_dir=str(tmp_path), day="2026-01-01")
    same_day.load_history()
    assert same_day.is_done("https://a.com/1", ["gold"])           # case-insensitive
    assert same_day.links_for("https://a.com/1") == ["https://a.com/2"]
    assert not same_day.is_done("https://a.com/other", ["gold"])

    next_day = Storage(base_dir=str(tmp_path), day="2026-01-02")
    assert next_day.load_history() == {}


def test_page_is_not_done_for_a_new_keyword(tmp_path):
    s = Storage(base_dir=str(tmp_path), day="2026-01-01")
    s.load_history()
    s.mark_scraped("https://a.com/1", ["gold"], [])
    assert s.is_done("https://a.com/1", ["gold"])
    assert not s.is_done("https://a.com/1", ["gold", "oil"])
    s.mark_scraped("https://a.com/1", ["oil"])                      # links kept when not given
    assert s.is_done("https://a.com/1", ["gold", "oil"])


def test_old_list_format_is_rechecked(tmp_path):
    s = Storage(base_dir=str(tmp_path), day="2026-01-01")
    with open(s.history_path, "w", encoding="utf-8") as f:
        json.dump(["https://a.com/1"], f)
    s.load_history()
    assert not s.is_done("https://a.com/1", ["gold"])
