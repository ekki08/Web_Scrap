"""Small offline fakes so tests never touch the network."""


class FakeResponse:
    def __init__(self, status_code=200, text=""):
        self.status_code = status_code
        self.text = text


class FakeSession:
    """Returns queued responses per URL; records every requested URL."""

    def __init__(self, responses):
        self.responses = {url: list(r) if isinstance(r, list) else [r] for url, r in responses.items()}
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(url)
        queue = self.responses.get(url)
        if not queue:
            return FakeResponse(404, "")
        return queue.pop(0) if len(queue) > 1 else queue[0]


class FakeRequestManager:
    """Stand-in for RequestManager used by spider tests."""

    def __init__(self, pages, blocked=()):
        self.pages = pages
        self.blocked = set(blocked)
        self.fetched = []

    def can_fetch(self, url):
        return url not in self.blocked

    def get(self, url):
        self.fetched.append(url)
        html = self.pages.get(url)
        return FakeResponse(200, html) if html is not None else None
