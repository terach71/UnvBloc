import json
from datetime import datetime, timezone

import pytest

from fakes import FakeHttp
from unvbloc.core import textutil
from unvbloc.core.http import ProviderError
from unvbloc.core.models import Account
from unvbloc.core.providers.base import AccountSession, LoginResult
from unvbloc.core.providers.bluesky import BlueskyProvider
from unvbloc.core.providers.mastodon import MastodonProvider, normalize_instance
from unvbloc.core.service import Service
from unvbloc.core.storage import SecretStore, Settings

NOW = "2026-01-02T10:00:00.000Z"


# ── text helpers ────────────────────────────────────────────────────────────
def test_strip_html_and_time():
    assert textutil.strip_html("<p>a &amp; b</p><p>c<br>d</p>") == "a & b\n\nc\nd"
    assert textutil.parse_iso("2026-01-02T10:00:00Z").hour == 10
    assert textutil.relative_time(textutil.parse_iso("2026-01-02T10:00:00Z"),
                                  textutil.parse_iso("2026-01-02T12:30:00Z")) == "2h"


# ── storage ─────────────────────────────────────────────────────────────────
def test_secret_store_file_backend_is_private(tmp_path):
    s = SecretStore(tmp_path / "d", use_keyring=False)
    s.set("k", "v")
    assert s.get("k") == "v"
    assert (tmp_path / "d" / "secrets.json").stat().st_mode & 0o077 == 0
    s.delete("k")
    assert s.get("k") is None


def test_settings_roundtrip(tmp_path):
    st = Settings(tmp_path / "s.json")
    st.set_accounts([Account("a:b", "a", "@b", "B", extra={"x": 1})])
    st.set_reel_platform_enabled("mastodon", False)
    st2 = Settings(tmp_path / "s.json")
    assert st2.accounts()[0].extra == {"x": 1}
    assert st2.reel_platform_enabled("mastodon") is False and st2.reel_platform_enabled("bluesky") is True


# ── Mastodon ────────────────────────────────────────────────────────────────
def test_normalize_instance():
    assert normalize_instance("https://Mastodon.Social/@x") == "https://mastodon.social"
    for bad in ("", "localhost", "evil.com@x.org", "a b.com"):
        with pytest.raises(ProviderError):
            normalize_instance(bad)


def mastodon_session(tmp_path, http):
    acc = Account("mastodon:me@m.social", "mastodon", "@me@m.social", "Me",
                  extra={"base": "https://m.social", "remote_id": "1"})
    secrets = SecretStore(tmp_path, use_keyring=False)
    secrets.set("creds:" + acc.id, json.dumps({"token": "T0K"}))
    return MastodonProvider(http), AccountSession(acc, secrets)


def test_mastodon_login_flow():
    http = FakeHttp()
    http.add("POST", "/api/v1/apps", {"client_id": "cid", "client_secret": "sec"})
    http.add("POST", "/oauth/token", {"access_token": "tok"})
    http.add("GET", "verify_credentials", {"id": "9", "username": "ann", "display_name": "Ann"})
    p = MastodonProvider(http)
    step = p.login_next(p.login_start(), {"instance": "Mastodon.Social"})
    assert step.open_url.startswith("https://mastodon.social/oauth/authorize?") and "cid" in step.open_url
    res = p.login_next(step, {"code": " abc "})
    assert isinstance(res, LoginResult) and res.account.id == "mastodon:ann@mastodon.social"
    assert res.creds == {"token": "tok"}
    assert http.calls[1][2]["data"]["code"] == "abc"


def test_mastodon_feed_mapping(tmp_path):
    http = FakeHttp()
    acc = {"username": "bob", "acct": "bob@x.org", "display_name": "Bob", "avatar": "https://x/a.png"}
    http.add("GET", "/timelines/home", [
        {"id": "1", "created_at": NOW, "content": "<p>hi <b>there</b></p>", "url": "https://x/1", "account": acc,
         "reblog": None, "spoiler_text": "",
         "media_attachments": [{"type": "video", "url": "https://x/v.mp4", "preview_url": "https://x/p.jpg"},
                               {"type": "image", "url": "http://insecure/i.png", "preview_url": "http://insecure/p"}]},
        {"id": "2", "created_at": NOW, "content": "", "account": acc, "media_attachments": [],
         "reblog": {"id": "3", "created_at": NOW, "content": "<p>orig</p>", "spoiler_text": "spoil", "url": "https://x/3",
                    "account": {"username": "cat", "acct": "cat", "display_name": "Cat"}, "media_attachments": []}}])
    p, s = mastodon_session(tmp_path, http)
    posts = p.fetch_feed(s)
    assert posts[0].text == "hi there" and posts[0].is_reel and len(posts[0].media) == 1   # http image dropped
    assert posts[1].note == "Boosted by Bob" and posts[1].author_name == "Cat" and posts[1].text.startswith("CW: spoil")
    assert http.calls[0][2]["headers"]["Authorization"] == "Bearer T0K"


def test_mastodon_requests_dm_and_post(tmp_path):
    http = FakeHttp()
    http.add("GET", "/follow_requests", [{"id": "7", "username": "z", "acct": "z@q.org", "display_name": "Zed"}])
    http.add("GET", "/notifications", [{"id": "5", "created_at": NOW, "account": {"id": "8", "username": "y", "acct": "y"}}])
    http.add("POST", "/follow_requests/7/authorize", {})
    http.add("GET", "/conversations", [{"id": "c1", "unread": True, "accounts": [{"username": "z", "acct": "z@q.org", "display_name": "Zed"}],
                                         "last_status": {"id": "50", "content": "<p>yo</p>", "created_at": NOW}}])
    http.add("GET", "/statuses/50/context", {"ancestors": [{"id": "49", "content": "first", "created_at": "2026-01-02T09:00:00Z",
                                                            "account": {"id": "1", "username": "me"}}], "descendants": []})
    http.add("GET", "/statuses/50", {"id": "50", "content": "<p>yo</p>", "created_at": NOW, "account": {"id": "2", "username": "z"}})
    http.add("POST", "/conversations/c1/read", {})
    http.add("POST", "/api/v1/statuses", lambda kw: {"id": "51", "created_at": NOW, "url": "https://x/51", "echo": kw["json"]})
    p, s = mastodon_session(tmp_path, http)

    reqs = p.fetch_requests(s)
    assert [r.kind for r in reqs] == ["follow_request", "new_follower"] and reqs[0].actionable
    p.respond_request(s, reqs[0], True)
    assert any("/follow_requests/7/authorize" in c[1] for c in http.calls)

    conv = p.fetch_conversations(s)[0]
    assert conv.title == "Zed" and conv.unread == 1 and conv.last_text == "yo"
    msgs = p.fetch_messages(s, conv)
    assert [m.text for m in msgs] == ["first", "yo"] and [m.mine for m in msgs] == [True, False]
    p.send_message(s, conv, "hello")
    body = [c for c in http.calls if c[0] == "POST" and c[1].endswith("/api/v1/statuses")][-1][2]["json"]
    assert body == {"status": "@z@q.org hello", "visibility": "direct", "in_reply_to_id": "50"}
    assert p.publish(s, "post!") == "https://x/51"


# ── Bluesky ─────────────────────────────────────────────────────────────────
def bsky_session(tmp_path, http, creds=None):
    acc = Account("bluesky:me.bsky.social", "bluesky", "@me.bsky.social", "Me",
                  extra={"server": "https://bsky.social", "did": "did:plc:me"})
    secrets = SecretStore(tmp_path, use_keyring=False)
    secrets.set("creds:" + acc.id, json.dumps(creds or {"access": "A1", "refresh": "R1"}))
    return BlueskyProvider(http), AccountSession(acc, secrets)


def test_bluesky_login_rejects_non_https_server():
    p = BlueskyProvider(FakeHttp())
    with pytest.raises(ProviderError):
        p.login_next(p.login_start(), {"handle": "a", "password": "b", "server": "http://evil"})


def test_bluesky_login_ok():
    http = FakeHttp()
    http.add("POST", "createSession", {"did": "did:plc:1", "handle": "ann.bsky.social", "accessJwt": "A", "refreshJwt": "R"})
    http.add("GET", "getProfile", {"displayName": "Ann"})
    res = BlueskyProvider(http).login_next(None, {"handle": "@Ann.bsky.social ", "password": " pw ", "server": ""})
    assert res.account.id == "bluesky:ann.bsky.social" and res.creds == {"access": "A", "refresh": "R"}
    assert http.calls[0][2]["json"] == {"identifier": "Ann.bsky.social", "password": "pw"}


def test_bluesky_feed_requests_chat_post(tmp_path):
    http = FakeHttp()
    author = {"did": "did:plc:o", "handle": "o.bsky.social", "displayName": "Olive"}
    http.add("GET", "getTimeline", {"feed": [
        {"post": {"uri": "at://did:plc:o/app.bsky.feed.post/abc", "author": author, "record": {"text": "hello", "createdAt": NOW},
                  "embed": {"$type": "app.bsky.embed.recordWithMedia#view",
                            "media": {"$type": "app.bsky.embed.video#view", "playlist": "https://v/p.m3u8", "thumbnail": "https://v/t.jpg"}}},
         "reason": {"$type": "app.bsky.feed.defs#reasonRepost", "by": {"handle": "r.bsky.social", "displayName": "Rae"}}}]})
    http.add("GET", "listNotifications", {"notifications": [
        {"reason": "like", "author": author, "uri": "u1", "indexedAt": NOW},
        {"reason": "follow", "author": author, "uri": "u2", "indexedAt": NOW}]})
    http.add("GET", "listConvos", {"convos": [{"id": "cv1", "unreadCount": 2, "members": [
        {"did": "did:plc:me", "handle": "me"}, {"did": "did:plc:o", "handle": "o", "displayName": "Olive"}],
        "lastMessage": {"text": "ping", "sentAt": NOW}}]})
    http.add("GET", "getMessages", {"messages": [
        {"id": "2", "text": "pong", "sentAt": "2026-01-02T10:01:00Z", "sender": {"did": "did:plc:me"}},
        {"id": "1", "text": "ping", "sentAt": NOW, "sender": {"did": "did:plc:o"}},
        {"id": "3", "$type": "deletedMessageView", "sentAt": NOW}]})
    http.add("POST", "updateRead", {})
    http.add("POST", "sendMessage", {"id": "9", "sentAt": NOW})
    http.add("POST", "createRecord", {"uri": "at://did:plc:me/app.bsky.feed.post/zzz"})
    p, s = bsky_session(tmp_path, http)

    post = p.fetch_feed(s)[0]
    assert post.is_reel and post.note == "Reposted by Rae" and post.url == "https://bsky.app/profile/o.bsky.social/post/abc"
    assert [r.kind for r in p.fetch_requests(s)] == ["new_follower"]
    conv = p.fetch_conversations(s)[0]
    assert conv.title == "Olive" and conv.unread == 2
    msgs = p.fetch_messages(s, conv)
    assert [m.text for m in msgs] == ["ping", "pong"] and [m.mine for m in msgs] == [False, True]
    p.send_message(s, conv, "yo")
    chat_calls = [c for c in http.calls if "sendMessage" in c[1]]
    assert chat_calls[0][2]["headers"]["atproto-proxy"].startswith("did:web:api.bsky.chat")
    assert p.publish(s, "hi").endswith("/post/zzz")


def test_bluesky_refreshes_expired_token_once(tmp_path):
    http = FakeHttp()
    state = {"n": 0}

    def timeline(kw):
        state["n"] += 1
        if kw["headers"]["Authorization"] == "Bearer A1":
            raise ProviderError("expired", status=400, code="ExpiredToken")
        return {"feed": []}

    http.add("GET", "getTimeline", timeline)
    http.add("POST", "refreshSession", {"accessJwt": "A2", "refreshJwt": "R2"})
    p, s = bsky_session(tmp_path, http)
    assert p.fetch_feed(s) == [] and state["n"] == 2
    assert s.creds["access"] == "A2" and json.loads(s._secrets.get(s.key))["refresh"] == "R2"


# ── Service ─────────────────────────────────────────────────────────────────
def make_service(tmp_path):
    return Service(tmp_path / "data", http=FakeHttp(), secrets=SecretStore(tmp_path / "data", use_keyring=False))


def add_demo(svc):
    step = svc.login_start("demo")
    return svc.login_next("demo", step, {})


def test_service_demo_end_to_end(tmp_path):
    svc = make_service(tmp_path)
    acc = add_demo(svc)
    assert acc.id == "demo:you" and svc.accounts()[0].provider == "demo"

    feed = svc.refresh_feed()
    assert len(feed.items) == 7 and feed.items[0].created_at >= feed.items[-1].created_at and not feed.errors
    assert len(svc.reels()) == 2
    svc.set_reel_platform_enabled("demo", False)
    assert svc.reels() == []
    svc.set_reel_platform_enabled("demo", True)
    svc.set_reels_enabled(False)
    assert svc.reels() == []

    reqs = svc.refresh_requests().items
    assert reqs[0].actionable and not reqs[-1].actionable
    svc.respond(reqs[0], True)
    assert len(svc.refresh_requests().items) == 2

    conv = svc.refresh_conversations().items[0]
    svc.send_message(conv, " hi ")
    assert svc.messages(conv)[-1].text == "hi" and svc.messages(conv)[-1].mine
    with pytest.raises(ProviderError):
        svc.send_message(conv, "   ")


def test_service_isolates_failures_and_limits(tmp_path):
    svc = make_service(tmp_path)
    add_demo(svc)
    bad = Account("mastodon:x@y.org", "mastodon", "@x@y.org", "X", extra={"base": "https://y.org"})
    svc.settings.set_accounts(svc.accounts() + [bad])
    svc.http.add("GET", "/timelines/home", ProviderError("nope", status=401, auth=True))
    res = svc.refresh_feed()
    assert len(res.items) == 7 and list(res.errors) == ["Mastodon @x@y.org"] and "re-add" in list(res.errors.values())[0]

    assert svc.char_limit(["demo:you", "mastodon:x@y.org"]) == 280
    out = {r.account_id: r for r in svc.publish("a" * 300, ["demo:you", "mastodon:x@y.org"])}
    assert not out["demo:you"].ok and "Too long" in out["demo:you"].detail
    ok = svc.publish("short", ["demo:you"])[0]
    assert ok.ok
    assert not svc.publish("  ", ["demo:you"])[0].ok


def test_service_toggle_and_remove(tmp_path):
    svc = make_service(tmp_path)
    add_demo(svc)
    svc.set_enabled("demo:you", False)
    assert svc.refresh_feed().items == []
    svc.remove_account("demo:you")
    assert svc.accounts() == [] and svc.secrets.get("creds:demo:you") is None
