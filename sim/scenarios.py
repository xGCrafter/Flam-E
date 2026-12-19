"""Scripted event streams. Each function returns a list of Ev (see replay.py)."""
from __future__ import annotations

from .replay import EVENTS, Ev

SLEEP_AFTER = 15.0      # engine: idle seconds before Sleepy (kSleepAfterSeconds)


def reaction_table_awake(event: str, at: float = 1.0) -> list[Ev]:
    """One event while awake (Content)."""
    return [Ev(at, event)]


def reaction_table_asleep(event: str) -> list[Ev]:
    """One event after the flame has fallen asleep (nothing for 16 s first)."""
    return [Ev(SLEEP_AFTER + 1.0, event)]


def priority_pair(first: str, second: str, gap: float = 0.5) -> list[Ev]:
    """'second' arrives 'gap' seconds after 'first' (both at the default strength)."""
    return [Ev(1.0, first), Ev(1.0 + gap, second)]


def strength_sweep(event: str, strengths: list[float]) -> list[list[Ev]]:
    return [[Ev(1.0, event, s)] for s in strengths]


def held_sweep(event: str, holds: list[float], strength: float = 0.5) -> list[list[Ev]]:
    return [[Ev(1.0, event, strength, h)] for h in holds]


def idle_only() -> list[Ev]:
    return []


def demo_session() -> list[Ev]:
    """The same varied-blow timeline the terminal demo plays."""
    return [
        Ev(1.0, "GentlePuff", 0.25, 0.4),
        Ev(4.5, "GentlePuff", 0.90, 0.5),
        Ev(8.5, "GentlePuff", 0.40, 2.0),
        Ev(13.0, "HardBlow", 1.00, 0.7),
        Ev(18.0, "Notification"),
        Ev(21.0, "Pet"),
        Ev(24.0, "BlowOut", 1.00, 0.4),
    ]


def all_event_names() -> list[str]:
    return list(EVENTS)
