"""Snapchat provider (no public API for personal feeds/chats)."""
from __future__ import annotations

from ..http import HttpClient, ProviderError
from .base import LoginField, LoginResult, LoginStep, Provider


class SnapchatProvider(Provider):
    key = "snapchat"
    label = "Snapchat"
    color = "#FFFC00"
    capabilities = frozenset()

    def login_start(self) -> LoginStep:
        return LoginStep(
            title="Add Snapchat",
            message="Snapchat offers no public API for personal feeds or chats.",
            fields=[],
        )

    def login_next(self, step: LoginStep, values: dict) -> LoginResult:
        raise ProviderError("Snapchat integration is not available.")