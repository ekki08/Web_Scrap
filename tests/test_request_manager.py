import requests

from core.request_manager import RequestManager
from tests.fakes import FakeResponse, FakeSession


def make(session, **kw):
    return RequestManager(session=session, delay=0, backoff=0, max_retries=3, **kw)


def test_success():
    s = FakeSession({"https://a.com/": FakeResponse(200, "ok")})
    assert make(s).get("https://a.com/").text == "ok"


def test_client_error_is_not_retried():
    s = FakeSession({"https://a.com/": FakeResponse(401, "")})
    assert make(s).get("https://a.com/") is None
    assert s.calls == ["https://a.com/"]


def test_server_error_is_retried_until_success():
    s = FakeSession({"https://a.com/": [FakeResponse(503), FakeResponse(200, "ok")]})
    assert make(s).get("https://a.com/").text == "ok"
    assert len(s.calls) == 2


def test_network_error_gives_up_after_max_retries():
    class Boom:
        calls = 0

        def get(self, url, **kw):
            Boom.calls += 1
            raise requests.ConnectionError("down")

    assert make(Boom()).get("https://a.com/") is None
    assert Boom.calls == 3


def test_robots_txt_is_respected():
    robots = "User-agent: *\nDisallow: /private\n"
    s = FakeSession({"https://a.com/robots.txt": FakeResponse(200, robots)})
    rm = make(s)
    assert rm.can_fetch("https://a.com/news")
    assert not rm.can_fetch("https://a.com/private/page")
    assert s.calls.count("https://a.com/robots.txt") == 1  # cached per site


def test_robots_missing_allows_and_forbidden_blocks():
    s = FakeSession({"https://b.com/robots.txt": FakeResponse(403, "")})
    rm = make(s)
    assert rm.can_fetch("https://a.com/x")       # 404 robots -> allowed
    assert not rm.can_fetch("https://b.com/x")   # 403 robots -> blocked
    assert make(s, respect_robots=False).can_fetch("https://b.com/x")
