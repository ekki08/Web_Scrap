import json
from datetime import date

import pytest

from core.config import clean_keywords, load_config, parse_topics


def write(tmp_path, data, raw=False):
    p = tmp_path / "keywords.json"
    p.write_text(data if raw else json.dumps(data), encoding="utf-8")
    return str(p)


def test_clean_keywords():
    assert clean_keywords([" Trump ", "trump", "", "interest rate"]) == ["Trump", "interest rate"]
    assert clean_keywords("gold") == ["gold"]
    assert clean_keywords(None) == []


def test_load_config_defaults(tmp_path):
    cfg = load_config(write(tmp_path, {"keywords": ["gold"]}))
    assert cfg == {"topics": {"gold": {"match": ["gold"], "case_sensitive": False}}, "start_urls": [], "skip_paths": [], "max_pages": 50, "delay": 1.0,
                   "dashboard_start": date(2000, 1, 1)}


def test_load_config_values(tmp_path):
    cfg = load_config(write(tmp_path, {"keywords": ["a", "b"], "start_urls": ["https://x.com/"],
                                       "max_pages": 5, "delay": 2}))
    assert cfg["max_pages"] == 5 and cfg["delay"] == 2.0 and cfg["start_urls"] == ["https://x.com/"]


def test_errors_are_clear(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_config(str(tmp_path / "nope.json"))
    with pytest.raises(ValueError, match="not valid JSON"):
        load_config(write(tmp_path, '{"keywords": ["a",]}', raw=True))
    with pytest.raises(ValueError, match="no keywords"):
        load_config(write(tmp_path, {"keywords": []}))


def test_bom_file_is_accepted(tmp_path):
    p = tmp_path / "k.json"
    p.write_bytes(b"\xef\xbb\xbf" + json.dumps({"keywords": ["gold"]}).encode())
    assert list(load_config(str(p))["topics"]) == ["gold"]


def test_topics_mix_plain_words_and_several_wordings():
    topics = parse_topics([" Trump ", "trump", {"name": "Fed", "match": ["Fed", "Federal Reserve"],
                                                "case_sensitive": True}, {"name": "Oil"}])
    assert topics == {
        "Trump": {"match": ["Trump"], "case_sensitive": False},
        "Fed": {"match": ["Fed", "Federal Reserve"], "case_sensitive": True},
        "Oil": {"match": ["Oil"], "case_sensitive": False}}
    with pytest.raises(ValueError, match="name"):
        parse_topics([{"match": ["x"]}])
    with pytest.raises(ValueError, match="true or false"):
        parse_topics([{"name": "x", "case_sensitive": "false"}])


def test_project_config_is_valid():
    cfg = load_config()
    assert cfg["topics"] and cfg["start_urls"]
