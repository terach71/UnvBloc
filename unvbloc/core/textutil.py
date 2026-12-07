"""Text and time helpers (pure Python, no Kivy)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser


class _Stripper(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "p":
            self.parts.append("\n\n")
        elif tag in ("div", "li"):
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def strip_html(value: str | None) -> str:
    """Turn the HTML some servers send into safe plain text (we never render HTML)."""
    if not value:
        return ""
    p = _Stripper()
    p.feed(value)
    p.close()
    return re.sub(r"\n{3,}", "\n\n", "".join(p.parts)).strip()


def parse_iso(value: str | None) -> datetime:
    """Parse ISO-8601 timestamps from any server into an aware UTC datetime (falls back to 'now')."""
    now = datetime.now(timezone.utc)
    if not value:
        return now
    s = value.strip().replace("Z", "+00:00")
    s = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), s)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return now
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def relative_time(dt: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    secs = max(0, int((now - dt).total_seconds()))
    if secs < 60:
        return "now"
    if secs < 3600:
        return f"{secs // 60}m"
    if secs < 86400:
        return f"{secs // 3600}h"
    if secs < 7 * 86400:
        return f"{secs // 86400}d"
    return dt.astimezone().strftime("%d %b")


def day_label(dt: datetime, now: datetime | None = None, tz=None) -> str:
    tz = tz or datetime.now().astimezone().tzinfo
    now = (now or datetime.now(timezone.utc)).astimezone(tz)
    d = dt.astimezone(tz).date()
    if d == now.date():
        return "Today"
    if d == (now - timedelta(days=1)).date():
        return "Yesterday"
    return dt.astimezone(tz).strftime("%a %d %b")


def clip(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def initial(name: str) -> str:
    for ch in name or "":
        if ch.isalnum():
            return ch.upper()
    return "?"
