"""Fake data so the app can be tried without OS permissions, and so tests have a day to look at."""

from __future__ import annotations

import sqlite3

from focus import store
from focus.summary import WindowSummary

# (state word, number of 5 minute cells). Same shape as the mockup's day.
DAY_PLAN = [
    ("away", 6), ("focused", 8), ("locked", 14), ("focused", 6), ("drift", 3), ("grumpy", 2),
    ("focused", 9), ("away", 9), ("locked", 12), ("focused", 7), ("drift", 4), ("focused", 2),
]

LOOK = {
    # keys, mouse, scrolls, idle seconds, switches, app, app category, site category
    "locked": (16, 4, 0, 0.5, 0, "Code", "work", None),
    "focused": (8, 5, 0, 1.0, 0, "Code", "work", None),
    "drift": (1, 2, 4, 2.0, 1, "Safari", "web", "video"),
    "grumpy": (1, 2, 6, 2.0, 1, "Safari", "web", "social"),
    "away": (0, 0, 0, 120.0, 0, "Finder", "other", None),
}


def window_for(look: str, start: float, step: int) -> WindowSummary:
    keys, mouse, scrolls, idle, switches, app, app_cat, site_cat = LOOK[look]
    wobble = (step * 7) % 3 - 1  # -1, 0 or 1, so rows are not all the same
    keys = max(0, keys + wobble * (2 if keys else 0))
    return WindowSummary(
        start=start, end=start + 5.0, app=app, app_switches=switches if step % 12 == 0 else 0,
        key_presses=keys, key_interval_mean=0.3 if keys > 1 else None,
        key_interval_std=0.2 if keys > 1 else None, mouse_events=mouse, idle_seconds=idle,
        scroll_events=scrolls, app_category=app_cat, site_category=site_cat,
    )


def seed_day(conn: sqlite3.Connection, day_start_ts: float, first_hour: int = 8, plan=DAY_PLAN) -> float:
    """Writes the plan from first_hour on. Returns the time where it ends."""
    t = day_start_ts + first_hour * 3600
    step = 0
    for look, cells in plan:
        for _ in range(cells):
            if look == "grumpy":
                nudge_id = store.log_nudge(conn, t + 30, "scrolling")
                store.set_nudge_feedback(conn, nudge_id, fair=True)
            for _ in range(60):  # 60 windows of 5 s is one 5 minute cell
                store.insert(conn, window_for(look, t, step))
                t += 5.0
                step += 1
    return t


class DemoSampler:
    """Stands in for FocusSampler: one scripted window per tick, no keyboard or mouse needed."""

    SCRIPT = [("locked", 90), ("focused", 60), ("drift", 36), ("focused", 40), ("away", 24)]

    def __init__(self, clock) -> None:
        self.clock = clock
        self.window_start = clock()
        self.step = 0

    def poll_app(self) -> None:
        pass

    def tick(self) -> WindowSummary:
        total = sum(n for _, n in self.SCRIPT)
        position = self.step % total
        for look, n in self.SCRIPT:
            if position < n:
                break
            position -= n
        now = self.clock()
        row = window_for(look, self.window_start, self.step)
        row = WindowSummary(**{**row.__dict__, "start": self.window_start, "end": now})
        self.window_start = now
        self.step += 1
        return row
