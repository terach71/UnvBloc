"""YouTube provider via Google OAuth device flow (read-only scope; no personal feed/inbox)."""
from __future__ import annotations

import time

from ..http import HttpClient, ProviderError
from ..models import Account
from .base import LoginField, LoginResult, LoginStep, Provider, AccountSession

CLIENT_ID = "PLACEHOLDER_CLIENT_ID"
SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
DEVICE_CODE_URL = "https://oauth2.googleapis.com/device/code"
TOKEN_URL = "https://oauth2.googleapis.com/token"


class YouTubeProvider(Provider):
    key = "youtube"
    label = "YouTube"
    color = "#FF0000"
    capabilities = frozenset()

    def login_start(self) -> LoginStep:
        data = self.http.request("POST", DEVICE_CODE_URL, data={
            "client_id": CLIENT_ID, "scope": SCOPE,
        })
        if not isinstance(data, dict):
            raise ProviderError("Unexpected response from Google.")
        return LoginStep(
            title="Add YouTube",
            message=f"Go to {data.get('verification_url')} and enter code: {data.get('user_code')}. Then press Next.",
            open_url=data.get("verification_url", ""),
            fields=[],
            state={
                "device_code": data.get("device_code"),
                "interval": data.get("interval", 5),
                "expires_in": data.get("expires_in", 1800),
                "started": time.time(),
            },
        )

    def login_next(self, step: LoginStep, values: dict) -> LoginResult:
        state = step.state or {}
        device_code = state.get("device_code")
        if not device_code:
            raise ProviderError("Missing device code; start again.")
        try:
            data = self.http.request("POST", TOKEN_URL, data={
                "client_id": CLIENT_ID,
                "device_code": device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            })
        except ProviderError as e:
            msg = str(e).lower()
            if "authorization_pending" in msg or "slow_down" in msg:
                raise ProviderError("Authorization pending. Complete the browser step, then press Next again.")
            raise
        if not isinstance(data, dict) or "access_token" not in data:
            raise ProviderError("No access token returned.")
        token = data["access_token"]
        acct = Account(id=f"youtube:{token[:8]}", provider="youtube",
                       display_name="YouTube", handle="youtube")
        return LoginResult(account=acct, creds={"access_token": token})