"""Keyword spider: crawls news sites and records pages that mention your keywords.

Edit keywords.json, then run from the project root:
    python -m spiders.keyword_spider
    python -m spiders.keyword_spider --keyword "interest rate" --max-pages 30
"""
import argparse
import os
import sys
from datetime import datetime
from urllib.parse import urlparse

# Make `from core ...` work whether this is run as a module or as a script.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from core.Logger_manager import LoggerManager
from core.config import DEFAULT_CONFIG_PATH, load_config, parse_topics
from core.parser import Parser, in_skipped_path, is_valid_url, normalize_domain
from core.request_manager import RequestManager
from core.scheduler import Scheduler
from core.storage import Storage

DEFAULT_START_URLS = [
    "https://www.foxbusiness.com/",
    "https://www.nasdaq.com/",
]


def file_label(text):
    """Turn a keyword into a short, safe file name part: 'Interest Rate' -> 'interest_rate'."""
    cleaned = "".join(c if c.isalnum() else " " for c in text.lower())
    return "_".join(cleaned.split()) or "keyword"


class BaseSpider:
    def __init__(self, name, delay=1.0, logger=None, storage=None, request_manager=None,
                 db=None, save_json=False, split_files=False, skip_paths=()):
        self.name = name
        self.save_json = save_json      # also write a JSON copy of each CSV
        self.split_files = split_files  # one file per keyword instead of one per run
        self.db = db  # optional PostgresStorage; when set, items are also saved to PostgreSQL
        self.logger = logger or LoggerManager(name=name)
        self.storage = storage or Storage()
        self.requests = request_manager or RequestManager(delay=delay, logger=self.logger)
        self.parser = Parser()
        self.skip_paths = list(skip_paths)  # site sections whose links are never followed
        self.start_urls = []
        self.data = []
        self.pages = []  # every page visited: {"crawled_at", "url", "domain", "status"}
        self.allowed_domains = set()
        self.stats = {}

    def start_requests(self):
        """Return the list of URLs to start from."""
        return self.start_urls

    def tracked_keywords(self):
        """Names of the keywords a page is checked for; one crawl_log row is saved for each."""
        return []

    def history_keys(self):
        """What today's history remembers per page; a page is re-checked when a key is new."""
        return self.tracked_keywords()

    def parse(self, html, url):
        """Must be overridden: return None, one dict, or an iterable of dicts."""
        raise NotImplementedError

    @staticmethod
    def _as_list(parsed):
        if parsed is None:
            return []
        if isinstance(parsed, dict):
            return [parsed]
        return list(parsed)

    def save_data(self):
        """Write this run's items to one CSV named after the spider; return the paths written.

        With `split_files` there is one file per keyword instead, and with `save_json`
        every CSV also gets a JSON copy.
        """
        if not self.data:
            self.logger.warning("No data to save.")
            return None
        stamp = datetime.now().strftime("%H%M%S")
        groups = {}
        for item in self.data:
            label = item.get("keyword") if self.split_files else None
            groups.setdefault(file_label(label or self.name), []).append(item)
        paths = []
        for label, items in groups.items():
            paths.append(self.storage.save_csv(f"{label}_{stamp}.csv", items))
            if self.save_json:
                paths.append(self.storage.save_json(f"{label}_{stamp}.json", items))
        self.logger.info(f"Data saved to: {', '.join(paths)}")
        if self.db is not None:
            # Files are already written, so a database problem never loses the run.
            try:
                rows = self.db.save_items(self.data)
                self.logger.info(f"Saved {rows} row(s) to PostgreSQL.")
            except Exception as e:
                self.logger.error(f"PostgreSQL save failed (files still saved): {e}")
        return paths

    def _log_page(self, url, status):
        self.pages.append({"crawled_at": datetime.now().replace(microsecond=0),
                           "url": url, "status": status,
                           "domain": normalize_domain(urlparse(url).netloc)})

    def save_pages(self):
        """Log all visited pages to PostgreSQL, including those without a match."""
        if self.db is None:
            return
        try:
            self.db.save_pages(self.pages, self.tracked_keywords())
            self.logger.info(f"Logged {len(self.pages)} visited page(s) to PostgreSQL.")
        except Exception as e:
            self.logger.error(f"PostgreSQL crawl log failed: {e}")

    def site_summary(self):
        """Return {site: {"ok", "failed", "blocked", "matched"}} for this run."""
        summary = {site: {"ok": 0, "failed": 0, "blocked": 0, "matched": 0}
                   for site in sorted(self.allowed_domains)}
        for page in self.pages:
            summary[page["domain"]][page["status"]] += 1
        for url in {item["url"] for item in self.data if "url" in item}:
            site = normalize_domain(urlparse(url).netloc)
            if site in summary:
                summary[site]["matched"] += 1
        return summary

    def run(self, max_pages=50, follow_links=True, recrawl_today=False, debug=False):
        """Crawl breadth-first, staying on the start URLs' websites and taking turns between them.

        :param max_pages: maximum number of pages fetched this run
        :param follow_links: discover and queue same-site links
        :param recrawl_today: re-fetch URLs even if already scraped today
        :param debug: print each parsed item
        :return: the list of collected items
        """
        self.logger.info(f"Spider '{self.name}' started.")
        stats = {"fetched": 0, "items": 0, "failed": 0,
                 "skipped_today": 0, "blocked_robots": 0, "invalid": 0}

        start_urls = []
        for url in self.start_requests():
            if is_valid_url(url):
                start_urls.append(url.strip())
            else:
                stats["invalid"] += 1
                self.logger.warning(f"Ignoring invalid start URL: {url!r}")
        self.allowed_domains = {normalize_domain(urlparse(u).netloc) for u in start_urls}

        scheduler = Scheduler()
        for url in start_urls:
            scheduler.add_url(url)

        tracked = self.history_keys()
        history = self.storage.load_history()
        if history and not recrawl_today:
            self.logger.info(f"{len(history)} URL(s) already checked today; they are skipped "
                             f"unless a tracked keyword is new.")

        while scheduler.has_pending() and stats["fetched"] < max_pages:
            url = scheduler.get_next_url()

            if not recrawl_today and self.storage.is_done(url, tracked):
                stats["skipped_today"] += 1
                # Don't fetch it again, but keep crawling from the links found earlier.
                if follow_links:
                    for link in self.storage.links_for(url):
                        if (normalize_domain(urlparse(link).netloc) in self.allowed_domains
                                and not in_skipped_path(link, self.skip_paths)):
                            scheduler.add_url(link)
                continue
            if not self.requests.can_fetch(url):
                stats["blocked_robots"] += 1
                self._log_page(url, "blocked")
                self.logger.warning(f"Blocked by robots.txt, skipping: {url}")
                continue

            self.logger.info(f"Fetching ({stats['fetched'] + 1}/{max_pages}): {url}")
            response = self.requests.get(url)
            if response is None:
                stats["failed"] += 1
                self._log_page(url, "failed")
                continue

            stats["fetched"] += 1
            self._log_page(url, "ok")
            items = self._as_list(self.parse(response.text, url))
            self.data.extend(items)
            stats["items"] += len(items)
            links = (self.parser.extract_links(response.text, url, self.allowed_domains)
                     if follow_links else [])
            self.storage.mark_scraped(url, tracked, links if follow_links else None)
            if debug:
                for item in items:
                    print(item)

            if follow_links:
                added = sum(scheduler.add_url(link) for link in links
                            if not in_skipped_path(link, self.skip_paths))
                self.logger.info(f"{len(items)} item(s), {added} new link(s) queued from {url}")

        if scheduler.has_pending():
            self.logger.info(f"Stopped at max_pages={max_pages}; {scheduler.size()} URL(s) still queued.")

        self.stats = stats
        self.save_data()
        self.save_pages()
        for site, n in self.site_summary().items():
            self.logger.info(f"  {site}: {n['ok']} page(s) read, {n['matched']} with a keyword, "
                             f"{n['failed']} failed, {n['blocked']} blocked by robots.txt")
        self.logger.info(
            f"Spider '{self.name}' finished. Fetched {stats['fetched']}, items {stats['items']}, "
            f"failed {stats['failed']}, robots-blocked {stats['blocked_robots']}, "
            f"skipped (done today) {stats['skipped_today']}, invalid {stats['invalid']}."
        )
        return self.data


class KeywordSpider(BaseSpider):
    """Records every page that mentions any of `keywords` as a whole word.

    `keywords` takes plain words and topics with several wordings, see parse_topics().

    All keywords are checked on each page during a single crawl, so every page is
    fetched only once no matter how many keywords you track.
    """

    def __init__(self, keywords="Trump", urls=None, **kwargs):
        self.topics = parse_topics(keywords)
        self.keywords = list(self.topics)
        if not self.keywords:
            raise ValueError("KeywordSpider needs at least one keyword.")
        # Names the result file: trump_101430.csv for one keyword, mentions_101430.csv for several.
        label = self.keywords[0] if len(self.keywords) == 1 else "mentions"
        super().__init__(file_label(label), **kwargs)
        self.start_urls = list(urls) if urls else list(DEFAULT_START_URLS)

    def tracked_keywords(self):
        return self.keywords

    def history_keys(self):
        # Include the wordings, so changing them re-checks today's pages.
        return [name if topic == {"match": [name], "case_sensitive": False}
                else f"{name} = {' | '.join(topic['match'])}"
                     f"{' (case-sensitive)' if topic['case_sensitive'] else ''}"
                for name, topic in self.topics.items()]

    def parse(self, html, url):
        """Return one item per keyword found on the page (None when none are found)."""
        soup = self.parser.parse_html(html)
        scraped_at = datetime.now().isoformat(timespec="seconds")
        domain = normalize_domain(urlparse(url).netloc)
        items = []
        for keyword, topic in self.topics.items():
            found = self.parser.find_keyword(soup, topic["match"],
                                             case_sensitive=topic["case_sensitive"])
            if not found:
                continue
            self.logger.info(f"Found '{keyword}' {found['count']} time(s) on {url}")
            items.append({
                "scraped_at": scraped_at,
                "url": url,
                "domain": domain,
                "title": found["title"],
                "keyword": keyword,
                "count": found["count"],
                "paragraphs": found["paragraphs"],
            })
        if not items:
            self.logger.info(f"No tracked keyword on {url}")
        return items


def main(argv=None):
    ap = argparse.ArgumentParser(description="Crawl websites and record pages mentioning your keywords.")
    ap.add_argument("--config", help="config file with keywords, start URLs and limits (default: keywords.json)")
    ap.add_argument("--keyword", nargs="+", help="override the keywords from the config file")
    ap.add_argument("--urls", nargs="+", help="override the start URLs from the config file")
    ap.add_argument("--max-pages", type=int, help="max pages to fetch (default: from config, else 50)")
    ap.add_argument("--delay", type=float, help="seconds between requests (default: from config, else 1.0)")
    ap.add_argument("--no-follow", action="store_true", help="only fetch the start URLs")
    ap.add_argument("--recrawl", action="store_true", help="re-fetch pages already scraped today")
    ap.add_argument("--debug", action="store_true", help="print each item as it is found")
    ap.add_argument("--db", action="store_true",
                    help="also save results to PostgreSQL (settings from .env)")
    ap.add_argument("--json", action="store_true", help="also save a JSON copy of each CSV file")
    ap.add_argument("--split", action="store_true",
                    help="save one file per keyword instead of one file per run")
    args = ap.parse_args(argv)

    try:
        # With --keyword the config file is optional; without it the file is required.
        if args.keyword and not args.config and not os.path.exists(DEFAULT_CONFIG_PATH):
            cfg = {"topics": {}, "start_urls": [], "skip_paths": [], "max_pages": 50, "delay": 1.0}
        else:
            cfg = load_config(args.config)
    except (FileNotFoundError, ValueError) as e:
        ap.error(str(e))

    topics = cfg["topics"]
    if args.keyword:
        # A name from the config file keeps its wordings: --keyword fed
        known = {name.lower(): name for name in topics}
        names = [known.get(k.strip().lower(), k) for k in args.keyword]
        topics = {**parse_topics(names), **{n: topics[n] for n in names if n in topics}}
    keywords = [{"name": name, **topic} for name, topic in topics.items()]
    if not keywords:
        ap.error("no keywords given (use --keyword or add them to keywords.json)")
    urls = args.urls or cfg["start_urls"] or None
    max_pages = args.max_pages if args.max_pages is not None else cfg["max_pages"]
    delay = args.delay if args.delay is not None else cfg["delay"]

    db = None
    if args.db:
        from core.db_storage import PostgresStorage
        db = PostgresStorage()
        db.ensure_schema()  # fail fast on bad credentials, before crawling

    spider = KeywordSpider(keywords=keywords, urls=urls, delay=delay, db=db,
                           save_json=args.json, split_files=args.split,
                           skip_paths=cfg["skip_paths"])
    spider.logger.info(f"Tracking {len(spider.keywords)} keyword(s): {', '.join(spider.keywords)}")
    try:
        spider.run(max_pages=max_pages, follow_links=not args.no_follow,
                   recrawl_today=args.recrawl, debug=args.debug)
    finally:
        if db is not None:
            db.close()


if __name__ == "__main__":
    main()
