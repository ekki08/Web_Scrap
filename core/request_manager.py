import logging
import random
import time
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

# An honest User-Agent that identifies the bot instead of pretending to be Chrome.
DEFAULT_USER_AGENT = "WebScrapKeywordBot/1.0 (+https://github.com/ekki08/Web_Scrap)"

# Only these statuses are worth retrying; other 4xx errors (401, 403, 404...)
# will not change on a retry, so we give up immediately.
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class RequestManager:
    def __init__(self, headers=None, proxies=None, max_retries=3, delay=1.0,
                 timeout=10, backoff=2.0, respect_robots=True, logger=None,
                 session=None):
        """
        :param headers: extra headers merged over the defaults
        :param proxies: optional list of proxy URLs to rotate through
        :param max_retries: attempts per URL for network errors / retryable statuses
        :param delay: minimum seconds between two requests (politeness)
        :param timeout: request timeout in seconds
        :param backoff: base seconds for the wait between retries (backoff * attempt)
        :param respect_robots: check robots.txt before fetching a URL
        :param logger: object with info/warning/error methods (defaults to `logging`)
        :param session: injectable session object (used by tests)
        """
        self.session = session or requests.Session()
        self.headers = {"User-Agent": DEFAULT_USER_AGENT,
                        "Accept-Language": "en-US,en;q=0.9"}
        self.headers.update(headers or {})
        self.user_agent = self.headers["User-Agent"]
        self.proxies = proxies or []
        self.max_retries = max(1, max_retries)
        self.delay = delay
        self.timeout = timeout
        self.backoff = backoff
        self.respect_robots = respect_robots
        self.logger = logger or logging.getLogger(__name__)
        self._robots = {}
        self._last_request = 0.0

    # --- politeness ---------------------------------------------------------
    def _wait(self):
        """Sleep just long enough to keep `delay` seconds between requests."""
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)
        self._last_request = time.monotonic()

    def _proxy(self):
        proxy = random.choice(self.proxies) if self.proxies else None
        return {"http": proxy, "https": proxy} if proxy else None

    # --- robots.txt ---------------------------------------------------------
    def _robot_parser(self, url):
        parts = urlparse(url)
        root = f"{parts.scheme}://{parts.netloc}"
        if root not in self._robots:
            parser = RobotFileParser()
            try:
                self._wait()
                resp = self.session.get(root + "/robots.txt", headers=self.headers,
                                        timeout=self.timeout)
                if resp.status_code == 200:
                    parser.parse(resp.text.splitlines())
                elif resp.status_code in (401, 403):
                    parser.disallow_all = True   # site explicitly refuses bots
                else:
                    parser.allow_all = True      # no robots.txt -> allowed
            except requests.RequestException as e:
                self.logger.warning(f"Could not read robots.txt for {root}: {e}")
                parser.allow_all = True
            self._robots[root] = parser
        return self._robots[root]

    def can_fetch(self, url):
        """True if robots.txt allows this bot to fetch `url`."""
        if not self.respect_robots:
            return True
        return self._robot_parser(url).can_fetch(self.user_agent, url)

    # --- HTTP ---------------------------------------------------------------
    def get(self, url, params=None):
        """GET with politeness delay, retries and proxy rotation.

        Returns the Response when the status is 200, otherwise None.
        """
        for attempt in range(1, self.max_retries + 1):
            self._wait()
            try:
                response = self.session.get(url, headers=self.headers,
                                            proxies=self._proxy(), params=params,
                                            timeout=self.timeout)
            except requests.RequestException as e:
                self.logger.warning(f"Attempt {attempt}/{self.max_retries} failed for {url}: {e}")
            else:
                if response.status_code == 200:
                    return response
                if response.status_code not in RETRYABLE_STATUS:
                    self.logger.warning(f"HTTP {response.status_code} for {url} (not retrying)")
                    return None
                self.logger.warning(f"HTTP {response.status_code} for {url} "
                                    f"(attempt {attempt}/{self.max_retries})")
            if attempt < self.max_retries:
                time.sleep(self.backoff * attempt)

        self.logger.error(f"Giving up on {url} after {self.max_retries} attempts")
        return None

    def post(self, url, data=None, json=None):
        """POST once (no retries, since POST is not always safe to repeat)."""
        self._wait()
        try:
            response = self.session.post(url, headers=self.headers, data=data, json=json,
                                         proxies=self._proxy(), timeout=self.timeout)
            response.raise_for_status()
            return response
        except requests.RequestException as e:
            self.logger.error(f"POST request failed for {url}: {e}")
            return None
