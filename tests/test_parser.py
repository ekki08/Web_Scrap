from core.parser import Parser, is_valid_url, normalize_domain

HTML = """
<html><head><title>Markets</title><script>var trump = 1;</script></head>
<body>
  <p>Trump signed an order on retirement accounts.</p>
  <p>A trumpet played at the opening bell.</p>
  <p>Analysts expect TRUMP policy to move rates.</p>
  <a href="/news/a">A</a>
  <a href="https://www.example.com/news/b#top">B</a>
  <a href="https://example.com/news/a">A again</a>
  <a href="https://other.com/x">Other site</a>
  <a href="mailto:x@example.com">mail</a>
  <a href="#section">anchor</a>
</body></html>
"""


def test_keyword_is_whole_word_and_ignores_scripts():
    found = Parser().find_keyword(HTML, "trump")
    assert found["count"] == 2  # not 'trumpet', not the <script>
    assert found["title"] == "Markets"
    assert len(found["paragraphs"]) == 2
    assert all("trumpet" not in p for p in found["paragraphs"])


def test_keyword_phrase_and_missing():
    p = Parser()
    assert p.find_keyword("<p>The interest rate rose.</p>", "interest rate")["count"] == 1
    assert p.find_keyword("<p>Nothing here.</p>", "trump") is None


def test_paragraph_limit():
    html = "".join(f"<p>gold item {i}</p>" for i in range(10))
    assert len(Parser().find_keyword(html, "gold", max_paragraphs=3)["paragraphs"]) == 3


def test_extract_links_same_site_and_deduplicated():
    links = Parser().extract_links(HTML, "https://example.com/", allowed_domains={"example.com"})
    assert links == ["https://example.com/news/a", "https://www.example.com/news/b"]


def test_url_validation():
    assert is_valid_url("https://www.nasdaq.com/")
    assert not is_valid_url("https://www.https://x.com/home.com")
    assert not is_valid_url("ftp://example.com")
    assert not is_valid_url("https://localhost")
    assert not is_valid_url("not a url")


def test_normalize_domain():
    assert normalize_domain("WWW.Example.com") == "example.com"
