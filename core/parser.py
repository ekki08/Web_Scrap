import json
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

SKIP_LINK_PREFIXES = ("#", "mailto:", "javascript:", "tel:")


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
    def keyword_pattern(keyword):
        """Whole-word, case-insensitive match: 'trump' does not match 'trumpet'."""
        return re.compile(r"(?<!\w)" + re.escape(keyword.strip()) + r"(?!\w)", re.IGNORECASE)

    def find_keyword(self, html, keyword, max_paragraphs=5):
        """Count whole-word keyword hits in the visible text of a page.

        Returns None when the keyword does not appear, otherwise a dict with
        the page title, hit count and up to `max_paragraphs` matching paragraphs.
        """
        soup = html if isinstance(html, BeautifulSoup) else self.parse_html(html)
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()  # ignore code/CSS, count only text people can read

        pattern = self.keyword_pattern(keyword)
        count = len(pattern.findall(soup.get_text(" ", strip=True)))
        if count == 0:
            return None

        paragraphs = []
        for p in soup.find_all("p"):
            text = p.get_text(" ", strip=True)
            if pattern.search(text) and text not in paragraphs:
                paragraphs.append(text)
            if len(paragraphs) >= max_paragraphs:
                break

        title = soup.title.get_text(strip=True) if soup.title else ""
        return {"title": title, "count": count, "paragraphs": paragraphs}

    def parse_json(self, content):
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return None

    def extract_regex(self, text, pattern):
        return re.findall(pattern, text)
