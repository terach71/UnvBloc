"""Instagram provider (Business/Creator accounts only via Meta API)."""
from __future__ import annotations

from ..http import HttpClient, ProviderError
from .base import LoginField, LoginResult, LoginStep, Provider


class InstagramProvider(Provider):
    key = "instagram"
    label = "Instagram"
    color = "#E4405F"
    capabilities = frozenset()

    def login_start(self) -> LoginStep:
        return LoginStep(
            title="Add Instagram",
            message="Only Business/Creator accounts via Meta's API (after app review). No personal DMs.",
            fields=[],
        )

    def login_next(self, step: LoginStep, values: dict) -> LoginResult:
        raise ProviderError("Instagram personal integration is not available.")