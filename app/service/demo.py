"""Fake data so the app can be tried without OS permissions, and so tests have a day to look at."""

from __future__ import annotations

import sqlite3

from app.service.engine import Engine
from app.service.settings import Settings
from app.service.task_set import TaskSet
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


class _SequenceClock:
    def __init__(self, start: float) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


class _SequenceSampler:
    """A browser tab while drifting, then Code while locked in."""

    def __init__(self, clock: _SequenceClock, task_set: TaskSet) -> None:
        self.clock = clock
        self.task_set = task_set
        self.look = "drift"
        self.step = 0

    def poll_app(self) -> None:
        pass

    def tick(self) -> WindowSummary:
        now = self.clock()
        if self.look == "drift":
            self.task_set.observe("Safari", "youtube.com", "Demo video - Safari", "video", now)
        else:
            self.task_set.observe("Code", None, None, "work", now)
        row = window_for(self.look, now - 5.0, self.step)
        self.step += 1
        return row


def run_scripted_sequence(conn: sqlite3.Connection, start: float = 1000.0, os_quiet=None) -> dict:
    """Run the offline demo story without OS permissions or wall-clock waits.

    Drift -> shadow log -> a real rescue card -> "I'm fine" -> quiet period -> flow shield on.
    Returns the observable events and counts for tests and docs.
    """
    clock = _SequenceClock(start)
    task_set = TaskSet()
    sampler = _SequenceSampler(clock, task_set)
    engine = Engine(conn, sampler, clock, task_set=task_set, os_quiet=os_quiet)
    Settings(conn).update({"sensitivity": "strict", "shadow_mode": True, "task_lock": True})
    engine.start_session()
    task_set.allow("Code", None, None)

    events: list[dict] = []
    shadow_seen = False
    for _ in range(60):
        clock.now += engine.window_seconds
        events += engine.tick()
        if conn.execute("SELECT 1 FROM rescue_events WHERE event = 'would_offer' LIMIT 1").fetchone():
            shadow_seen = True
    assert shadow_seen

    engine.update_settings({"shadow_mode": False})
    card = None
    for _ in range(61):
        clock.now += engine.window_seconds
        tick_events = engine.tick()
        events += tick_events
        cards = [event for event in tick_events if event["type"] == "rescue"]
        if cards:
            card = cards[0]
            break
    assert card is not None
    events += engine.respond_rescue("I'm fine")
    quiet_seconds = engine.rescue.quiet_seconds
    quiet_until = clock.now + quiet_seconds

    sampler.look = "locked"
    cards_while_quiet = 0
    shield_event = None
    for _ in range(300):
        clock.now += engine.window_seconds
        tick_events = engine.tick()
        events += tick_events
        if clock.now <= quiet_until:
            cards_while_quiet += sum(1 for event in tick_events if event["type"] == "rescue")
        states = [event for event in tick_events if event["type"] == "state"]
        if shield_event is None and states and states[-1]["shield"]:
            shield_event = states[-1]
    assert shield_event is not None
    return {
        "shadow_logged": shadow_seen,
        "card": card,
        "response": "I'm fine",
        "quiet_seconds": quiet_seconds,
        "cards_while_quiet": cards_while_quiet,
        "shield_on": bool(shield_event["shield"]),
        "events": events,
    }
