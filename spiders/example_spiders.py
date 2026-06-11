import time
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from urllib.parse import urljoin, urlparse
import os
import csv
import json
import sys

# Ensure the project root (parent of this spiders/ package) is on sys.path so
# `from core.* import ...` works whether run as a module or as a direct script.
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if root not in sys.path:
    sys.path.insert(0, root)

from core.Logger_manager import LoggerManager
from core.scheduler import Scheduler


class LocalStorage:
    def __init__(self, base_dir="wb_storage"):
        self.base_dir = base_dir
        os.makedirs(self.base_dir, exist_ok=True)
        self.today_dir = os.path.join(self.base_dir, datetime.now().strftime("%Y-%m-%d"))
        os.makedirs(self.today_dir, exist_ok=True)

        # Per-day record of URLs that have already been scraped. Because this
        # file lives inside the dated folder, it automatically "resets" each day.
        self.history_path = os.path.join(self.today_dir, "_scraped_urls.json")
        self._scraped = set()

    def save_json(self, filename, data):
        path = os.path.join(self.today_dir, filename)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path

    def save_csv(self, filename, data):
        path = os.path.join(self.today_dir, filename)
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=data[0].keys())
            writer.writeheader()
            writer.writerows(data)
        return path

    # --- daily de-duplication helpers ---
    def load_scraped(self):
        """Load the set of URLs already scraped today (if any)."""
        if os.path.exists(self.history_path):
            try:
                with open(self.history_path, "r", encoding="utf-8") as f:
                    self._scraped = set(json.load(f))
            except Exception:
                self._scraped = set()
        else:
            self._scraped = set()
        return set(self._scraped)

    def mark_scraped(self, url):
        """Record a URL as scraped today and persist it to disk."""
        self._scraped.add(url)
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(sorted(self._scraped), f, ensure_ascii=False, indent=2)


# --- Spider Base Class ---
class BaseSpider:
    def __init__(self, name):
        self.name = name
        self.logger = LoggerManager()
        self.storage = LocalStorage()
        self.start_urls = []
        self.data = []
        self.allowed_domains = set()  # filled in run() from the start URLs

    def start_requests(self):
        """Return list of URLs to scrape."""
        return self.start_urls

    def parse(self, response_text, url):
        """Must be overridden in subclass."""
        raise NotImplementedError

    def _same_domain(self, url):
        """True if `url` belongs to one of the allowed (start-URL) domains."""
        return urlparse(url).netloc.lower() in self.allowed_domains

    def extract_links(self, html, base_url):
        """Return absolute, same-domain links found on the page."""
        soup = BeautifulSoup(html, "html.parser")
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
                continue
            absolute = urljoin(base_url, href).split("#")[0]  # resolve + drop fragment
            if absolute.startswith(("http://", "https://")) and self._same_domain(absolute):
                links.append(absolute)
        return links

    def save_data(self):
        """Save collected data after scraping all pages."""
        if self.data:
            timestamp = datetime.now().strftime("%H%M%S")
            csv_path = self.storage.save_csv(f"{self.name}_{timestamp}.csv", self.data)
            json_path = self.storage.save_json(f"{self.name}_{timestamp}.json", self.data)
            self.logger.info(f"💾 Data saved to: {csv_path}, {json_path}")
        else:
            self.logger.warning("⚠️ No data to save!")

    def run(self, max_pages: int = 50, delay: float = 1.0, follow_links: bool = True,
            recrawl_today: bool = False, debug: bool = False):
        """Crawl pages, following links on the same website only.

        Args:
            max_pages: hard cap on how many pages to scrape this run (safety limit).
            delay: seconds to sleep between requests (be polite).
            follow_links: when True, discover and queue same-domain links.
            recrawl_today: when True, re-scrape URLs even if already done today.
            debug: when True, print parsed items to stdout for immediate feedback.
        """
        self.logger.info(f"🚀 Spider '{self.name}' started.")
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/120.0.0.0 Safari/537.36", "Accept-Language": "en-US,en;q=0.9"}

        # Restrict crawling to the domains of the start URLs (same-website only).
        self.allowed_domains = {urlparse(u).netloc.lower() for u in self.start_requests()}

        # Seed the URL queue and load today's already-scraped history.
        scheduler = Scheduler()
        for u in self.start_requests():
            scheduler.add_url(u)
        already_today = self.storage.load_scraped()
        if already_today:
            self.logger.info(f"🗓️ {len(already_today)} URL(s) already scraped today (will be skipped).")

        pages_done = 0
        while scheduler.has_pending() and pages_done < max_pages:
            url = scheduler.get_next_url()

            # --- daily de-duplication: skip + notify if already scraped today ---
            if not recrawl_today and url in already_today:
                self.logger.warning(f"⏭️ Skipping (already scraped today): {url}")
                continue

            try:
                self.logger.info(f"Fetching ({pages_done + 1}/{max_pages}): {url}")
                response = requests.get(url, headers=headers, timeout=10)
                if response.status_code == 200:
                    parsed_items = self.parse(response.text, url)
                    # Normalize parsed_items to a list we can extend safely.
                    if parsed_items is None:
                        parsed_list = []
                    elif isinstance(parsed_items, dict):
                        parsed_list = [parsed_items]
                    elif isinstance(parsed_items, (list, tuple)):
                        parsed_list = list(parsed_items)
                    else:
                        # Support generators or single items
                        try:
                            parsed_list = list(parsed_items)
                        except Exception:
                            parsed_list = [parsed_items]

                    self.data.extend(parsed_list)
                    pages_done += 1

                    # Record this URL in today's history so future runs skip it.
                    self.storage.mark_scraped(url)
                    already_today.add(url)

                    if debug:
                        for item in parsed_list:
                            print(item)

                    # Discover same-domain links and queue them.
                    if follow_links:
                        new_links = self.extract_links(response.text, url)
                        added = 0
                        for link in new_links:
                            before = scheduler.size()
                            scheduler.add_url(link)
                            if scheduler.size() > before:
                                added += 1
                        self.logger.info(f"Parsed {len(parsed_list)} items, queued {added} new link(s) from {url}")
                    else:
                        self.logger.info(f"Parsed {len(parsed_list)} items from {url}")
                else:
                    self.logger.warning(f"Non-200 status code: {response.status_code} for {url}")
            except Exception as e:
                self.logger.error(f"Error fetching {url}: {e}")
            time.sleep(delay)  # be polite — add delay

        if pages_done >= max_pages and scheduler.has_pending():
            self.logger.warning(f"🛑 Reached max_pages={max_pages}; {scheduler.size()} URL(s) left unscraped.")

        self.save_data()
        self.logger.info(f"✅ Spider '{self.name}' finished. Pages scraped: {pages_done}")


class KeywordSpider(BaseSpider):
    def __init__(self, keyword="Trump", urls=None):
        super().__init__(keyword + "_spider")
        self.keyword = keyword.lower()
        self.start_urls = urls or [
            "https://www.nasdaq.com/",
            "https://www.reuters.com/markets/econ-world/",
            "https://www.foxbusiness.com"
        ]

    def start_requests(self):
        return self.start_urls

    def parse(self, html, url):
        soup = BeautifulSoup(html, "html.parser")
        text = soup.get_text(" ", strip=True).lower()

        if self.keyword in text:
            paragraphs = [
                p.get_text(strip=True)
                for p in soup.find_all("p")
                if self.keyword in p.get_text(strip=True).lower()
            ]
            result = {
                "url": url,
                "keyword": self.keyword,
                "count": text.count(self.keyword),
                "paragraphs": paragraphs[:5],
            }
            self.logger.info(f"Found '{self.keyword}' {result['count']} times in {url}")
            return result
        else:
            self.logger.info(f"No keyword '{self.keyword}' found in {url}")
            return None


if __name__ == "__main__":
    spider = KeywordSpider(keyword="Trump")
    spider.run()
