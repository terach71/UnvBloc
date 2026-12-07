"""LinkedIn provider (posting only; no feed/invitations/messages for third-party apps)."""
from __future__ import annotations

from ..http import HttpClient, ProviderError
from .base import LoginField, LoginResult, LoginStep, Provider


class LinkedInProvider(Provider):
    key = "linkedin"
    label = "LinkedIn"
    color = "#0A66C2"
    capabilities = frozenset()

    def login_start(self) -> LoginStep:
        return LoginStep(
            title="Add LinkedIn",
            message="LinkedIn API allows posting only; no feed, invitations or messages for third-party apps.",
            fields=[],
        )

    def login_next(self, step: LoginStep, values: dict) -> LoginResult:
        raise ProviderError("LinkedIn integration is not available yet.")