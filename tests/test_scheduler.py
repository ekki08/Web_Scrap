from core.scheduler import Scheduler


def test_add_and_get():
    s = Scheduler()
    s.add_url("https://a")
    s.add_url("https://a")
    assert s.size() == 1
    assert s.get_next_url() == "https://a"
