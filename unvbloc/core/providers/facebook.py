"""Facebook provider (Meta exposes Pages only; no personal feed/requests/inbox)."""
from __future__ import annotations

from ..http import HttpClient, ProviderError
from .base import LoginField, LoginResult, LoginStep, Provider


class FacebookProvider(Provider):
    key = "facebook"
    label = "Facebook"
    color = "#1877F2"
    capabilities = frozenset()

    def login_start(self) -> LoginStep:
        return LoginStep(
            title="Add Facebook",
            message="Meta only exposes Pages (not personal feeds, requests or inbox) to third-party apps. Personal Facebook integration is not available.",
            fields=[],
        )

    def login_next(self, step: LoginStep, values: dict) -> LoginResult:
        raise ProviderError("Facebook personal integration is not available.")