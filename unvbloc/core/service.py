"""Service layer: merges every connected account into one stream. No Kivy imports."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .http import HttpClient, ProviderError
from .models import (Account, Collected, Conversation, FriendRequest, Message, Post, PostResult)
from .providers import build_registry
from .providers.base import (FEED, MESSAGES, POST, REQUESTS, AccountSession, LoginResult, LoginStep)
from .storage import SecretStore, Settings

log = logging.getLogger("unvbloc")


def describe_error(exc: Exception) -> str:
    if isinstance(exc, ProviderError):
        if exc.auth:
            return "Sign-in expired or access denied. Remove and re-add this account."
        return str(exc)
    log.exception("Unexpected provider failure", exc_info=exc)
    return "Unexpected error."


class Service:
    def __init__(self, data_dir: str | Path, http=None, secrets: SecretStore | None = None):
        self.data_dir = Path(data_dir)
        self.settings = Settings(self.data_dir / "settings.json")
        self.secrets = secrets or SecretStore(self.data_dir)
        self.http = http or HttpClient()
        self.providers = build_registry(self.http)
        self._last_feed: list[Post] = []

    # ── accounts ──────────────────────────────────────────────────────────
    def accounts(self, only_enabled: bool = False) -> list[Account]:
        accs = self.settings.accounts()
        return [a for a in accs if a.enabled] if only_enabled else accs

    def account(self, account_id: str) -> Account | None:
        return next((a for a in self.settings.accounts() if a.id == account_id), None)

    def label(self, account: Account) -> str:
        return f"{self.providers[account.provider].label} {account.handle}"

    def login_start(self, provider_key: str) -> LoginStep:
        return self.providers[provider_key].login_start()

    def login_next(self, provider_key: str, step: LoginStep, values: dict):
        """Returns the next LoginStep, or the saved Account when sign-in is complete."""
        result = self.providers[provider_key].login_next(step, values)
        if isinstance(result, LoginStep):
            return result
        assert isinstance(result, LoginResult)
        session = AccountSession(result.account, self.secrets)
        session.creds.update(result.creds)
        session.save()
        accs = [a for a in self.settings.accounts() if a.id != result.account.id] + [result.account]
        self.settings.set_accounts(accs)
        return result.account

    def remove_account(self, account_id: str) -> None:
        self.secrets.delete(f"creds:{account_id}")
        self.settings.set_accounts([a for a in self.settings.accounts() if a.id != account_id])

    def set_enabled(self, account_id: str, enabled: bool) -> None:
        accs = self.settings.accounts()
        for a in accs:
            if a.id == account_id:
                a.enabled = enabled
        self.settings.set_accounts(accs)

    # ── reels switches ────────────────────────────────────────────────────
    def reels_enabled(self) -> bool:
        return self.settings.reels_enabled()

    def set_reels_enabled(self, value: bool) -> None:
        self.settings.set_reels_enabled(value)

    def reel_platform_enabled(self, key: str) -> bool:
        return self.settings.reel_platform_enabled(key)

    def set_reel_platform_enabled(self, key: str, value: bool) -> None:
        self.settings.set_reel_platform_enabled(key, value)

    # ── fan-out helper ────────────────────────────────────────────────────
    def _gather(self, capability: str, call) -> Collected:
        out = Collected()
        targets = [a for a in self.accounts(only_enabled=True) if self.providers[a.provider].supports(capability)]
        if not targets:
            return out

        def work(account: Account):
            provider = self.providers[account.provider]
            return account, call(provider, AccountSession(account, self.secrets))

        with ThreadPoolExecutor(max_workers=min(6, len(targets))) as pool:
            futures = [(a, pool.submit(work, a)) for a in targets]
            for account, fut in futures:
                try:
                    out.items.extend(fut.result()[1])
                except Exception as exc:  # one broken account must never break the others
                    out.errors[self.label(account)] = describe_error(exc)
        return out

    # ── reading ───────────────────────────────────────────────────────────
    def refresh_feed(self) -> Collected:
        res = self._gather(FEED, lambda p, s: p.fetch_feed(s, 40))
        res.items.sort(key=lambda p: p.created_at, reverse=True)      # newest first
        self._last_feed = list(res.items)
        return res

    def refresh_requests(self) -> Collected:
        res = self._gather(REQUESTS, lambda p, s: p.fetch_requests(s))
        res.items.sort(key=lambda r: (not r.actionable, -r.created_at.timestamp()))
        return res

    def refresh_conversations(self) -> Collected:
        res = self._gather(MESSAGES, lambda p, s: p.fetch_conversations(s))
        res.items.sort(key=lambda c: c.last_at, reverse=True)
        return res

    def reels(self) -> list[Post]:
        if not self.reels_enabled():
            return []
        return [p for p in self._last_feed if p.is_reel and self.reel_platform_enabled(p.provider)]

    # ── acting ────────────────────────────────────────────────────────────
    def _session(self, account_id: str) -> tuple[Account, AccountSession]:
        account = self.account(account_id)
        if account is None:
            raise ProviderError("That account is no longer connected.")
        return account, AccountSession(account, self.secrets)

    def respond(self, req: FriendRequest, accept: bool) -> None:
        account, s = self._session(req.account_id)
        self.providers[account.provider].respond_request(s, req, accept)

    def messages(self, conv: Conversation) -> list[Message]:
        account, s = self._session(conv.account_id)
        return self.providers[account.provider].fetch_messages(s, conv)

    def send_message(self, conv: Conversation, text: str) -> Message:
        text = text.strip()
        if not text:
            raise ProviderError("Type a message first.")
        account, s = self._session(conv.account_id)
        return self.providers[account.provider].send_message(s, conv, text)

    def char_limit(self, account_ids: list[str]) -> int | None:
        limits = []
        for aid in account_ids:
            acc = self.account(aid)
            if acc and self.providers[acc.provider].max_chars:
                limits.append(self.providers[acc.provider].max_chars)
        return min(limits) if limits else None

    def publish(self, text: str, account_ids: list[str]) -> list[PostResult]:
        text = text.strip()
        results: list[PostResult] = []
        if not text:
            return [PostResult(a, False, "Nothing to post.") for a in account_ids]

        def one(aid: str) -> PostResult:
            try:
                account, s = self._session(aid)
                provider = self.providers[account.provider]
                if not provider.supports(POST):
                    return PostResult(aid, False, "Posting is not supported.")
                if provider.max_chars and len(text) > provider.max_chars:
                    return PostResult(aid, False, f"Too long ({len(text)}/{provider.max_chars}).")
                return PostResult(aid, True, str(provider.publish(s, text)))
            except Exception as exc:
                return PostResult(aid, False, describe_error(exc))

        if account_ids:
            with ThreadPoolExecutor(max_workers=min(6, len(account_ids))) as pool:
                results = list(pool.map(one, account_ids))
        return results
