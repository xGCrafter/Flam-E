"""Turn raw input timestamps into one summary row per window.

Privacy rule: this module only ever sees timestamps, an app name and two
category words (like "social" or "chat"). It never receives key identities, key
contents, mouse positions, window titles, page titles or web addresses, and
WindowSummary has no field that could hold them. A web address is turned into a
category word on the Mac (categories.py) and thrown away right there.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class WindowSummary:
    """One stored row: what happened in [start, end)."""

    start: float  # unix seconds
    end: float  # unix seconds
    app: str | None  # frontmost app name at window end, or None if unknown
    app_switches: int  # frontmost-app changes seen in the window
    key_presses: int
    key_interval_mean: float | None  # seconds between presses; None if fewer than 2
    key_interval_std: float | None
    mouse_events: int
    idle_seconds: float  # seconds since the last key or mouse event, at window end
    scroll_events: int = 0  # scroll wheel / trackpad scroll ticks in the window
    app_category: str | None = None  # "work", "chat", "social", ... (see categories.py)
    site_category: str | None = None  # same words, only when the frontmost app is a browser


def summarize_window(
    start: float,
    end: float,
    key_times: Sequence[float],
    mouse_times: Sequence[float],
    app: str | None,
    app_switches: int,
    last_input_before_start: float | None,
    scroll_times: Sequence[float] = (),
    app_category: str | None = None,
    site_category: str | None = None,
) -> WindowSummary:
    """Build a WindowSummary from timestamps that fall inside [start, end).

    key_times and mouse_times may contain values outside the window; they are
    filtered here. last_input_before_start is the most recent input time seen
    before this window (None if there was none), so idle time is correct even
    when the window itself is quiet.
    """
    if end <= start:
        raise ValueError("window end must be after start")

    keys = sorted(t for t in key_times if start <= t < end)
    mouse_count = sum(1 for t in mouse_times if start <= t < end)
    scroll_count = sum(1 for t in scroll_times if start <= t < end)

    intervals = [b - a for a, b in zip(keys, keys[1:])]
    # Mean needs one interval (two presses). Std needs two intervals (three
    # presses): with one sample it would be 0.0, which falsely reads as "perfectly regular".
    mean = statistics.fmean(intervals) if intervals else None
    std = statistics.pstdev(intervals) if len(intervals) >= 2 else None

    candidates = [t for t in (last_input_before_start,) if t is not None]
    candidates += [t for t in key_times if start <= t < end]
    candidates += [t for t in mouse_times if start <= t < end]
    candidates += [t for t in scroll_times if start <= t < end]  # scrolling is input too
    last_input = max(candidates) if candidates else None
    if last_input is None:
        idle = end - start
    else:
        idle = max(0.0, end - last_input)

    return WindowSummary(
        start=start,
        end=end,
        app=app,
        app_switches=app_switches,
        key_presses=len(keys),
        key_interval_mean=mean,
        key_interval_std=std,
        mouse_events=mouse_count,
        idle_seconds=idle,
        scroll_events=scroll_count,
        app_category=app_category,
        site_category=site_category,
    )
