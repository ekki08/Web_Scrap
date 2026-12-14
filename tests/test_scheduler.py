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
