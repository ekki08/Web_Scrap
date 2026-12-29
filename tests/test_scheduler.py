from core.scheduler import Scheduler


def test_add_and_get():
    s = Scheduler()
    assert s.add_url("https://a") is True
    assert s.add_url("https://a") is False
    assert s.size() == 1
    assert s.get_next_url() == "https://a"


def test_fifo_and_no_requeue_after_pop():
    s = Scheduler()
    for u in ("https://a", "https://b"):
        s.add_url(u)
    assert s.get_next_url() == "https://a"
    s.add_url("https://a")  # already seen -> not queued again
    assert s.get_next_url() == "https://b"
    assert not s.has_pending()
    assert s.get_next_url() is None


def test_sites_take_turns():
    s = Scheduler()
    for u in ("https://www.a.com/1", "https://a.com/2", "https://a.com/3", "https://b.com/1"):
        s.add_url(u)
    order = []
    while s.has_pending():
        order.append(s.get_next_url())
    assert order == ["https://www.a.com/1", "https://b.com/1", "https://a.com/2", "https://a.com/3"]
    s.add_url("https://b.com/2")  # a site can come back after its queue ran empty
    assert s.size() == 1 and s.get_next_url() == "https://b.com/2"


def test_articles_go_before_menu_pages():
    s = Scheduler()
    for u in ("https://a.com/markets", "https://a.com/tech", "https://a.com/2026/12/29/oil.html"):
        s.add_url(u)
    assert [s.get_next_url() for _ in range(3)] == [
        "https://a.com/2026/12/29/oil.html", "https://a.com/markets", "https://a.com/tech"]
