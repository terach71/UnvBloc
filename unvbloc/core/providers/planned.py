"""Platforms we deliberately do NOT fake. Shown in the app with the honest reason."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Planned:
    key: str
    label: str
    note: str


PLANNED = [
    Planned("reddit", "Reddit", "Official OAuth API exists (inbox, feeds); commercial-use limits apply. Planned."),
]
