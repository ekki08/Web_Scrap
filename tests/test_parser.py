from core.parser import Parser, in_skipped_path, is_valid_url, looks_like_article, normalize_domain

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


def test_menus_and_sidebars_are_not_counted():
    html = """<title>Gold jumps - News</title><nav><a>Gold</a><p>Gold</p></nav>
              <h1>Gold jumps</h1><p>Gold rose, and gold miners too.</p>
              <div>Related: Gold</div><aside><p>Gold ad</p></aside><footer><p>Gold</p></footer>"""
    found = Parser().find_keyword(html, "gold")
    assert found["count"] == 3  # headline once + two in the paragraph
    assert found["paragraphs"] == ["Gold rose, and gold miners too."]
    assert Parser().find_keyword("<nav>Gold</nav><p>Nothing</p>", "gold") is None


def test_several_wordings_and_case():
    p = Parser()
    html = "<p>Interest rates fell. The interest rate is lower.</p>"
    assert p.find_keyword(html, ["interest rate", "interest rates"])["count"] == 2
    html = "<p>Fed officials were fed up. The Federal Reserve met.</p>"
    assert p.find_keyword(html, ["Fed", "Federal Reserve"], case_sensitive=True)["count"] == 2


def test_unclosed_paragraphs_are_counted_once():
    assert Parser().find_keyword("<p>gold<p>gold", "gold")["count"] == 2


def test_looks_like_article():
    for url in ("https://www.cnbc.com/2026/12/29/oil.html",
                "https://www.foxbusiness.com/markets/stocks-rise-after-fed-meeting",
                "https://finance.yahoo.com/news/stocks-rise-after-fed-meeting-123456.html"):
        assert looks_like_article(url), url
    for url in ("https://www.cnbc.com/", "https://www.cnbc.com/markets/",
                "https://finance.yahoo.com/quote/AAPL/", "https://www.cnbc.com/personal-finance/",
                "https://www.cnbc.com/video/2026/12/29/stocks-rise-after-fed-meeting.html"):
        assert not looks_like_article(url), url


def test_in_skipped_path():
    skip = ["/personal-finance/", "select"]
    assert in_skipped_path("https://finance.yahoo.com/personal-finance/banking/best-cd-rates", skip)
    assert in_skipped_path("https://www.cnbc.com/Select", skip)
    assert not in_skipped_path("https://www.cnbc.com/2026/12/29/fed-select-committee.html", skip)
    assert not in_skipped_path("https://finance.yahoo.com/personal-finance-news-today", skip)
    assert not in_skipped_path("https://a.com/x", ["", "/"])
