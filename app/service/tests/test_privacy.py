"""End-to-end privacy checks: a browser title may live only in memory."""

from __future__ import annotations

import json

from app.service.engine import Engine
from app.service.settings import Settings
from app.service.task_set import TaskSet
from focus import store
from focus.summary import WindowSummary

SECRET = "Tax Return Draft 998877 - Google Chrome"


class FakeClock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class LeakyTitleSampler:
    """Sends a unique browser title through the ephemeral context hook on every tick."""

    def __init__(self, clock: FakeClock, task_set: TaskSet) -> None:
        self.clock = clock
        self.task_set = task_set

    def poll_app(self) -> None:
        pass

    def tick(self) -> WindowSummary:
        now = self.clock()
        self.task_set.observe("Google Chrome", "youtube.com", SECRET, "video", now)
        return WindowSummary(
            start=now - 5.0, end=now, app="Google Chrome", app_switches=0,
            key_presses=0, key_interval_mean=None, key_interval_std=None,
            mouse_events=0, idle_seconds=5.0, scroll_events=0,
            app_category="web", site_category="video",
        )


def test_unique_browser_title_never_reaches_events_database_or_csv(tmp_path) -> None:
    conn = store.connect(tmp_path / "focus.sqlite")
    Settings(conn).update({"sensitivity": "strict", "shadow_mode": False})
    clock = FakeClock(1000.0)
    task_set = TaskSet()
    task_set.allow("Code", None, None)
    engine = Engine(conn, LeakyTitleSampler(clock, task_set), clock, task_set=task_set)
    engine.start_session()

    events = []
    for _ in range(63):
        clock.now += 5.0
        events += engine.tick()

    cards = [event for event in events if event["type"] == "rescue"]
    assert len(cards) == 1
    assert cards[0]["window_label"] == "youtube.com"
    assert SECRET not in json.dumps(events)
    assert SECRET not in json.dumps(engine.state_event(clock.now))
    assert not any(SECRET in str(row) for row in conn.execute("SELECT * FROM windows").fetchall())
    for table in ("windows", "nudges", "rescue_events", "sessions", "meta"):
        assert SECRET not in str(conn.execute("SELECT * FROM " + table).fetchall())

    out = tmp_path / "out.csv"
    engine.export_csv(str(out), include_apps=True)
    assert SECRET not in out.read_text(encoding="utf-8")
    conn.close()

    # Scan the raw database files (including WAL/SHM) and every other file on disk,
    # not just the rows SQLite returns.
    for path in tmp_path.rglob("*"):
        if path.is_file():
            raw = path.read_bytes()
            assert SECRET.encode("utf-8") not in raw, f"title leaked into {path.name}"
            assert b"youtube.com" not in raw, f"host leaked into {path.name}"
