"""Load the crawl settings (keywords, start URLs, limits) from keywords.json."""
import json
import os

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


def load_config(path=None):
    """Read the config file and return a dict with keywords, start_urls, max_pages, delay.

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

    keywords = clean_keywords(raw.get("keywords"))
    if not keywords:
        raise ValueError(f"{path} has no keywords. Add some under the \"keywords\" list.")
    return {
        "keywords": keywords,
        "start_urls": list(raw.get("start_urls") or []),
        "max_pages": int(raw.get("max_pages", 50)),
        "delay": float(raw.get("delay", 1.0)),
    }
