from __future__ import annotations

from ..http import HttpClient
from .base import Provider
from .bluesky import BlueskyProvider
from .demo import DemoProvider
from .facebook import FacebookProvider
from .instagram import InstagramProvider
from .linkedin import LinkedInProvider
from .mastodon import MastodonProvider
from .planned import PLANNED, Planned
from .snapchat import SnapchatProvider
from .telegram import TelegramProvider
from .tiktok import TikTokProvider
from .whatsapp import WhatsAppProvider
from .x import XProvider
from .youtube import YouTubeProvider

PROVIDER_CLASSES = [MastodonProvider, BlueskyProvider, TelegramProvider, YouTubeProvider, FacebookProvider, InstagramProvider, LinkedInProvider, WhatsAppProvider, SnapchatProvider, XProvider, TikTokProvider, DemoProvider]


def build_registry(http: HttpClient) -> dict[str, Provider]:
    return {cls.key: cls(http) for cls in PROVIDER_CLASSES}


__all__ = ["PLANNED", "Planned", "PROVIDER_CLASSES", "Provider", "build_registry"]
