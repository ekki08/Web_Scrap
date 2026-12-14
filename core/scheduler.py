from collections import deque
import logging


class Scheduler:
    """FIFO URL queue that never hands out the same URL twice."""

    def __init__(self):
        self.queue = deque()
        self.seen = set()

    def add_url(self, url):
        """Queue `url` if it has not been seen. Returns True when it was added."""
        if url in self.seen:
            logging.debug(f"Skipped duplicate URL: {url}")
            return False
        self.queue.append(url)
        self.seen.add(url)
        logging.debug(f"Added URL: {url}")
        return True

    def get_next_url(self):
        return self.queue.popleft() if self.queue else None

    def has_pending(self):
        return len(self.queue) > 0

    def size(self):
        return len(self.queue)
