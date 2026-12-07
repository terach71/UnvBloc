"""Telegram provider via the Bot API (posting only; personal feeds/DMs are not available)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from ..http import HttpClient, ProviderError
from ..models import Account, Post
from ..storage import SecretStore
from .base import FEED, LoginField, LoginResult, LoginStep, POST, Provider, AccountSession


class TelegramProvider(Provider):
    key = "telegram"
    label = "Telegram"
    color = "#26A5E4"
    capabilities = frozenset({POST})
    max_chars = 4096

    def login_start(self) -> LoginStep:
        return LoginStep(
            title="Add Telegram",
            message="Create a bot via @BotFather and paste its token. Posting goes to the chat/channel id you specify.",
            fields=[
                LoginField("bot_token", "Bot token", secret=True),
                LoginField("chat_id", "Chat/channel id", hint="@channel or numeric id"),
            ],
        )

    def login_next(self, step: LoginStep, values: dict) -> LoginResult:
        token = (values.get("bot_token") or "").strip()
        chat_id = (values.get("chat_id") or "").strip()
        if not token or not chat_id:
            raise ProviderError("Bot token and chat id are required.")
        acct = Account(id=f"telegram:{chat_id}", provider="telegram",
                       display_name=f"Telegram {chat_id}", handle=chat_id)
        creds = {"bot_token": token, "chat_id": chat_id}
        return LoginResult(account=acct, creds=creds)

    def publish(self, session: AccountSession, text: str) -> str:
        token = session.creds["bot_token"]
        chat_id = session.creds["chat_id"]
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = self.http.request("POST", url, json={"chat_id": chat_id, "text": text})
        mid = data.get("result", {}).get("message_id")
        return str(mid) if mid is not None else ""