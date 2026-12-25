"""Flam-E's mood and warnings, from simple rules. No clock and no OS in here.

These rules are the BASELINE. Later the classifier in Phase 6 replaces them, and
the thumbs up / thumbs down on each warning tells us how good the rules were.

Everything takes a list of WindowSummary (oldest first) and the current time.
"""

from __future__ import annotations

from dataclasses import dataclass

from focus import categories
from focus.summary import WindowSummary

# ---- numbers you can tune ---------------------------------------------------
SCROLL_LOOKBACK = 180  # seconds
SCROLL_WINDOWS_NEEDED = 8  # windows (5 s each) that had scrolling, so about 40 s of it
CHAT_LOOKBACK = 240
VIDEO_LOOKBACK = 300
HOP_LOOKBACK = 300
HOP_SWITCHES = 12  # app switches in HOP_LOOKBACK
SHARE_NEEDED = 0.8  # how much of the lookback must be in that category
COOLDOWN = 600  # seconds between two warnings
AWAY_IDLE = 60  # a window with this much idle time counts as "away"
GRUMPY_SECONDS = 120  # how long the flame stays grumpy after a warning

DISTRACTING = {categories.SOCIAL, categories.VIDEO}

# mood names are the sprite names in the labeller app (Flam-E-labeller)
FOCUSED = "focused"
LOCKED_IN = "locked_in"
DRIFTING = "drifting"
GRUMPY = "grumpy"
PAUSED = "paused"


@dataclass(frozen=True)
class Nudge:
    kind: str  # "scrolling", "video", "texting" or "hopping"
    message: str


def window_category(w: WindowSummary) -> str | None:
    return categories.category_of_window(w.app_category, w.site_category)


def last_seconds(windows: list[WindowSummary], now: float, seconds: float) -> list[WindowSummary]:
    return [w for w in windows if w.end > now - seconds]


def covers(windows: list[WindowSummary], seconds: float) -> bool:
    """True if the windows add up to at least 90% of the lookback (the logger was running)."""
    total = sum(w.end - w.start for w in windows)
    return total >= 0.9 * seconds


def share_in(windows: list[WindowSummary], wanted: set[str]) -> float:
    if not windows:
        return 0.0
    count = 0
    for w in windows:
        if window_category(w) in wanted:
            count += 1
    return count / len(windows)


def is_away(windows: list[WindowSummary]) -> bool:
    if not windows:
        return True
    away = sum(1 for w in windows if w.idle_seconds >= AWAY_IDLE)
    return away / len(windows) >= 0.7


def check_nudge(
    windows: list[WindowSummary], now: float, last_nudge: float | None
) -> Nudge | None:
    """Returns a warning if the last few minutes look like a distraction, else None."""
    if last_nudge is not None and now - last_nudge < COOLDOWN:
        return None

    # scrolling on a social or video site
    recent = last_seconds(windows, now, SCROLL_LOOKBACK)
    if covers(recent, SCROLL_LOOKBACK) and share_in(recent, DISTRACTING) >= SHARE_NEEDED:
        scrolling = sum(1 for w in recent if w.scroll_events > 0)
        if scrolling >= SCROLL_WINDOWS_NEEDED:
            return Nudge("scrolling", "That's a lot of scrolling. Back to work?")

    # watching video without touching the keyboard
    recent = last_seconds(windows, now, VIDEO_LOOKBACK)
    if covers(recent, VIDEO_LOOKBACK) and share_in(recent, {categories.VIDEO}) >= SHARE_NEEDED:
        typed = sum(w.key_presses for w in recent)
        if typed < 20:
            return Nudge("video", "Still watching? That's five minutes now.")

    # texting: a chat app or chat site almost the whole time
    recent = last_seconds(windows, now, CHAT_LOOKBACK)
    if covers(recent, CHAT_LOOKBACK) and share_in(recent, {categories.CHAT}) >= SHARE_NEEDED:
        return Nudge("texting", "Still texting? That was four minutes.")

    # jumping between apps
    recent = last_seconds(windows, now, HOP_LOOKBACK)
    if covers(recent, HOP_LOOKBACK):
        switches = sum(w.app_switches for w in recent)
        if switches >= HOP_SWITCHES:
            return Nudge("hopping", f"{switches} app switches in five minutes. Pick one.")

    return None


def current_mood(windows: list[WindowSummary], now: float, grumpy_until: float) -> str:
    """Which sprite to show right now."""
    if now < grumpy_until:
        return GRUMPY

    if is_away(last_seconds(windows, now, 180)):
        return DRIFTING

    # locked in: 15 quiet, busy minutes with almost no app switching
    recent = last_seconds(windows, now, 900)
    if covers(recent, 900):
        active = sum(1 for w in recent if w.key_presses + w.mouse_events + w.scroll_events > 0)
        switches = sum(w.app_switches for w in recent)
        distracting = share_in(recent, DISTRACTING | {categories.CHAT})
        if active / len(recent) >= 0.5 and switches <= 4 and distracting < 0.1:
            return LOCKED_IN
    return FOCUSED


def session_minutes(windows: list[WindowSummary], now: float) -> int:
    """Minutes since the last long break (5 minutes with no input). Not a streak, just 'this session'."""
    if not windows:
        return 0
    start = windows[0].start
    for w in windows:
        if w.idle_seconds >= 300:
            start = w.end
    return max(0, int((now - start) // 60))


CALL_CAPABLE = {"Discord", "Slack", "WhatsApp", "discord.exe", "slack.exe", "whatsapp.exe"}


def in_call(windows: list[WindowSummary], now: float) -> bool:
    """True if the last 30 seconds were in a call app or a meeting website.

    Discord, Slack and WhatsApp can be a call or just a chat and Flam-E cannot tell. As a guess,
    a minute in one of them with no typing at all counts as a call. (The "I'm in a meeting"
    switch in the menu is the sure way.)
    """
    recent = last_seconds(windows, now, 30)
    if share_in(recent, {categories.MEETING}) >= 0.5:
        return True
    minute = last_seconds(windows, now, 60)
    if covers(minute, 60):
        quiet = all(w.key_presses == 0 for w in minute)
        return quiet and all(w.app in CALL_CAPABLE for w in minute)
    return False
