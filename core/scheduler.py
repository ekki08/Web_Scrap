import logging
from collections import deque
from urllib.parse import urlparse

from core.parser import looks_like_article, normalize_domain


class Scheduler:
    """URL queue that takes turns between sites and never hands out the same URL twice.

    Taking one URL per site in turn stops a site with many links from using up the
    whole page limit. Within a site, articles go before menu pages, and otherwise the
    order is first in, first out.
    """

    def __init__(self):
        self.queues = {}      # site -> (waiting articles, other waiting URLs)
        self.turns = deque()  # sites that have waiting URLs, next one first
        self.seen = set()

    def add_url(self, url):
        """Queue `url` if it has not been seen. Returns True when it was added."""
        if url in self.seen:
            logging.debug(f"Skipped duplicate URL: {url}")
            return False
        site = normalize_domain(urlparse(url).netloc)
        articles, others = self.queues.setdefault(site, (deque(), deque()))
        if not articles and not others:
            self.turns.append(site)
        (articles if looks_like_article(url) else others).append(url)
        self.seen.add(url)
        logging.debug(f"Added URL: {url}")
        return True

    def get_next_url(self):
        if not self.turns:
            return None
        site = self.turns.popleft()
        articles, others = self.queues[site]
        url = (articles or others).popleft()
        if articles or others:
            self.turns.append(site)
        return url

    def has_pending(self):
        return bool(self.turns)

    def size(self):
        return sum(len(articles) + len(others) for articles, others in self.queues.values())
