import logging
from collections import deque
from urllib.parse import urlparse

from core.parser import normalize_domain


class Scheduler:
    """URL queue that takes turns between sites and never hands out the same URL twice.

    Each site has its own first-in-first-out queue. Taking one URL per site in turn
    stops a site with many links from using up the whole page limit.
    """

    def __init__(self):
        self.queues = {}      # site -> its waiting URLs
        self.turns = deque()  # sites that have waiting URLs, next one first
        self.seen = set()

    def add_url(self, url):
        """Queue `url` if it has not been seen. Returns True when it was added."""
        if url in self.seen:
            logging.debug(f"Skipped duplicate URL: {url}")
            return False
        site = normalize_domain(urlparse(url).netloc)
        if not self.queues.get(site):
            self.queues[site] = deque()
            self.turns.append(site)
        self.queues[site].append(url)
        self.seen.add(url)
        logging.debug(f"Added URL: {url}")
        return True

    def get_next_url(self):
        if not self.turns:
            return None
        site = self.turns.popleft()
        url = self.queues[site].popleft()
        if self.queues[site]:
            self.turns.append(site)
        return url

    def has_pending(self):
        return bool(self.turns)

    def size(self):
        return sum(len(q) for q in self.queues.values())
