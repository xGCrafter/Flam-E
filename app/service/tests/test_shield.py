"""Tests for the locked-in flow shield and opt-in OS quiet."""

from __future__ import annotations

import datetime

from app.service import classifier as states
from app.service import demo, history
from app.service.bridge import Bridge
from app.service.engine import Engine
from app.service.os_quiet import SystemQuiet
from app.service.settings import Settings
from app.service.shield import CAP_SECONDS, GRACE_SECONDS, LOCKED_SECONDS, OS_ACTIVE_KEY, FlowShield
from focus import store
from focus.summary import WindowSummary


class FakeClock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class ScriptedSampler:
    def __init__(self, clock: FakeClock, look: str = "locked") -> None:
        self.clock = clock
        self.look = look
        self.step = 0

    def poll_app(self) -> None:
        pass

    def tick(self) -> WindowSummary:
        row = demo.window_for(self.look, self.clock.now - 5.0, self.step)
        self.step += 1
        return row


class FakeQuiet:
    def __init__(self, *, fail_enable: bool = False, fail_restore: bool = False) -> None:
        self.fail_enable = fail_enable
        self.fail_restore = fail_restore
        self.enable_calls = 0
        self.restore_calls = 0

    def enable(self) -> None:
        self.enable_calls += 1
        if self.fail_enable:
            raise RuntimeError("platform said no")

    def restore(self) -> None:
        self.restore_calls += 1
        if self.fail_restore:
            raise RuntimeError("restore said no")


def make_shield(tmp_path, quiet=None, **settings):
    conn = store.connect(tmp_path / "focus.sqlite")
    config = Settings(conn)
    if settings:
        config.update(settings)
    return conn, config, FlowShield(conn, config, quiet)


def lock_for(shield: FlowShield, start: float, seconds: float) -> None:
    shield.observe(start, states.LOCKED_IN)
    shield.observe(start + seconds, states.LOCKED_IN)


def test_shield_turns_on_after_ten_locked_minutes_and_has_one_minute_grace(tmp_path) -> None:
    conn, _, shield = make_shield(tmp_path)
    assert not shield.active and not shield.quiet
    lock_for(shield, 0.0, LOCKED_SECONDS - 1)
    assert not shield.active
    shield.observe(LOCKED_SECONDS, states.LOCKED_IN)
    assert shield.active and shield.quiet
    shield.observe(LOCKED_SECONDS + 1, states.FOCUSED)
    shield.observe(LOCKED_SECONDS + 1 + GRACE_SECONDS, states.FOCUSED)
    assert shield.active
    shield.observe(LOCKED_SECONDS + 2 + GRACE_SECONDS, states.FOCUSED)
    assert not shield.active and not shield.quiet
    conn.close()


def test_two_hour_cap_and_manual_off_need_leaving_locked_in_to_rearm(tmp_path) -> None:
    conn, _, shield = make_shield(tmp_path)
    lock_for(shield, 0.0, LOCKED_SECONDS)
    assert shield.active
    shield.observe(LOCKED_SECONDS + CAP_SECONDS - 1, states.LOCKED_IN)
    assert shield.active
    shield.observe(LOCKED_SECONDS + CAP_SECONDS, states.LOCKED_IN)
    assert not shield.active
    shield.observe(LOCKED_SECONDS + CAP_SECONDS + 1000, states.LOCKED_IN)
    assert not shield.active
    shield.observe(LOCKED_SECONDS + CAP_SECONDS + 1001, states.FOCUSED)
    shield.observe(LOCKED_SECONDS + CAP_SECONDS + 1002, states.LOCKED_IN)
    shield.observe(LOCKED_SECONDS + CAP_SECONDS + 1002 + LOCKED_SECONDS - 1, states.LOCKED_IN)
    assert not shield.active
    shield.observe(LOCKED_SECONDS + CAP_SECONDS + 1002 + LOCKED_SECONDS, states.LOCKED_IN)
    assert shield.active

    conn2, _, manual = make_shield(tmp_path, os_shield=False)
    lock_for(manual, 0.0, LOCKED_SECONDS)
    assert manual.active
    manual.manual_off(LOCKED_SECONDS)
    assert not manual.active
    manual.observe(LOCKED_SECONDS + 1, states.LOCKED_IN)
    assert not manual.active
    manual.observe(LOCKED_SECONDS + 2, states.FOCUSED)
    manual.observe(LOCKED_SECONDS + 3, states.LOCKED_IN)
    manual.observe(LOCKED_SECONDS + 3 + LOCKED_SECONDS - 1, states.LOCKED_IN)
    assert not manual.active
    manual.observe(LOCKED_SECONDS + 3 + LOCKED_SECONDS, states.LOCKED_IN)
    assert manual.active
    conn2.close()
    conn.close()


def test_pause_session_end_and_task_lock_disable_and_restore_immediately(tmp_path) -> None:
    quiet = FakeQuiet()
    conn, _, shield = make_shield(tmp_path, quiet, os_shield=True)
    lock_for(shield, 0.0, LOCKED_SECONDS)
    assert shield.active and shield.os_active and quiet.enable_calls == 1
    assert store.get_meta(conn, OS_ACTIVE_KEY) == "1"
    shield.pause(LOCKED_SECONDS + 1)
    assert not shield.active and not shield.os_active and quiet.restore_calls == 1
    assert store.get_meta(conn, OS_ACTIVE_KEY) == "0"

    lock_for(shield, LOCKED_SECONDS + 2, LOCKED_SECONDS)
    assert shield.active and shield.os_active
    shield.end_session(LOCKED_SECONDS + 2 + LOCKED_SECONDS)
    assert not shield.active and not shield.os_active and quiet.restore_calls == 2
    conn.close()


def test_task_lock_setting_prevents_shield_and_turns_it_off(tmp_path) -> None:
    quiet = FakeQuiet()
    conn, config, shield = make_shield(tmp_path, quiet, os_shield=True)
    lock_for(shield, 0.0, LOCKED_SECONDS)
    assert shield.active
    config.update({"task_lock": False})
    shield.settings_changed(LOCKED_SECONDS + 1)
    assert not shield.active and quiet.restore_calls == 1
    lock_for(shield, LOCKED_SECONDS + 2, LOCKED_SECONDS * 2)
    assert not shield.active
    conn.close()


def test_os_quiet_can_be_toggled_mid_shield_without_losing_in_app_quiet(tmp_path) -> None:
    quiet = FakeQuiet()
    conn, config, shield = make_shield(tmp_path, quiet, os_shield=False)
    lock_for(shield, 0.0, LOCKED_SECONDS)
    assert shield.active and shield.quiet and not shield.os_active
    assert quiet.enable_calls == 0
    config.update({"os_shield": True})
    shield.settings_changed(LOCKED_SECONDS + 1)
    assert shield.active and shield.quiet and shield.os_active and quiet.enable_calls == 1
    config.update({"os_shield": False})
    shield.settings_changed(LOCKED_SECONDS + 2)
    assert shield.active and shield.quiet and not shield.os_active and quiet.restore_calls == 1
    conn.close()


def test_system_quiet_reports_missing_shortcut_and_success() -> None:
    class Result:
        def __init__(self, code: int, stderr: str = "") -> None:
            self.returncode = code
            self.stderr = stderr
            self.stdout = ""

    calls = []

    def failing(argv, **kwargs):
        calls.append(argv)
        return Result(1, "shortcut not found")

    quiet = SystemQuiet(platform="darwin", run=failing)
    try:
        quiet.enable()
    except RuntimeError as error:
        assert "Flam-E Shield On" in str(error) and "shortcut not found" in str(error)
    else:
        raise AssertionError("expected failure")
    assert calls[0][:2] == ["shortcuts", "run"]

    healthy = SystemQuiet(platform="darwin", run=lambda argv, **kwargs: Result(0))
    healthy.enable()
    healthy.restore()
    unsupported = SystemQuiet(platform="linux", run=lambda argv, **kwargs: Result(0))
    try:
        unsupported.enable()
    except RuntimeError as error:
        assert "only available on macOS and Windows" in str(error)
    else:
        raise AssertionError("expected unsupported platform failure")


def test_os_quiet_is_opt_in_and_failure_reports_but_keeps_in_app_quiet(tmp_path) -> None:
    quiet = FakeQuiet(fail_enable=True)
    conn, _, shield = make_shield(tmp_path, quiet, os_shield=True)
    lock_for(shield, 0.0, LOCKED_SECONDS)
    assert shield.active and shield.quiet and not shield.os_active
    assert quiet.enable_calls == 1
    errors = shield.drain_events()
    assert errors and errors[0]["type"] == "error"
    assert "still keeping its own cards and growls quiet" in errors[0]["message"]
    assert store.get_meta(conn, OS_ACTIVE_KEY) is None
    conn.close()


def test_restore_failure_stays_persisted_and_next_launch_recovers(tmp_path) -> None:
    quiet = FakeQuiet(fail_restore=True)
    conn, config, shield = make_shield(tmp_path, quiet, os_shield=True)
    lock_for(shield, 0.0, LOCKED_SECONDS)
    shield.manual_off(LOCKED_SECONDS + 1)
    assert not shield.active and shield.os_active
    assert store.get_meta(conn, OS_ACTIVE_KEY) == "1"
    event = shield.drain_events()
    assert event and event[0]["type"] == "error" and "could not be restored" in event[0]["message"]

    healthy = FakeQuiet()
    recovered = FlowShield(conn, config, healthy)
    assert healthy.restore_calls == 1 and not recovered.os_active
    assert store.get_meta(conn, OS_ACTIVE_KEY) == "0"
    conn.close()


def test_shutdown_restores_os_quiet(tmp_path) -> None:
    quiet = FakeQuiet()
    conn, _, shield = make_shield(tmp_path, quiet, os_shield=True)
    lock_for(shield, 0.0, LOCKED_SECONDS)
    assert shield.active and quiet.enable_calls == 1
    shield.shutdown(LOCKED_SECONDS + 1)
    assert not shield.active and quiet.restore_calls == 1
    assert store.get_meta(conn, OS_ACTIVE_KEY) == "0"
    conn.close()


def test_engine_activates_shield_suppresses_nudges_and_bridge_can_turn_it_off(tmp_path) -> None:
    history_start = history.day_start(datetime.date(2026, 12, 14)) + 9 * 3600
    conn = store.connect(tmp_path / "focus.sqlite")
    quiet = FakeQuiet()
    clock = FakeClock(history_start)
    engine = Engine(conn, ScriptedSampler(clock, "locked"), clock, os_quiet=quiet)
    bridge = Bridge(engine)
    engine.start_session()
    events = []
    for _ in range(300):
        clock.now += engine.window_seconds
        events += engine.tick()
    state_events = [e for e in events if e["type"] == "state"]
    assert state_events[0]["shield"] is False and state_events[0]["quiet"] is False
    assert state_events[-1]["shield"] is True and state_events[-1]["quiet"] is True
    assert state_events[-1]["state"] == states.LOCKED_IN
    assert [e for e in events if e["type"] == "nudge"] == []
    assert quiet.enable_calls == 0  # OS quiet is opt-in

    result = bridge.handle({"cmd": "shield_off"})
    assert result[-1]["type"] == "state" and result[-1]["shield"] is False
    assert engine.shield.drain_events() == []
    bridge.handle({"cmd": "shutdown"})
    conn.close()


def test_demo_scripted_sequence_drift_shadow_card_im_fine_quiet_then_shield(tmp_path) -> None:
    conn = store.connect(tmp_path / "focus.sqlite")
    result = demo.run_scripted_sequence(conn)
    assert result["shadow_logged"] is True
    assert result["card"]["window_label"] == "youtube.com"
    assert result["response"] == "I'm fine"
    assert result["quiet_seconds"] == 600
    assert result["cards_while_quiet"] == 0
    assert result["shield_on"] is True
    rows = [row[0] for row in conn.execute("SELECT event FROM rescue_events ORDER BY id").fetchall()]
    assert rows == ["would_offer", "offered", "dismissed"]
    conn.close()


def test_engine_shield_uses_os_quiet_when_opted_in_and_shutdown_restores(tmp_path) -> None:
    history_start = history.day_start(datetime.date(2026, 12, 14)) + 9 * 3600
    conn = store.connect(tmp_path / "focus.sqlite")
    Settings(conn).update({"os_shield": True})
    quiet = FakeQuiet()
    clock = FakeClock(history_start)
    engine = Engine(conn, ScriptedSampler(clock, "locked"), clock, os_quiet=quiet)
    engine.start_session()
    for _ in range(300):
        clock.now += engine.window_seconds
        engine.tick()
    assert engine.shield.active and engine.shield.os_active and quiet.enable_calls == 1
    engine.shutdown()
    assert quiet.restore_calls == 1
    assert store.get_meta(conn, OS_ACTIVE_KEY) == "0"
    conn.close()
