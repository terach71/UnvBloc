"""Settings + secret storage.

* Settings (accounts list, toggles) are plain JSON in the app's private data folder.
* Secrets (tokens) go to the OS keychain when one is available (macOS Keychain, Windows, Linux);
  otherwise to a 0600 file inside the app's private folder. On Android that folder is
  sandboxed per-app by the OS. (Roadmap: Android Keystore via pyjnius.)
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .models import Account

SERVICE_NAME = "UnvBloc"


def atomic_write_text(path: Path, text: str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class SecretStore:
    def __init__(self, directory: str | Path, use_keyring: bool = True):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.dir, 0o700)
        except OSError:
            pass
        self._file = self.dir / "secrets.json"
        self._keyring = None
        if use_keyring:
            try:
                import keyring
                from keyring.backends import fail
                if not isinstance(keyring.get_keyring(), fail.Keyring):
                    self._keyring = keyring
            except Exception:
                self._keyring = None

    @property
    def backend(self) -> str:
        return "keychain" if self._keyring else "private file"

    def _read(self) -> dict:
        try:
            return json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def get(self, key: str) -> str | None:
        if self._keyring:
            return self._keyring.get_password(SERVICE_NAME, key)
        return self._read().get(key)

    def set(self, key: str, value: str) -> None:
        if self._keyring:
            self._keyring.set_password(SERVICE_NAME, key, value)
            return
        data = self._read()
        data[key] = value
        atomic_write_text(self._file, json.dumps(data))

    def delete(self, key: str) -> None:
        if self._keyring:
            try:
                self._keyring.delete_password(SERVICE_NAME, key)
            except Exception:
                pass
            return
        data = self._read()
        if data.pop(key, None) is not None:
            atomic_write_text(self._file, json.dumps(data))


class Settings:
    DEFAULTS = {"version": 1, "accounts": [], "reels": {"enabled": True, "platforms": {}}}

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data = json.loads(json.dumps(self.DEFAULTS))
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.data.update(loaded)
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        atomic_write_text(self.path, json.dumps(self.data, indent=2))

    # accounts
    def accounts(self) -> list[Account]:
        out = []
        for d in self.data.get("accounts", []):
            try:
                out.append(Account.from_dict(d))
            except (KeyError, TypeError):
                continue
        return out

    def set_accounts(self, accounts: list[Account]) -> None:
        self.data["accounts"] = [a.to_dict() for a in accounts]
        self.save()

    # reels switches
    def reels_enabled(self) -> bool:
        return bool(self.data["reels"].get("enabled", True))

    def set_reels_enabled(self, value: bool) -> None:
        self.data["reels"]["enabled"] = bool(value)
        self.save()

    def reel_platform_enabled(self, key: str) -> bool:
        return bool(self.data["reels"].get("platforms", {}).get(key, True))

    def set_reel_platform_enabled(self, key: str, value: bool) -> None:
        self.data["reels"].setdefault("platforms", {})[key] = bool(value)
        self.save()
