"""Load the crawl settings (keywords, start URLs, limits) from keywords.json."""
import json
import os
from datetime import date

from core import PROJECT_ROOT

DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "keywords.json")


def clean_keywords(values):
    """Strip, drop empties and case-insensitive duplicates, keep the original order."""
    if isinstance(values, str):
        values = [values]
    seen, result = set(), []
    for value in values or []:
        word = str(value).strip()
        if word and word.lower() not in seen:
            seen.add(word.lower())
            result.append(word)
    return result


def parse_topics(values):
    """Turn the "keywords" setting into {name: {"match": [wordings], "case_sensitive": bool}}.

    Each entry is a plain keyword, or a topic with several wordings:
        "Trump"
        {"name": "Fed", "match": ["Fed", "Federal Reserve"], "case_sensitive": true}
    """
    if isinstance(values, (str, dict)):
        values = [values]
    topics, seen = {}, set()
    for value in values or []:
        if isinstance(value, dict):
            name = str(value.get("name") or "").strip()
            if not name:
                raise ValueError(f'Topic needs a "name": {value}')
            match = clean_keywords(value.get("match")) or [name]
            case_sensitive = value.get("case_sensitive", False)
            if not isinstance(case_sensitive, bool):
                raise ValueError(f'"case_sensitive" must be true or false in topic "{name}"')
        else:
            name = str(value).strip()
            match, case_sensitive = [name], False
        if name and name.lower() not in seen:
            seen.add(name.lower())
            topics[name] = {"match": match, "case_sensitive": case_sensitive}
    return topics


def load_config(path=None):
    """Read the config file and return a dict with topics, start_urls, skip_paths, max_pages,
    delay, dashboard_start.

    Raises FileNotFoundError / ValueError with a clear message when the file is
    missing, is not valid JSON, or has no keywords.
    """
    path = path or DEFAULT_CONFIG_PATH
    if not os.path.exists(path):
        raise FileNotFoundError(f"Config file not found: {path}")
    try:
        with open(path, encoding="utf-8-sig") as f:  # utf-8-sig tolerates a Notepad BOM
            raw = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} is not valid JSON (line {e.lineno}, column {e.colno}): {e.msg}") from None

    topics = parse_topics(raw.get("keywords"))
    if not topics:
        raise ValueError(f"{path} has no keywords. Add some under the \"keywords\" list.")
    return {
        "topics": topics,
        "start_urls": list(raw.get("start_urls") or []),
        "skip_paths": clean_keywords(raw.get("skip_paths")),
        "max_pages": int(raw.get("max_pages", 50)),
        "delay": float(raw.get("delay", 1.0)),
        "dashboard_start": date.fromisoformat(raw.get("dashboard_start", "2000-01-01")),
    }
