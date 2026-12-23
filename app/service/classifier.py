"""Turns recent windows into one of five states.

RuleClassifier is the baseline. When the trained model exists it gets its own class with the
same classify() method and the app picks it instead. Nothing else in the app changes.
"""

from __future__ import annotations

from focus import nudges
from focus.summary import WindowSummary

LOCKED_IN = "locked_in"
FOCUSED = "focused"
DRIFTING = "drifting"
GRUMPY = "grumpy"
AWAY = "away"

STATES = (LOCKED_IN, FOCUSED, DRIFTING, GRUMPY, AWAY)

WORDS = {
    LOCKED_IN: "Locked in",
    FOCUSED: "Focused",
    DRIFTING: "Drifting",
    GRUMPY: "Grumpy",
    AWAY: "Away",
}

# sprite names in docs/preview
SPRITES = {
    LOCKED_IN: "happy",
    FOCUSED: "content",
    DRIFTING: "curious",
    GRUMPY: "frustrated",
    AWAY: "sleepy",
}


class RuleClassifier:
    def __init__(self, away_after_seconds: float = 300.0) -> None:
        self.away_after_seconds = away_after_seconds

    def classify(self, windows: list[WindowSummary], now: float, grumpy_until: float = 0.0) -> str:
        """windows are oldest first. Returns one of STATES."""
        if now < grumpy_until:
            return GRUMPY
        if self.is_away(windows, now):
            return AWAY

        recent = nudges.last_seconds(windows, now, 180)
        if nudges.is_away(recent):
            return DRIFTING
        if nudges.share_in(recent, nudges.DISTRACTING | {"chat"}) >= 0.5:
            return DRIFTING

        if nudges.current_mood(windows, now, 0.0) == nudges.LOCKED_IN:
            return LOCKED_IN
        return FOCUSED

    def is_away(self, windows: list[WindowSummary], now: float) -> bool:
        """No key, mouse or scroll for away_after_seconds (or nothing recorded at all)."""
        if not windows:
            return True
        last_input = None
        for w in windows:
            if w.key_presses + w.mouse_events + w.scroll_events > 0:
                last_input = w.end
        if last_input is None:
            last_input = windows[0].start
        return now - last_input >= self.away_after_seconds
