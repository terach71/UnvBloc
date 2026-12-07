"""WhatsApp provider (Business Cloud API only; personal chats not available)."""
from __future__ import annotations

from ..http import HttpClient, ProviderError
from .base import LoginField, LoginResult, LoginStep, Provider


class WhatsAppProvider(Provider):
    key = "whatsapp"
    label = "WhatsApp"
    color = "#25D366"
    capabilities = frozenset()

    def login_start(self) -> LoginStep:
        return LoginStep(
            title="Add WhatsApp",
            message="Only the Business Cloud API for business numbers. Personal chats are not available.",
            fields=[],
        )

    def login_next(self, step: LoginStep, values: dict) -> LoginResult:
        raise ProviderError("WhatsApp personal integration is not available.")