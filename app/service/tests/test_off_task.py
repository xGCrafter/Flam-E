"""Tests for database-only off-task flags."""

from __future__ import annotations

import csv
import dataclasses
import sqlite3

from app.service.bridge import Bridge
from app.service.engine import Engine
from app.service.off_task import OFF_TASK_SECONDS, OffTaskTracker
from app.service.task_set import TaskSet
from focus import store
from focus.summary import WindowSummary


class FakeClock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def off_row(start: float, site: str) -> WindowSummary:
    return WindowSummary(
        start=start, end=start + 5.0, app="Safari", app_switches=0,
        key_presses=0, key_interval_mean=None, key_interval_std=None,
        mouse_events=0, idle_seconds=5.0, scroll_events=0,
        app_category="web", site_category=site,
    )


def qualified_task_set(category: str = "video") -> tuple[TaskSet, float]:
    task = TaskSet()
    task.start_session(0.0)
    task.observe("Safari", "youtube.com", None, category, 5.0)
    return task, 5.0


def test_off_task_flags_only_after_two_contiguous_minutes() -> None:
    task, now = qualified_task_set()
    tracker = OffTaskTracker(task)
    episode = None
    for step in range(24):
        episode = tracker.observe(off_row(step * 5.0, "video"))
        if step < 23:
            assert episode is None
    assert episode == (0.0, OFF_TASK_SECONDS)


def test_off_task_requires_category_not_in_set_and_available_context() -> None:
    task, _ = qualified_task_set()
    tracker = OffTaskTracker(task)

    task.allow("Safari", "youtube.com", None)
    for step in range(30):
        assert tracker.observe(off_row(step * 5.0, "video")) is None

    in_set_task, _ = qualified_task_set()
    in_set_tracker = OffTaskTracker(in_set_task)
    for step in range(30):
        assert in_set_tracker.observe(off_row(step * 5.0, "chat")) is None

    unavailable = TaskSet()
    unavailable.start_session(0.0)
    unavailable.observe("Safari", None, None, "video", 5.0)
    assert not unavailable.current_available()
    no_context_tracker = OffTaskTracker(unavailable)
    for step in range(30):
        assert no_context_tracker.observe(off_row(step * 5.0, "video")) is None


def test_off_task_resets_on_task_switch_and_explicit_reset() -> None:
    task, _ = qualified_task_set()
    tracker = OffTaskTracker(task)
    for step in range(20):
        assert tracker.observe(off_row(step * 5.0, "video")) is None
    tracker.reset()
    for step in range(23):
        assert tracker.observe(off_row((20 + step) * 5.0, "video")) is None
    assert tracker.observe(off_row(43 * 5.0, "video")) == (100.0, 220.0)

    in_set_task, _ = qualified_task_set()
    in_set_task.allow("Safari", "youtube.com", None)
    switch_tracker = OffTaskTracker(in_set_task)
    for step in range(20):
        switch_tracker.observe(off_row(step * 5.0, "video"))
    assert switch_tracker.observe(off_row(20 * 5.0, "video")) is None


class ContextSampler:
    def __init__(self, clock: FakeClock, task_set: TaskSet, site: str) -> None:
        self.clock = clock
        self.task_set = task_set
        self.site = site

    def poll_app(self) -> None:
        pass

    def tick(self) -> WindowSummary:
        now = self.clock()
        self.task_set.observe("Safari", "youtube.com", None, self.site, now)
        return off_row(now - 5.0, self.site)


def test_engine_flags_database_rows_and_keeps_csv_unchanged(tmp_path) -> None:
    conn = store.connect(tmp_path / "focus.sqlite")
    clock = FakeClock(1000.0)
    task_set = TaskSet()
    engine = Engine(conn, ContextSampler(clock, task_set, "video"), clock, task_set=task_set)
    engine.start_session()
    for _ in range(24):
        clock.now += 5.0
        engine.tick()
    count = conn.execute("SELECT COUNT(*) FROM windows WHERE off_task = 1").fetchone()[0]
    assert count == 24
    out = tmp_path / "out.csv"
    bridge = Bridge(engine)
    bridge.handle({"cmd": "export", "path": str(out)})
    with open(out, newline="") as handle:
        rows = list(csv.reader(handle))
    assert "off_task" not in rows[0]
    assert all("off_task" not in row for row in rows)
    assert "off_task" not in {field.name for field in dataclasses.fields(WindowSummary)}
    conn.close()


def test_engine_pause_and_session_end_reset_off_task_episode(tmp_path) -> None:
    conn = store.connect(tmp_path / "focus.sqlite")
    clock = FakeClock(1000.0)
    task_set = TaskSet()
    engine = Engine(conn, ContextSampler(clock, task_set, "video"), clock, task_set=task_set)
    engine.start_session()
    for _ in range(20):
        clock.now += 5.0
        engine.tick()
    engine.pause(1)
    for _ in range(1):
        clock.now += 5.0
        engine.tick()
    engine.resume()
    for _ in range(23):
        clock.now += 5.0
        engine.tick()
    assert conn.execute("SELECT COUNT(*) FROM windows WHERE off_task = 1").fetchone()[0] == 0
    clock.now += 5.0
    engine.tick()
    assert conn.execute("SELECT COUNT(*) FROM windows WHERE off_task = 1").fetchone()[0] == 24
    engine.end_session()
    engine.start_session()
    for _ in range(23):
        clock.now += 5.0
        engine.tick()
    assert conn.execute("SELECT COUNT(*) FROM windows WHERE off_task = 1").fetchone()[0] == 24
    conn.close()


def test_old_database_gets_the_off_task_column(tmp_path) -> None:
    path = tmp_path / "old.sqlite"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE windows (start REAL, end REAL)")
    raw.commit()
    raw.close()
    conn = store.connect(path)
    columns = [row[1] for row in conn.execute("PRAGMA table_info(windows)")]
    assert "off_task" in columns
    conn.close()
