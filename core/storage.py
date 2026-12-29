import csv
import json
import os
from datetime import datetime

from core import PROJECT_ROOT


class Storage:
    """Saves outputs to wb_storage/<YYYY-MM-DD>/ and tracks which pages were checked that day."""

    def __init__(self, base_dir=None, day=None):
        self.base_dir = base_dir or os.path.join(PROJECT_ROOT, "wb_storage")
        self.day = day or datetime.now().strftime("%Y-%m-%d")
        self.today_dir = os.path.join(self.base_dir, self.day)
        os.makedirs(self.today_dir, exist_ok=True)

        # Per-day record of scraped URLs. It lives inside the dated folder,
        # so it automatically "resets" every day.
        self.history_path = os.path.join(self.today_dir, "_scraped_urls.json")
        self._history = {}

    def path_for(self, filename):
        return os.path.join(self.today_dir, filename)

    def save_json(self, filename, data):
        path = self.path_for(filename)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path

    def save_csv(self, filename, data):
        """Write a list of dicts to CSV. List values are joined with ' | '."""
        if not data:
            return None
        fieldnames = []
        for row in data:
            for key in row:
                if key not in fieldnames:
                    fieldnames.append(key)
        path = self.path_for(filename)
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in data:
                writer.writerow({k: " | ".join(map(str, v)) if isinstance(v, (list, tuple)) else v
                                 for k, v in row.items()})
        return path

    # --- daily history ------------------------------------------------------
    # history.json maps  url -> {"keywords": [checked keywords], "links": [links found]}.
    # A page counts as done only for the keywords it was actually checked for, and the
    # stored links let a later run continue crawling from pages that are already done.
    def load_history(self):
        """Load today's history (also accepts the old format: a plain list of URLs)."""
        self._history = {}
        if os.path.exists(self.history_path):
            try:
                with open(self.history_path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
            except (OSError, ValueError):
                raw = {}
            if isinstance(raw, list):  # old format: keywords unknown -> will be re-checked
                raw = {u: {"keywords": [], "links": []} for u in raw}
            if isinstance(raw, dict):
                for url, entry in raw.items():
                    entry = entry if isinstance(entry, dict) else {}
                    self._history[url] = {"keywords": list(entry.get("keywords", [])),
                                          "links": list(entry.get("links", []))}
        return self._history

    def is_done(self, url, keywords=()):
        """True if `url` was already checked for every keyword in `keywords`."""
        entry = self._history.get(url)
        if entry is None:
            return False
        checked = {k.lower() for k in entry["keywords"]}
        return {k.lower() for k in keywords} <= checked

    def links_for(self, url):
        entry = self._history.get(url)
        return list(entry["links"]) if entry else []

    def mark_scraped(self, url, keywords=(), links=None):
        """Record that `url` was checked for `keywords` and persist it to disk."""
        entry = self._history.setdefault(url, {"keywords": [], "links": []})
        known = {k.lower() for k in entry["keywords"]}
        entry["keywords"] += [k for k in keywords if k.lower() not in known]
        if links is not None:
            entry["links"] = list(links)
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(self._history, f, ensure_ascii=False, indent=2)
