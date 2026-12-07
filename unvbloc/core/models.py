"""Plain data classes shared by providers, the service layer and the UI (no Kivy here)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Media:
    kind: str                 # "image" | "video"
    url: str
    preview_url: str = ""
    alt: str = ""


@dataclass
class Account:
    id: str                   # "<provider>:<handle>", unique
    provider: str
    handle: str
    display_name: str
    enabled: bool = True
    extra: dict = field(default_factory=dict)   # NON-secret info only (server URL, DID, ...)

    def to_dict(self) -> dict:
        return {"id": self.id, "provider": self.provider, "handle": self.handle,
                "display_name": self.display_name, "enabled": self.enabled, "extra": self.extra}

    @classmethod
    def from_dict(cls, d: dict) -> "Account":
        return cls(id=str(d["id"]), provider=str(d["provider"]), handle=str(d.get("handle", "")),
                   display_name=str(d.get("display_name", "")), enabled=bool(d.get("enabled", True)),
                   extra=dict(d.get("extra", {})))


@dataclass
class Post:
    id: str
    account_id: str
    provider: str
    author_name: str
    author_handle: str
    text: str
    created_at: datetime
    url: str = ""
    avatar_url: str = ""
    note: str = ""            # e.g. "Boosted by Alice"
    media: tuple = ()

    @property
    def is_reel(self) -> bool:
        return any(m.kind == "video" for m in self.media)


@dataclass
class FriendRequest:
    id: str
    account_id: str
    provider: str
    remote_id: str
    name: str
    handle: str
    kind: str                 # "follow_request" (can accept/decline) | "new_follower" (info only)
    created_at: datetime
    url: str = ""
    avatar_url: str = ""
    actionable: bool = False


@dataclass
class Conversation:
    id: str
    account_id: str
    provider: str
    title: str
    last_text: str
    last_at: datetime
    unread: int = 0
    meta: dict = field(default_factory=dict)    # provider-specific ids needed to fetch/send


@dataclass
class Message:
    id: str
    conversation_id: str
    sender: str
    text: str
    created_at: datetime
    mine: bool = False


@dataclass
class PostResult:
    account_id: str
    ok: bool
    detail: str = ""


@dataclass
class Collected:
    """Result of asking every enabled account for something: partial failures are kept, not fatal."""
    items: list = field(default_factory=list)
    errors: dict = field(default_factory=dict)    # account label -> human readable message
