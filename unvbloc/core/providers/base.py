"""Provider plug-in interface. One class per platform; the UI never talks to a platform directly."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from ..http import HttpClient, ProviderError
from ..models import Account, Conversation, FriendRequest, Message, Post
from ..storage import SecretStore

FEED, REQUESTS, MESSAGES, POST = "feed", "requests", "messages", "post"


@dataclass
class LoginField:
    key: str
    label: str
    secret: bool = False
    hint: str = ""
    default: str = ""


@dataclass
class LoginStep:
    title: str
    message: str
    fields: list = field(default_factory=list)
    open_url: str = ""
    state: dict = field(default_factory=dict)


@dataclass
class LoginResult:
    account: Account
    creds: dict


class AccountSession:
    """An account plus its secrets. Providers read/modify `creds`, then call `save()`."""

    def __init__(self, account: Account, secrets: SecretStore):
        self.account, self._secrets = account, secrets
        self._creds: dict | None = None

    @property
    def key(self) -> str:
        return f"creds:{self.account.id}"

    @property
    def creds(self) -> dict:
        if self._creds is None:
            try:
                self._creds = json.loads(self._secrets.get(self.key) or "{}")
            except ValueError:
                self._creds = {}
        return self._creds

    def save(self) -> None:
        self._secrets.set(self.key, json.dumps(self.creds))


def _unsupported(*_a, **_k):
    raise ProviderError("This platform does not support that.")


class Provider:
    key = ""
    label = ""
    color = "#888888"
    capabilities: frozenset = frozenset()
    max_chars: int | None = None

    def __init__(self, http: HttpClient):
        self.http = http

    def supports(self, cap: str) -> bool:
        return cap in self.capabilities

    def login_start(self) -> LoginStep:
        raise NotImplementedError

    def login_next(self, step: LoginStep, values: dict):
        raise NotImplementedError

    fetch_feed = _unsupported            # (session, limit) -> list[Post]
    fetch_requests = _unsupported        # (session) -> list[FriendRequest]
    respond_request = _unsupported       # (session, request, accept)
    fetch_conversations = _unsupported   # (session) -> list[Conversation]
    fetch_messages = _unsupported        # (session, conversation) -> list[Message] oldest first
    send_message = _unsupported          # (session, conversation, text) -> Message
    publish = _unsupported               # (session, text) -> url or id
