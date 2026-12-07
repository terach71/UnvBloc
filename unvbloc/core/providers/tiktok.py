"""TikTok provider (Login Kit/Display API very limited)."""
from __future__ import annotations

from ..http import HttpClient, ProviderError
from .base import LoginField, LoginResult, LoginStep, Provider


class TikTokProvider(Provider):
    key = "tiktok"
    label = "TikTok"
    color = "#000000"
    capabilities = frozenset()

    def login_start(self) -> LoginStep:
        return LoginStep(
            title="Add TikTok",
            message="TikTok Login Kit/Display API are very limited; no feed, inbox or reels access.",
            fields=[],
        )

    def login_next(self, step: LoginStep, values: dict) -> LoginResult:
        raise ProviderError("TikTok integration is not available.")