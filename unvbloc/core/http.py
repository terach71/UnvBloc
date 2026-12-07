"""One small HTTP wrapper: HTTPS only, timeouts, size cap, friendly errors (never leaks tokens)."""
from __future__ import annotations

from typing import Any

MAX_BYTES = 10 * 1024 * 1024


class ProviderError(Exception):
    def __init__(self, message: str, *, status: int | None = None, code: str | None = None, auth: bool = False):
        super().__init__(message)
        self.status, self.code, self.auth = status, code, auth


class HttpClient:
    def __init__(self, timeout: float = 15, session=None):
        import requests
        self._requests = requests
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = "UnvBloc/0.1"

    def request(self, method: str, url: str, *, headers: dict | None = None, params: dict | None = None,
                json: Any = None, data: Any = None) -> Any:
        if not url.lower().startswith("https://"):
            raise ProviderError("Only secure (https) connections are allowed.")
        rq = self._requests
        try:
            r = self.session.request(method, url, headers=headers, params=params, json=json, data=data,
                                     timeout=self.timeout)
        except rq.exceptions.SSLError as exc:
            raise ProviderError("Secure connection failed (certificate problem).") from exc
        except rq.exceptions.RequestException as exc:
            raise ProviderError("Network error: could not reach the server.") from exc
        if len(r.content) > MAX_BYTES:
            raise ProviderError("The server sent an unexpectedly large response.")
        payload = None
        if r.content:
            try:
                payload = r.json()
            except ValueError:
                payload = None
        if r.status_code >= 400:
            code = payload.get("error") if isinstance(payload, dict) else None
            msg = None
            if isinstance(payload, dict):
                msg = payload.get("error_description") or payload.get("message") or payload.get("error")
            raise ProviderError(str(msg or f"HTTP {r.status_code}")[:200], status=r.status_code,
                                code=str(code) if code else None, auth=r.status_code in (401, 403))
        return payload
