"""Tests for quiet rescue, shadow logging and bridge responses."""

from __future__ import annotations

import json

import pytest

from app.service.bridge import Bridge
from app.service.engine import Engine
from app.service.rescue import (
    ACCEPTED,
    DISMISSED,
    FALSE_POSITIVE,
    OFFERED,
    WATCHING,
    RescueService,
)
from app.service.settings import Settings
from app.service.task_set import TaskSet
from focus import store
from focus.summary import WindowSummary


class FakeClock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def browser_task(now: float = 0.0) -> TaskSet:
    task = TaskSet()
    task.start_session(0.0)
    task.observe("Safari", "youtube.com", "Secret Video - Google Chrome", "video", now)
    return task


def make_rescue(tmp_path, *, shadow: bool, sensitivity: str = "strict") -> tuple[RescueService, TaskSet]:
    conn = store.connect(tmp_path / "focus.sqlite")
    settings = Settings(conn)
    settings.update({"shadow_mode": shadow, "sensitivity": sensitivity})
    task = browser_task()
    rescue = RescueService(task, settings)
    rescue.start_session(0.0)
    return rescue, task


def test_initial_quiet_uses_sensitivity_cooldown(tmp_path) -> None:
    rescue, _ = make_rescue(tmp_path, shadow=False)
    assert rescue.state == WATCHING
    assert rescue.consider(299.0, True) is None
    offer = rescue.consider(300.0, True)
    assert offer is not None and offer.shadow is False and offer.label == "youtube.com"
    assert rescue.state == OFFERED


def test_shadow_default_logs_at_most_two_would_be_offers(tmp_path) -> None:
    conn = store.connect(tmp_path / "focus.sqlite")
    settings = Settings(conn)
    task = browser_task()
    rescue = RescueService(task, settings)
    rescue.start_session(0.0)
    assert settings.all()["shadow_mode"] is True
    assert rescue.consider(599.0, True) is None
    assert rescue.consider(600.0, True).shadow is True
    assert rescue.consider(601.0, True) is None
    assert rescue.consider(605.0, True) is None
    assert rescue.consider(1199.0, True) is None
    assert rescue.consider(1200.0, True).shadow is True
    assert rescue.consider(1201.0, True) is None
    assert rescue.consider(100000.0, True) is None
    assert rescue.state == WATCHING


def test_im_fine_doubles_quiet_time_and_two_dismissals_silence_session(tmp_path) -> None:
    rescue, _ = make_rescue(tmp_path, shadow=False)
    assert rescue.consider(300.0, True) is not None
    outcome = rescue.respond(300.0, "I'm fine")
    assert outcome.event == DISMISSED and rescue.state == DISMISSED
    assert rescue.quiet_seconds == 600 and not rescue.is_silent
    assert rescue.consider(899.0, True) is None
    assert rescue.consider(900.0, True) is not None
    outcome = rescue.respond(900.0, "I'm fine")
    assert outcome.event == DISMISSED and rescue.is_silent
    assert rescue.consider(100000.0, True) is None


def test_take_back_sets_accepted_and_clears_pending(tmp_path) -> None:
    rescue, _ = make_rescue(tmp_path, shadow=False)
    rescue.consider(300.0, True)
    outcome = rescue.respond(301.0, "Take me back")
    assert outcome.event == ACCEPTED and rescue.state == ACCEPTED
    with pytest.raises(ValueError):
        rescue.respond(302.0, "I'm fine")


def test_allow_this_applies_offered_snapshot_without_site_name_match(tmp_path) -> None:
    rescue, task = make_rescue(tmp_path, shadow=False)
    rescue.consider(300.0, True)
    task.observe("Code", None, None, "work", 301.0)  # window changes before click
    outcome = rescue.respond(301.0, "Allow this")
    assert outcome.event == FALSE_POSITIVE and rescue.state == FALSE_POSITIVE
    assert outcome.snapshot is not None
    assert task.allow_signature(outcome.snapshot)
    assert not task.matches("Safari", "youtube.com", None)  # not the whole site
    assert task.matches("Safari", "youtube.com", "Secret Video - Google Chrome")
    assert not task.matches("Code", None, None)


def test_safe_label_is_host_or_app_never_title(tmp_path) -> None:
    conn = store.connect(tmp_path / "focus.sqlite")
    settings = Settings(conn)
    settings.update({"shadow_mode": False, "sensitivity": "strict"})
    firefox = TaskSet()
    firefox.start_session(0.0)
    firefox.observe("Firefox", None, "Secret Notes - Mozilla Firefox", "video", 1.0)
    rescue = RescueService(firefox, settings)
    rescue.start_session(0.0)
    offer = rescue.consider(300.0, True)
    assert offer is not None and offer.label == "Firefox" and "Secret" not in offer.label

    code = TaskSet()
    code.start_session(0.0)
    code.observe("Code", None, "Secret Project - Code", "video", 1.0)
    rescue2 = RescueService(code, settings)
    rescue2.start_session(0.0)
    offer2 = rescue2.consider(300.0, True)
    assert offer2 is not None and offer2.label == "Code" and "Secret" not in offer2.label


class ContextSampler:
    def __init__(self, clock: FakeClock, task_set: TaskSet, site: str) -> None:
        self.clock = clock
        self.task_set = task_set
        self.site = site

    def poll_app(self) -> None:
        pass

    def tick(self) -> WindowSummary:
        now = self.clock()
        self.task_set.observe("Safari", "youtube.com", "Secret Video - Google Chrome", self.site, now)
        return WindowSummary(
            start=now - 5.0, end=now, app="Safari", app_switches=0,
            key_presses=0, key_interval_mean=None, key_interval_std=None,
            mouse_events=0, idle_seconds=5.0, scroll_events=0,
            app_category="web", site_category=self.site,
        )


def test_engine_shadow_mode_logs_events_without_a_rescue_card(tmp_path) -> None:
    conn = store.connect(tmp_path / "focus.sqlite")
    Settings(conn).update({"sensitivity": "strict"})
    clock = FakeClock(1000.0)
    task_set = TaskSet()
    engine = Engine(conn, ContextSampler(clock, task_set, "video"), clock, task_set=task_set)
    engine.start_session()
    events = []
    for _ in range(123):
        clock.now += 5.0
        events += engine.tick()
    assert [e for e in events if e["type"] == "rescue"] == []
    rows = conn.execute("SELECT event FROM rescue_events ORDER BY id").fetchall()
    assert rows == [("would_offer",), ("would_offer",)]
    times = [row[0] for row in conn.execute("SELECT ts FROM rescue_events ORDER BY id").fetchall()]
    assert times[1] - times[0] == 300.0
    assert conn.execute("SELECT COUNT(*) FROM windows WHERE off_task = 1").fetchone()[0] > 0
    conn.close()


def test_engine_card_bridge_validation_and_cleanup(tmp_path) -> None:
    conn = store.connect(tmp_path / "focus.sqlite")
    Settings(conn).update({"sensitivity": "strict", "shadow_mode": False})
    clock = FakeClock(1000.0)
    task_set = TaskSet()
    engine = Engine(conn, ContextSampler(clock, task_set, "video"), clock, task_set=task_set)
    bridge = Bridge(engine)
    engine.start_session()
    events = []
    for _ in range(61):
        clock.now += 5.0
        events += engine.tick()
    cards = [e for e in events if e["type"] == "rescue"]
    assert len(cards) == 1
    card = cards[0]
    assert card["window_label"] == "youtube.com"
    assert card["prompt"] == "Still on task?"
    assert card["actions"] == ["Take me back", "I'm fine", "Allow this"]
    assert "Secret Video" not in json.dumps(card)
    bad = bridge.handle({"cmd": "rescue_response", "response": "nonsense"})
    assert bad[0]["type"] == "error"
    assert bridge.handle({"cmd": "rescue_response", "response": 5})[0]["type"] == "error"
    result = bridge.handle({"cmd": "rescue_response", "response": "Take me back"})
    assert result[0]["type"] == "state" and result[0]["rescue"] == ACCEPTED
    rows = conn.execute("SELECT event FROM rescue_events ORDER BY id").fetchall()
    assert rows == [("offered",), ("accepted",)]
    assert "Secret Video" not in str(rows)
    engine.delete_recent(1)
    assert conn.execute("SELECT COUNT(*) FROM rescue_events").fetchone()[0] == 0
    store.log_rescue_event(conn, clock.now, "offered")
    engine.delete_all()
    assert conn.execute("SELECT COUNT(*) FROM rescue_events").fetchone()[0] == 0
    conn.close()
