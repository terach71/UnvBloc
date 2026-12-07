from unvbloc.core.http import ProviderError


class FakeHttp:
    """Replaces HttpClient: routes are (method, url-substring) -> payload | callable | Exception."""

    def __init__(self):
        self.routes, self.calls = [], []

    def add(self, method, part, response):
        self.routes.append((method, part, response))

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        for m, part, resp in self.routes:
            if m == method and part in url:
                if isinstance(resp, Exception):
                    raise resp
                return resp(kw) if callable(resp) else resp
        raise ProviderError(f"unrouted {method} {url}")
