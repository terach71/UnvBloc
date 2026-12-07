"""Mastodon (any server) via the official REST API + OAuth2.

Login uses the out-of-band flow: the browser shows a one-time code which the user pastes into the
app. The password is never seen by UnvBloc.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from urllib.parse import urlencode

from ..http import ProviderError
from ..models import Account, Conversation, FriendRequest, Media, Message, Post
from ..textutil import parse_iso, strip_html
from .base import (FEED, MESSAGES, POST, REQUESTS, LoginField, LoginResult, LoginStep, Provider)

REDIRECT = "urn:ietf:wg:oauth:2.0:oob"
SCOPES = "read write follow"
HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")


def normalize_instance(value: str) -> str:
    v = re.sub(r"^https?://", "", (value or "").strip().lower()).split("/")[0]
    if "@" in v or not HOST_RE.match(v):
        raise ProviderError("Enter a server name such as mastodon.social")
    return "https://" + v


def _https(url: str) -> str:
    return url if (url or "").startswith("https://") else ""


class MastodonProvider(Provider):
    key = "mastodon"
    label = "Mastodon"
    color = "#6364FF"
    capabilities = frozenset({FEED, REQUESTS, MESSAGES, POST})
    max_chars = 500

    # ---- login -------------------------------------------------------------
    def login_start(self) -> LoginStep:
        return LoginStep("Connect Mastodon", "Enter the server your account lives on.",
                         [LoginField("instance", "Server", hint="mastodon.social")])

    def login_next(self, step: LoginStep, values: dict):
        if "base" not in step.state:
            base = normalize_instance(values.get("instance", ""))
            app = self.http.request("POST", f"{base}/api/v1/apps", data={
                "client_name": "UnvBloc", "redirect_uris": REDIRECT, "scopes": SCOPES})
            url = f"{base}/oauth/authorize?" + urlencode({
                "client_id": app["client_id"], "scope": SCOPES, "redirect_uri": REDIRECT, "response_type": "code"})
            return LoginStep(
                "Authorize UnvBloc",
                "A page on your Mastodon server will open. Approve access, then copy the code it shows "
                "and paste it below.",
                [LoginField("code", "Authorization code")], open_url=url,
                state={"base": base, "client_id": app["client_id"], "client_secret": app["client_secret"]})
        st = step.state
        tok = self.http.request("POST", f"{st['base']}/oauth/token", data={
            "grant_type": "authorization_code", "code": values.get("code", "").strip(),
            "client_id": st["client_id"], "client_secret": st["client_secret"],
            "redirect_uri": REDIRECT, "scope": SCOPES})
        token = tok["access_token"]
        me = self.http.request("GET", f"{st['base']}/api/v1/accounts/verify_credentials",
                               headers={"Authorization": f"Bearer {token}"})
        host = st["base"].split("//")[1]
        handle = f"@{me['username']}@{host}"
        account = Account(id=f"mastodon:{me['username']}@{host}", provider=self.key, handle=handle,
                          display_name=me.get("display_name") or me["username"],
                          extra={"base": st["base"], "remote_id": str(me["id"])})
        return LoginResult(account, {"token": token})

    # ---- helpers -----------------------------------------------------------
    def _call(self, s, method, path, **kw):
        headers = {"Authorization": f"Bearer {s.creds.get('token', '')}"}
        headers.update(kw.pop("headers", {}))
        return self.http.request(method, s.account.extra["base"] + path, headers=headers, **kw)

    @staticmethod
    def _media(st: dict) -> tuple:
        out = []
        for m in st.get("media_attachments", []):
            kind = m.get("type")
            url, prev = _https(m.get("url", "")), _https(m.get("preview_url", ""))
            if kind == "image" and url:
                out.append(Media("image", url, prev or url, m.get("description") or ""))
            elif kind in ("video", "gifv") and url:
                out.append(Media("video", url, prev, m.get("description") or ""))
        return tuple(out)

    # ---- feed --------------------------------------------------------------
    def fetch_feed(self, s, limit: int = 40) -> list[Post]:
        posts = []
        for st in self._call(s, "GET", "/api/v1/timelines/home", params={"limit": limit}) or []:
            note, inner = "", st
            if st.get("reblog"):
                note = "Boosted by " + (st["account"].get("display_name") or st["account"]["acct"])
                inner = st["reblog"]
            acc = inner["account"]
            text = strip_html(inner.get("content"))
            if inner.get("spoiler_text"):
                text = f"CW: {inner['spoiler_text']}\n{text}".strip()
            posts.append(Post(
                id=f"{s.account.id}:{st['id']}", account_id=s.account.id, provider=self.key,
                author_name=acc.get("display_name") or acc["username"], author_handle="@" + acc["acct"],
                text=text, created_at=parse_iso(inner.get("created_at")), url=_https(inner.get("url") or ""),
                avatar_url=_https(acc.get("avatar", "")), note=note, media=self._media(inner)))
        return posts

    # ---- requests ----------------------------------------------------------
    def fetch_requests(self, s) -> list[FriendRequest]:
        out = []
        now = datetime.now(timezone.utc)
        for a in self._call(s, "GET", "/api/v1/follow_requests", params={"limit": 40}) or []:
            out.append(FriendRequest(
                id=f"{s.account.id}:fr:{a['id']}", account_id=s.account.id, provider=self.key,
                remote_id=str(a["id"]), name=a.get("display_name") or a["username"], handle="@" + a["acct"],
                kind="follow_request", created_at=now, url=_https(a.get("url", "")),
                avatar_url=_https(a.get("avatar", "")), actionable=True))
        notes = self._call(s, "GET", "/api/v1/notifications", params={"types[]": ["follow"], "limit": 20}) or []
        for n in notes:
            a = n["account"]
            out.append(FriendRequest(
                id=f"{s.account.id}:nf:{n['id']}", account_id=s.account.id, provider=self.key,
                remote_id=str(a["id"]), name=a.get("display_name") or a["username"], handle="@" + a["acct"],
                kind="new_follower", created_at=parse_iso(n.get("created_at")), url=_https(a.get("url", "")),
                avatar_url=_https(a.get("avatar", ""))))
        return out

    def respond_request(self, s, req: FriendRequest, accept: bool) -> None:
        action = "authorize" if accept else "reject"
        self._call(s, "POST", f"/api/v1/follow_requests/{req.remote_id}/{action}")

    # ---- direct messages ---------------------------------------------------
    def fetch_conversations(self, s) -> list[Conversation]:
        out = []
        for c in self._call(s, "GET", "/api/v1/conversations", params={"limit": 30}) or []:
            last = c.get("last_status") or {}
            people = c.get("accounts") or []
            out.append(Conversation(
                id=f"{s.account.id}:c:{c['id']}", account_id=s.account.id, provider=self.key,
                title=", ".join(p.get("display_name") or p["username"] for p in people) or "Conversation",
                last_text=strip_html(last.get("content")), last_at=parse_iso(last.get("created_at")),
                unread=1 if c.get("unread") else 0,
                meta={"remote_id": str(c["id"]), "last_status_id": str(last.get("id", "")),
                      "accts": [p["acct"] for p in people]}))
        return out

    def fetch_messages(self, s, conv: Conversation) -> list[Message]:
        sid = conv.meta.get("last_status_id")
        if not sid:
            return []
        ctx = self._call(s, "GET", f"/api/v1/statuses/{sid}/context") or {}
        last = self._call(s, "GET", f"/api/v1/statuses/{sid}")
        items = list(ctx.get("ancestors", [])) + [last] + list(ctx.get("descendants", []))
        me = s.account.extra.get("remote_id")
        msgs = [Message(id=str(st["id"]), conversation_id=conv.id,
                        sender=st["account"].get("display_name") or st["account"]["username"],
                        text=strip_html(st.get("content")), created_at=parse_iso(st.get("created_at")),
                        mine=str(st["account"]["id"]) == me)
                for st in items if st]
        msgs.sort(key=lambda m: m.created_at)
        try:
            self._call(s, "POST", f"/api/v1/conversations/{conv.meta['remote_id']}/read")
        except ProviderError:
            pass
        return msgs

    def send_message(self, s, conv: Conversation, text: str) -> Message:
        mentions = " ".join("@" + a for a in conv.meta.get("accts", []))
        body = {"status": f"{mentions} {text}".strip(), "visibility": "direct"}
        if conv.meta.get("last_status_id"):
            body["in_reply_to_id"] = conv.meta["last_status_id"]
        st = self._call(s, "POST", "/api/v1/statuses", json=body, headers={"Idempotency-Key": uuid.uuid4().hex})
        conv.meta["last_status_id"] = str(st["id"])
        return Message(id=str(st["id"]), conversation_id=conv.id, sender="You", text=text,
                       created_at=parse_iso(st.get("created_at")), mine=True)

    # ---- posting -----------------------------------------------------------
    def publish(self, s, text: str) -> str:
        st = self._call(s, "POST", "/api/v1/statuses", json={"status": text, "visibility": "public"},
                        headers={"Idempotency-Key": uuid.uuid4().hex})
        return st.get("url") or str(st.get("id", ""))
