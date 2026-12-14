import csv
import json
import os
from datetime import datetime

from core import PROJECT_ROOT


class Storage:
    """Saves outputs to wb_storage/<YYYY-MM-DD>/ and tracks URLs scraped that day."""

    def __init__(self, base_dir=None, day=None):
        self.base_dir = base_dir or os.path.join(PROJECT_ROOT, "wb_storage")
        self.day = day or datetime.now().strftime("%Y-%m-%d")
        self.today_dir = os.path.join(self.base_dir, self.day)
        os.makedirs(self.today_dir, exist_ok=True)

        # Per-day record of scraped URLs. It lives inside the dated folder,
        # so it automatically "resets" every day.
        self.history_path = os.path.join(self.today_dir, "_scraped_urls.json")
        self._scraped = set()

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

    # --- daily de-duplication -------------------------------------------------
    def load_scraped(self):
        """Return the set of URLs already scraped today."""
        self._scraped = set()
        if os.path.exists(self.history_path):
            try:
                with open(self.history_path, "r", encoding="utf-8") as f:
                    self._scraped = set(json.load(f))
            except (OSError, ValueError):
                self._scraped = set()
        return set(self._scraped)

    def mark_scraped(self, url):
        """Record a URL as scraped today and persist it to disk."""
        self._scraped.add(url)
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(sorted(self._scraped), f, ensure_ascii=False, indent=2)
