"""X (Twitter) provider (free tier allows posting only; reads require paid tier)."""
from __future__ import annotations

from ..http import HttpClient, ProviderError
from .base import LoginField, LoginResult, LoginStep, Provider


class XProvider(Provider):
    key = "x"
    label = "X (Twitter)"
    color = "#000000"
    capabilities = frozenset()

    def login_start(self) -> LoginStep:
        return LoginStep(
            title="Add X",
            message="Reading feeds and DMs requires a paid API tier; free tier allows posting only.",
            fields=[],
        )

    def login_next(self, step: LoginStep, values: dict) -> LoginResult:
        raise ProviderError("X integration is not available yet.")