"""Bluesky via the official AT Protocol XRPC API, signing in with an *App Password*.

App Passwords are separate, revocable credentials: the user's real password is never needed.
Direct messages need an app password created with "Allow access to your direct messages".
"""
from __future__ import annotations

from datetime import datetime, timezone

from ..http import ProviderError
from ..models import Account, Conversation, FriendRequest, Media, Message, Post
from ..textutil import parse_iso
from .base import (FEED, MESSAGES, POST, REQUESTS, LoginField, LoginResult, LoginStep, Provider)

DEFAULT_SERVER = "https://bsky.social"
CHAT_PROXY = "did:web:api.bsky.chat#bsky_chat"
TOKEN_ERRORS = {"ExpiredToken", "InvalidToken"}


def _https(url: str) -> str:
    return url if (url or "").startswith("https://") else ""


def media_from_embed(embed: dict | None) -> list[Media]:
    if not embed:
        return []
    t = embed.get("$type", "")
    if t.startswith("app.bsky.embed.images"):
        return [Media("image", _https(i.get("fullsize", "")) or _https(i.get("thumb", "")),
                      _https(i.get("thumb", "")), i.get("alt", "")) for i in embed.get("images", [])
                if _https(i.get("fullsize", "")) or _https(i.get("thumb", ""))]
    if t.startswith("app.bsky.embed.video"):
        return [Media("video", _https(embed.get("playlist", "")), _https(embed.get("thumbnail", "")),
                      embed.get("alt", ""))]
    if t.startswith("app.bsky.embed.recordWithMedia"):
        return media_from_embed(embed.get("media"))
    return []


def post_url(handle: str, uri: str) -> str:
    return f"https://bsky.app/profile/{handle}/post/{uri.rsplit('/', 1)[-1]}"


class BlueskyProvider(Provider):
    key = "bluesky"
    label = "Bluesky"
    color = "#1185FE"
    capabilities = frozenset({FEED, REQUESTS, MESSAGES, POST})
    max_chars = 300

    # ---- login -------------------------------------------------------------
    def login_start(self) -> LoginStep:
        return LoginStep(
            "Connect Bluesky",
            "Use an App Password, NOT your main password. Create one at bsky.app > Settings > Privacy and "
            "security > App passwords (tick 'Allow access to your direct messages' to use chats).",
            [LoginField("handle", "Handle", hint="you.bsky.social"),
             LoginField("password", "App password", secret=True, hint="xxxx-xxxx-xxxx-xxxx"),
             LoginField("server", "Server", default=DEFAULT_SERVER)])

    def login_next(self, step: LoginStep, values: dict):
        server = (values.get("server") or DEFAULT_SERVER).strip().rstrip("/")
        if not server.startswith("https://"):
            raise ProviderError("The server must start with https://")
        handle = values.get("handle", "").strip().lstrip("@")
        sess = self.http.request("POST", f"{server}/xrpc/com.atproto.server.createSession",
                                 json={"identifier": handle, "password": values.get("password", "").strip()})
        prof = self.http.request("GET", f"{server}/xrpc/app.bsky.actor.getProfile", params={"actor": sess["did"]},
                                 headers={"Authorization": f"Bearer {sess['accessJwt']}"})
        h = sess.get("handle", handle)
        account = Account(id=f"bluesky:{h}", provider=self.key, handle="@" + h,
                          display_name=prof.get("displayName") or h, extra={"server": server, "did": sess["did"]})
        return LoginResult(account, {"access": sess["accessJwt"], "refresh": sess["refreshJwt"]})

    # ---- helpers -----------------------------------------------------------
    def _xrpc(self, s, method: str, nsid: str, *, params=None, body=None, chat=False, _retry=True):
        server = s.account.extra["server"]
        headers = {"Authorization": f"Bearer {s.creds.get('access', '')}"}
        if chat:
            headers["atproto-proxy"] = CHAT_PROXY
        try:
            return self.http.request(method, f"{server}/xrpc/{nsid}", headers=headers, params=params, json=body)
        except ProviderError as exc:
            if _retry and (exc.code in TOKEN_ERRORS or exc.status == 401) and s.creds.get("refresh"):
                self._refresh(s)
                return self._xrpc(s, method, nsid, params=params, body=body, chat=chat, _retry=False)
            if chat and exc.status in (400, 401) and exc.code in ("InvalidToken", "BadToken"):
                raise ProviderError("Chats are not enabled for this app password. Create a new app password "
                                    "with 'Allow access to your direct messages'.", auth=True) from exc
            raise

    def _refresh(self, s) -> None:
        server = s.account.extra["server"]
        new = self.http.request("POST", f"{server}/xrpc/com.atproto.server.refreshSession",
                                headers={"Authorization": f"Bearer {s.creds['refresh']}"})
        s.creds["access"], s.creds["refresh"] = new["accessJwt"], new["refreshJwt"]
        s.save()

    # ---- feed --------------------------------------------------------------
    def fetch_feed(self, s, limit: int = 40) -> list[Post]:
        data = self._xrpc(s, "GET", "app.bsky.feed.getTimeline", params={"limit": limit}) or {}
        posts = []
        for item in data.get("feed", []):
            p = item.get("post")
            if not p:
                continue
            a, rec = p["author"], p.get("record", {})
            reason = item.get("reason") or {}
            note = ""
            if reason.get("$type", "").endswith("reasonRepost"):
                by = reason.get("by", {})
                note = "Reposted by " + (by.get("displayName") or by.get("handle", ""))
            posts.append(Post(
                id=f"{s.account.id}:{p['uri']}", account_id=s.account.id, provider=self.key,
                author_name=a.get("displayName") or a["handle"], author_handle="@" + a["handle"],
                text=rec.get("text", ""), created_at=parse_iso(rec.get("createdAt") or p.get("indexedAt")),
                url=post_url(a["handle"], p["uri"]), avatar_url=_https(a.get("avatar", "")), note=note,
                media=tuple(media_from_embed(p.get("embed")))))
        return posts

    # ---- requests (Bluesky has no private follow requests: show new followers) ----
    def fetch_requests(self, s) -> list[FriendRequest]:
        data = self._xrpc(s, "GET", "app.bsky.notification.listNotifications", params={"limit": 40}) or {}
        out = []
        for n in data.get("notifications", []):
            if n.get("reason") != "follow":
                continue
            a = n["author"]
            out.append(FriendRequest(
                id=f"{s.account.id}:nf:{n['uri']}", account_id=s.account.id, provider=self.key,
                remote_id=a.get("did", ""), name=a.get("displayName") or a["handle"], handle="@" + a["handle"],
                kind="new_follower", created_at=parse_iso(n.get("indexedAt")),
                url=f"https://bsky.app/profile/{a['handle']}", avatar_url=_https(a.get("avatar", ""))))
        return out

    # ---- chats -------------------------------------------------------------
    def fetch_conversations(self, s) -> list[Conversation]:
        data = self._xrpc(s, "GET", "chat.bsky.convo.listConvos", params={"limit": 30}, chat=True) or {}
        me = s.account.extra.get("did")
        out = []
        for c in data.get("convos", []):
            others = [m for m in c.get("members", []) if m.get("did") != me] or c.get("members", [])
            last = c.get("lastMessage") or {}
            out.append(Conversation(
                id=f"{s.account.id}:c:{c['id']}", account_id=s.account.id, provider=self.key,
                title=", ".join(m.get("displayName") or m.get("handle", "?") for m in others) or "Conversation",
                last_text=last.get("text", ""), last_at=parse_iso(last.get("sentAt")),
                unread=int(c.get("unreadCount", 0)), meta={"remote_id": c["id"]}))
        return out

    def fetch_messages(self, s, conv: Conversation) -> list[Message]:
        data = self._xrpc(s, "GET", "chat.bsky.convo.getMessages",
                          params={"convoId": conv.meta["remote_id"], "limit": 50}, chat=True) or {}
        me = s.account.extra.get("did")
        msgs = [Message(id=m["id"], conversation_id=conv.id, sender=m.get("sender", {}).get("did", ""),
                        text=m["text"], created_at=parse_iso(m.get("sentAt")),
                        mine=m.get("sender", {}).get("did") == me)
                for m in data.get("messages", []) if "text" in m]
        msgs.sort(key=lambda m: m.created_at)
        try:
            self._xrpc(s, "POST", "chat.bsky.convo.updateRead", body={"convoId": conv.meta["remote_id"]}, chat=True)
        except ProviderError:
            pass
        return msgs

    def send_message(self, s, conv: Conversation, text: str) -> Message:
        m = self._xrpc(s, "POST", "chat.bsky.convo.sendMessage", chat=True,
                       body={"convoId": conv.meta["remote_id"], "message": {"text": text}})
        return Message(id=m["id"], conversation_id=conv.id, sender="You", text=text,
                       created_at=parse_iso(m.get("sentAt")), mine=True)

    # ---- posting -----------------------------------------------------------
    def publish(self, s, text: str) -> str:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        res = self._xrpc(s, "POST", "com.atproto.repo.createRecord", body={
            "repo": s.account.extra["did"], "collection": "app.bsky.feed.post",
            "record": {"$type": "app.bsky.feed.post", "text": text, "createdAt": now}})
        return post_url(s.account.handle.lstrip("@"), res["uri"])
