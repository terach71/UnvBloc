"""Offline demo account so the whole UI can be explored without signing in anywhere."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..models import Account, Conversation, FriendRequest, Media, Message, Post
from .base import FEED, MESSAGES, POST, REQUESTS, LoginResult, LoginStep, Provider

SAMPLE_POSTS = [  # (name, handle, text, minutes_ago, has_video)
    ("Maya Rao", "@maya", "Just shipped the first build of our new app. Tired but happy!", 4, False),
    ("Dev Kapoor", "@dev", "Reel: sunrise timelapse from the hills this morning.", 22, True),
    ("Lena Fischer", "@lena", "Anyone up for a weekend hike? Weather looks perfect.", 61, False),
    ("Arjun Mehta", "@arjun", "Hot take: tabs vs spaces was never the real problem.", 190, False),
    ("Sofia Alvarez", "@sofia", "Reel: 30-second pasta recipe that actually works.", 340, True),
    ("Maya Rao", "@maya", "Reading about secure token storage on mobile. Rabbit hole.", 1500, False),
    ("Noah Kim", "@noah", "New blog post is up. Link in profile.", 1700, False),
]


class DemoProvider(Provider):
    key = "demo"
    label = "Demo"
    color = "#B05CE0"
    capabilities = frozenset({FEED, REQUESTS, MESSAGES, POST})
    max_chars = 280

    def __init__(self, http):
        super().__init__(http)
        self._requests: dict = {}
        self._messages: dict = {}

    def login_start(self) -> LoginStep:
        return LoginStep("Add demo account", "Adds a fake account with sample posts, requests and chats so "
                         "you can explore UnvBloc without signing in anywhere.", [])

    def login_next(self, step, values):
        return LoginResult(Account("demo:you", self.key, "@you", "Demo You"), {})

    def fetch_feed(self, s, limit=40):
        now = datetime.now(timezone.utc)
        out = []
        for i, (name, handle, text, mins, video) in enumerate(SAMPLE_POSTS):
            media = (Media("video", "https://example.com/reel", ""),) if video else ()
            out.append(Post(f"{s.account.id}:p{i}", s.account.id, self.key, name, handle, text,
                            now - timedelta(minutes=mins), url="https://example.com/post", media=media))
        return out

    def fetch_requests(self, s):
        if s.account.id not in self._requests:
            now = datetime.now(timezone.utc)
            self._requests[s.account.id] = [
                FriendRequest(f"{s.account.id}:fr1", s.account.id, self.key, "1", "Iris Wong", "@iris",
                              "follow_request", now - timedelta(hours=2), actionable=True),
                FriendRequest(f"{s.account.id}:fr2", s.account.id, self.key, "2", "Tom Baker", "@tom",
                              "follow_request", now - timedelta(hours=5), actionable=True),
                FriendRequest(f"{s.account.id}:nf1", s.account.id, self.key, "3", "Priya N", "@priya",
                              "new_follower", now - timedelta(days=1)),
            ]
        return list(self._requests[s.account.id])

    def respond_request(self, s, req, accept):
        self._requests[s.account.id] = [r for r in self._requests.get(s.account.id, []) if r.id != req.id]

    def fetch_conversations(self, s):
        now = datetime.now(timezone.utc)
        for cid, who in (("c1", "Maya Rao"), ("c2", "Weekend hikers")):
            full = f"{s.account.id}:{cid}"
            self._messages.setdefault(full, [
                Message("m1", full, who, "Hey! Are you free this weekend?", now - timedelta(minutes=50), False)])
        return [Conversation(f"{s.account.id}:{cid}", s.account.id, self.key, who,
                             self._messages[f"{s.account.id}:{cid}"][-1].text,
                             self._messages[f"{s.account.id}:{cid}"][-1].created_at,
                             unread=1 if cid == "c1" else 0)
                for cid, who in (("c1", "Maya Rao"), ("c2", "Weekend hikers"))]

    def fetch_messages(self, s, conv):
        return list(self._messages.get(conv.id, []))

    def send_message(self, s, conv, text):
        m = Message(f"m{len(self._messages.get(conv.id, [])) + 1}", conv.id, "You", text,
                    datetime.now(timezone.utc), True)
        self._messages.setdefault(conv.id, []).append(m)
        return m

    def publish(self, s, text):
        return "demo"
