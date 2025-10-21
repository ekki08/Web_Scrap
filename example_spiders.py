import time
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import os
import csv
import json
import sys

root = os.path.dirname(__file__)
if root not in sys.path:
    sys.path.append(root)

try:
    from core.Logger_manager import LoggerManager
except Exception:
    from Logger_manager import LoggerManager



class LocalStorage:
    def __init__(self, base_dir="wb_storage"):
        self.base_dir = base_dir
        os.makedirs(self.base_dir, exist_ok=True)
        self.today_dir = os.path.join(self.base_dir, datetime.now().strftime("%Y-%m-%d"))
        os.makedirs(self.today_dir, exist_ok=True)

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


# --- Spider Base Class ---
class BaseSpider:
    def __init__(self, name):
        self.name = name
        self.logger = LoggerManager()
        self.storage = LocalStorage()
        self.start_urls = []
        self.data = []

    def start_requests(self):
        """Return list of URLs to scrape."""
        return self.start_urls

    def parse(self, response_text, url):
        """Must be overridden in subclass."""
        raise NotImplementedError

    def save_data(self):
        """Save collected data after scraping all pages."""
        if self.data:
            timestamp = datetime.now().strftime("%H%M%S")
            csv_path = self.storage.save_csv(f"{self.name}_{timestamp}.csv", self.data)
            json_path = self.storage.save_json(f"{self.name}_{timestamp}.json", self.data)
            self.logger.info(f"💾 Data saved to: {csv_path}, {json_path}")
        else:
            self.logger.warning("⚠️ No data to save!")

    def run(self, max_urls: int | None = None, delay: float = 1.0, debug: bool = False):
        """Run spider.

        Args:
            max_urls: if set, limit to this many URLs (helpful for quick debugging).
            delay: seconds to sleep between requests.
            debug: when True, print parsed items to stdout for immediate feedback.
        """
        self.logger.info(f"🚀 Spider '{self.name}' started.")
        headers ={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36","Accept-Language": "en-US,en;q=0.9",
        }
        for i, url in enumerate(self.start_requests()):
            if max_urls is not None and i >= max_urls:
                break
            try:
                self.logger.info(f"Fetching: {url}")
                # single request with headers and timeout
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
                    self.logger.info(f"Parsed {len(parsed_list)} items from {url}")
                else:
                    self.logger.warning(f"Non-200 status code: {response.status_code} for {url}")
            except Exception as e:
                self.logger.error(f"Error fetching {url}: {e}")
            time.sleep(delay)  # be polite — add delay
        self.save_data()
        self.logger.info(f"✅ Spider '{self.name}' finished.")
    
class KeywordSpider(BaseSpider):
    def __init__(self, keyword="Trump", urls=None):
        super().__init__(keyword+"_spider")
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

def test_add_and_get():
    from core.scheduler import Scheduler

    s = Scheduler()
    s.add_url("https://a")
    s.add_url("https://a")
    s.add_url("https://a")
    assert s.size() == 1
    assert s.get_next_url() == "https://a"
