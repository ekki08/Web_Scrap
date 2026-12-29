import json
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

SKIP_LINK_PREFIXES = ("#", "mailto:", "javascript:", "tel:")
DATE_IN_PATH = re.compile(r"/20\d\d/\d{1,2}/")
VIDEO_SECTIONS = {"video", "videos", "watch"}


def normalize_domain(netloc):
    """'WWW.Example.com' -> 'example.com' so www/non-www count as one site."""
    netloc = netloc.lower()
    return netloc[4:] if netloc.startswith("www.") else netloc


def is_valid_url(url):
    """Reject malformed URLs such as 'https://www.https://x.com'."""
    if not isinstance(url, str) or url.count("://") != 1:
        return False
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        parsed.port  # raises ValueError for garbage ports
    except ValueError:
        return False
    return "." in parsed.hostname


def looks_like_article(url):
    """Guess from the address whether a page is an article rather than a menu page.

    Articles usually have a date (/2026/12/29/...) or a long headline
    (/markets/stocks-rise-after-fed-meeting) in the path.
    """
    path = urlparse(url).path.lower()
    parts = [p for p in path.split("/") if p]
    if not parts or VIDEO_SECTIONS & set(parts):
        return False
    return bool(DATE_IN_PATH.search(path)) or parts[-1].count("-") >= 3


def in_skipped_path(url, skip_paths):
    """True if the address contains one of the folders, e.g. "/personal-finance/"."""
    path = urlparse(url).path.lower().rstrip("/") + "/"
    folders = (s.strip().strip("/").lower() for s in skip_paths)
    return any(f"/{folder}/" in path for folder in folders if folder)


class Parser:
    def __init__(self, parser_type="html.parser"):
        """
        :param parser_type: Parser type for BeautifulSoup ('html.parser', 'lxml', etc.)
        """
        self.parser_type = parser_type

    def parse_html(self, content):
        return BeautifulSoup(content, self.parser_type)

    def extract_text(self, soup, selector, attr=None):
        """Extract text (or an attribute) from elements matching a CSS selector."""
        elements = soup.select(selector)
        if attr:
            return [el.get(attr) for el in elements if el.get(attr)]
        return [el.get_text(strip=True) for el in elements]

    def extract_links(self, html, base_url, allowed_domains=None):
        """Absolute, de-duplicated links on the page (optionally same-domain only)."""
        soup = html if isinstance(html, BeautifulSoup) else self.parse_html(html)
        links, seen = [], set()
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href or href.startswith(SKIP_LINK_PREFIXES):
                continue
            absolute = urljoin(base_url, href).split("#")[0]
            if not is_valid_url(absolute):
                continue
            if allowed_domains is not None and \
                    normalize_domain(urlparse(absolute).netloc) not in allowed_domains:
                continue
            if absolute not in seen:
                seen.add(absolute)
                links.append(absolute)
        return links

    @staticmethod
    def keyword_pattern(keyword, case_sensitive=False):
        """Whole-word match for one wording or a list: 'trump' does not match 'trumpet'."""
        words = [keyword] if isinstance(keyword, str) else keyword
        # Longest first, so "interest rates" wins over "interest rate".
        options = "|".join(re.escape(w.strip()) for w in sorted(words, key=len, reverse=True))
        return re.compile(rf"(?<!\w)(?:{options})(?!\w)", 0 if case_sensitive else re.IGNORECASE)

    def find_keyword(self, html, keyword, max_paragraphs=5, case_sensitive=False):
        """Count whole-word hits in the headline and paragraphs of a page.

        Menus, sidebars and footers are ignored. The headline is counted once, even
        though it is usually both the page title and the main heading (h1).

        :param keyword: one wording, or a list of wordings counted together
        :return: None when nothing matches, otherwise a dict with the page title,
                 hit count and up to `max_paragraphs` matching paragraphs
        """
        soup = html if isinstance(html, BeautifulSoup) else self.parse_html(html)
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()  # ignore code/CSS, count only text people can read

        pattern = self.keyword_pattern(keyword, case_sensitive)
        title = soup.title.get_text(strip=True) if soup.title else ""
        headlines = [title] + [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
        count = max(len(pattern.findall(text)) for text in headlines)

        paragraphs = []
        for p in soup.find_all("p"):
            # Skip page furniture, and paragraphs already covered by an outer one.
            if p.find_parent(["nav", "aside", "footer", "p"]):
                continue
            text = p.get_text(" ", strip=True)
            hits = len(pattern.findall(text))
            if hits and text not in paragraphs:
                count += hits
                paragraphs.append(text)

        if count == 0:
            return None
        return {"title": title, "count": count, "paragraphs": paragraphs[:max_paragraphs]}

    def parse_json(self, content):
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return None

    def extract_regex(self, text, pattern):
        return re.findall(pattern, text)
