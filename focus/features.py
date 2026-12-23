"""Turns the last few minutes of WindowSummary rows into numbers a model can use.

The trainer (train/) and the running app both call context_features(), so a model is
always fed the same numbers it learned from. Plain Python, no numpy, so the app can use it.
Privacy: it only reads fields WindowSummary already has (timing, app name, category words).
"""

from __future__ import annotations

import statistics
from typing import Sequence

from focus import categories
from focus.summary import WindowSummary

CONTEXT_SECONDS = 600  # look at the last 10 minutes
MIN_WINDOWS = 24  # fewer than this (about 2 minutes) is too little to judge
IDLE_WINDOW = 30  # a window whose idle_seconds is at least this counts as idle

CATEGORY_WORDS = [
    categories.WORK, categories.CHAT, categories.SOCIAL, categories.VIDEO, categories.MUSIC,
    categories.EMAIL, categories.MEETING, categories.LEARNING, categories.REFERENCE,
    categories.AI, categories.NEWS, categories.SHOPPING, categories.FINANCE, categories.GAMES,
    categories.WEB, categories.OTHER,
]

FEATURE_NAMES = [
    "keys_per_min", "typing_share", "mouse_share", "scroll_share", "idle_share", "max_idle",
    "typing_burstiness", "key_gap_mean", "key_gap_std", "mouse_per_min", "scroll_per_min",
    "switches_per_min", "distinct_apps", "return_share", "longest_stay_share",
] + ["cat_" + word for word in CATEGORY_WORDS]


def last_seconds(windows: Sequence[WindowSummary], now: float, seconds: float) -> list[WindowSummary]:
    return [w for w in windows if now - seconds < w.end <= now]


def window_category(w: WindowSummary) -> str:
    """The site word if there is one, otherwise the app word."""
    return w.site_category or w.app_category or categories.OTHER


def context_features(windows: Sequence[WindowSummary], now: float) -> dict[str, float] | None:
    """The numbers for the 10 minutes before `now`, or None when there is too little data."""
    recent = last_seconds(windows, now, CONTEXT_SECONDS)
    if len(recent) < MIN_WINDOWS:
        return None
    count = len(recent)
    seconds = sum(w.end - w.start for w in recent) or 1.0
    minutes = seconds / 60.0

    keys = [w.key_presses for w in recent]
    key_mean = statistics.fmean(keys)
    burst = statistics.pstdev(keys) / key_mean if key_mean > 0 else 0.0
    gaps = [w.key_interval_mean for w in recent if w.key_interval_mean is not None]
    gap_stds = [w.key_interval_std for w in recent if w.key_interval_std is not None]

    apps = [w.app for w in recent if w.app]
    seen: set[str] = set()
    changes = 0
    returns = 0
    longest = run = 0
    previous = None
    for app in apps:
        if app != previous:
            if previous is not None:
                changes += 1
                if app in seen:
                    returns += 1
            run = 0
        run += 1
        longest = max(longest, run)
        seen.add(app)
        previous = app

    shares = {word: 0.0 for word in CATEGORY_WORDS}
    for w in recent:
        word = window_category(w)
        shares[word if word in shares else categories.OTHER] += 1.0 / count

    features = {
        "keys_per_min": sum(keys) / minutes,
        "typing_share": sum(1 for k in keys if k > 0) / count,
        "mouse_share": sum(1 for w in recent if w.mouse_events > 0) / count,
        "scroll_share": sum(1 for w in recent if w.scroll_events > 0) / count,
        "idle_share": sum(1 for w in recent if w.idle_seconds >= IDLE_WINDOW) / count,
        "max_idle": min(max(w.idle_seconds for w in recent), 600.0),
        "typing_burstiness": min(burst, 5.0),
        "key_gap_mean": statistics.fmean(gaps) if gaps else 0.0,
        "key_gap_std": statistics.fmean(gap_stds) if gap_stds else 0.0,
        "mouse_per_min": sum(w.mouse_events for w in recent) / minutes,
        "scroll_per_min": sum(w.scroll_events for w in recent) / minutes,
        "switches_per_min": sum(w.app_switches for w in recent) / minutes,
        "distinct_apps": float(len(seen)),
        "return_share": returns / changes if changes else 0.0,
        "longest_stay_share": longest / len(apps) if apps else 0.0,
    }
    for word in CATEGORY_WORDS:
        features["cat_" + word] = shares[word]
    return features


def as_vector(features: dict[str, float]) -> list[float]:
    return [features[name] for name in FEATURE_NAMES]
