from __future__ import annotations

import datetime

import pytest

from app.service import classifier as states
from app.service import demo, history
from app.service.bridge import Bridge
from app.service.engine import Engine
from app.service.settings import Settings
from focus import store
from focus.summary import WindowSummary

DAY = datetime.date(2026, 12, 14)  # a Monday
BASE = history.day_start(DAY)


class FakeClock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class ScriptedSampler:
    """tick() returns the next window of a look ("locked", "focused", "drift", "grumpy", "away")."""

    def __init__(self, clock: FakeClock, looks) -> None:
        self.clock = clock
        self.looks = list(looks)
        self.step = 0

    def poll_app(self) -> None:
        pass

    def tick(self) -> WindowSummary:
        look = self.looks[min(self.step, len(self.looks) - 1)]
        row = demo.window_for(look, self.clock.now - 5.0, self.step)
        self.step += 1
        return row


@pytest.fixture
def conn(tmp_path):
    connection = store.connect(tmp_path / "focus.sqlite")
    yield connection
    connection.close()


def windows(look: str, start: float, count: int) -> list[WindowSummary]:
    return [demo.window_for(look, start + 5.0 * i, i) for i in range(count)]


def make_engine(conn, looks, start=BASE + 9 * 3600):
    clock = FakeClock(start)
    engine = Engine(conn, ScriptedSampler(clock, looks), clock)
    return engine, clock


def run_windows(engine, clock, count):
    """Advance the clock one window at a time and collect every event."""
    events = []
    for _ in range(count):
        clock.now += engine.window_seconds
        events += engine.tick()
    return events


# ---- classifier --------------------------------------------------------------

def test_steady_typing_is_focused_and_long_quiet_work_is_locked_in():
    classify = states.RuleClassifier().classify
    short = windows("focused", 0.0, 36)  # 3 minutes
    assert classify(short, 180.0) == states.FOCUSED
    long_run = windows("locked", 0.0, 190)  # 15 minutes
    assert classify(long_run, 950.0) == states.LOCKED_IN


def test_no_input_for_five_minutes_is_away_and_a_short_pause_is_not():
    classify = states.RuleClassifier(away_after_seconds=300).classify
    quiet = windows("focused", 0.0, 12) + windows("away", 60.0, 70)  # 6 minutes with no input
    assert classify(quiet, 410.0) == states.AWAY
    brief = windows("focused", 0.0, 40) + windows("away", 200.0, 12)  # one minute
    assert classify(brief, 260.0) != states.AWAY
    assert classify([], 100.0) == states.AWAY


def test_video_or_social_for_a_few_minutes_is_drifting_and_a_warning_makes_it_grumpy():
    classify = states.RuleClassifier().classify
    scrolling = windows("focused", 0.0, 24) + windows("drift", 120.0, 40)
    assert classify(scrolling, 320.0) == states.DRIFTING
    assert classify(scrolling, 320.0, grumpy_until=400.0) == states.GRUMPY


def test_every_state_has_a_word_and_a_sprite():
    for state in states.STATES:
        assert states.WORDS[state] and states.SPRITES[state]


# ---- engine ------------------------------------------------------------------

def test_a_window_is_saved_and_a_state_event_comes_out(conn):
    engine, clock = make_engine(conn, ["focused"])
    events = run_windows(engine, clock, 1)
    assert conn.execute("SELECT COUNT(*) FROM windows").fetchone()[0] == 1
    state = [e for e in events if e["type"] == "state"][0]
    assert state["state"] in states.STATES and state["sprite"] in states.SPRITES.values()
    assert set(state["stats"]) == {"keys_per_min", "switches", "idle_percent"}


def test_nothing_is_saved_while_paused(conn):
    engine, clock = make_engine(conn, ["focused"])
    engine.pause(10)
    run_windows(engine, clock, 3)
    assert conn.execute("SELECT COUNT(*) FROM windows").fetchone()[0] == 0
    engine.resume()
    run_windows(engine, clock, 1)
    assert conn.execute("SELECT COUNT(*) FROM windows").fetchone()[0] == 1


def drift_script():
    return ["focused"] * 30 + ["grumpy"] * 200


def warnings_in(events):
    return [e for e in events if e["type"] == "nudge"]


def test_a_warning_needs_a_session_and_makes_the_flame_grumpy(conn):
    engine, clock = make_engine(conn, drift_script())
    assert warnings_in(run_windows(engine, clock, 230)) == []  # no session, no warning
    engine2, clock2 = make_engine(conn, drift_script(), start=BASE + 12 * 3600)
    engine2.start_session()
    found = []
    for _ in range(230):
        found = warnings_in(run_windows(engine2, clock2, 1))
        if found:
            break
    assert found and found[0]["kind"] in ("scrolling", "video", "texting", "hopping")
    assert engine2.state == states.GRUMPY
    assert conn.execute("SELECT COUNT(*) FROM nudges").fetchone()[0] >= 1


def test_warnings_stay_quiet_when_paused_in_a_meeting_or_switched_off(conn):
    engine, clock = make_engine(conn, drift_script())
    engine.start_session()
    engine.set_meeting(True)
    assert warnings_in(run_windows(engine, clock, 230)) == []
    engine.set_meeting(False)
    engine.update_settings({"warnings": False})
    assert warnings_in(run_windows(engine, clock, 60)) == []


def test_cooldown_follows_the_sensitivity_setting(conn):
    strict, clock = make_engine(conn, ["grumpy"] * 400)
    strict.start_session()
    strict.update_settings({"sensitivity": "strict"})
    strict_count = len(warnings_in(run_windows(strict, clock, 400)))
    conn.execute("DELETE FROM nudges")
    conn.commit()
    gentle, clock2 = make_engine(conn, ["grumpy"] * 400, start=BASE + 15 * 3600)
    gentle.start_session()
    gentle.update_settings({"sensitivity": "gentle"})
    gentle_count = len(warnings_in(run_windows(gentle, clock2, 400)))
    assert strict_count > gentle_count >= 1


def test_a_missing_permission_is_reported_once(conn):
    engine, clock = make_engine(conn, ["away"])
    blind = [e for e in run_windows(engine, clock, 12) if e["type"] == "blind"]
    assert len(blind) == 1


def test_export_leaves_app_names_blank_unless_asked(conn, tmp_path):
    engine, clock = make_engine(conn, ["focused"])
    run_windows(engine, clock, 3)
    out = tmp_path / "out.csv"
    assert engine.export_csv(str(out)) == 3
    lines = out.read_text().splitlines()
    assert lines[0].startswith("start,end,app,") and "Code" not in out.read_text()
    engine.export_csv(str(out), include_apps=True)
    assert "Code" in out.read_text()


def test_delete_recent_removes_only_the_last_minutes(conn):
    engine, clock = make_engine(conn, ["focused"])
    run_windows(engine, clock, 60)  # 5 minutes
    deleted = engine.delete_recent(2)
    assert 20 <= deleted <= 30
    assert conn.execute("SELECT COUNT(*) FROM windows").fetchone()[0] == 60 - deleted


# ---- history -----------------------------------------------------------------

def test_the_day_view_matches_the_plan(conn):
    end = demo.seed_day(conn, BASE)
    cells = history.day_cells(conn, states.RuleClassifier().classify, DAY, now=end + 60)
    assert len(cells) == 144
    names = [c["state"] for c in cells]
    assert names[:6] == [states.AWAY] * 6
    assert names[6:14] == [states.FOCUSED] * 8 or states.LOCKED_IN in names[6:14]
    assert states.GRUMPY in names and states.DRIFTING in names
    assert names[100:] == [None] * 44  # after the recorded part
    first_focus = cells[10]
    assert first_focus["app"] == "Code" and first_focus["keys_per_min"] > 0


def test_cells_without_data_have_no_state(conn):
    cells = history.day_cells(conn, states.RuleClassifier().classify, DAY, now=BASE + 20 * 3600)
    assert all(c["state"] is None for c in cells)


def test_the_week_has_seven_days_and_counts_focus_minutes(conn):
    demo.seed_day(conn, BASE)
    days = history.week_days(conn, states.RuleClassifier().classify, DAY, now=BASE + 7 * 86400)
    assert [d["date"] for d in days][0] == "2026-12-14" and len(days) == 7
    assert len(days[0]["cells"]) == 64
    assert days[0]["focus_minutes"] > 100 and days[3]["focus_minutes"] == 0
    assert history.monday_of(datetime.date(2026, 12, 20)) == DAY


# ---- settings and bridge ------------------------------------------------------

def test_settings_ignore_bad_values(conn):
    settings = Settings(conn)
    values = settings.update({"sensitivity": "wild", "away_after_minutes": 0, "warnings": "yes",
                              "device_brightness": 40, "nonsense": 1})
    assert values["sensitivity"] == "normal" and values["away_after_minutes"] == 5
    assert values["warnings"] is True and values["device_brightness"] == 40
    assert "nonsense" not in values
    assert Settings(conn).all()["device_brightness"] == 40


def test_rescue_and_shield_settings_defaults_and_types(conn):
    values = Settings(conn).all()
    assert values["shadow_mode"] is True and values["task_lock"] is True
    assert values["os_shield"] is False
    updated = Settings(conn).update({"shadow_mode": "no", "task_lock": 0, "os_shield": "yes"})
    assert updated["shadow_mode"] is True and updated["task_lock"] is True and updated["os_shield"] is False
    updated = Settings(conn).update({"shadow_mode": False, "task_lock": False, "os_shield": True})
    assert updated["shadow_mode"] is False and updated["task_lock"] is False and updated["os_shield"] is True


def test_bridge_commands(conn, tmp_path):
    end = demo.seed_day(conn, BASE)
    engine, clock = make_engine(conn, ["focused"], start=end + 60)
    bridge = Bridge(engine)
    assert bridge.handle({"cmd": "start_session"})[0]["session_start"] == clock.now
    assert bridge.handle({"cmd": "pause", "minutes": 5})[0]["paused_until"] == clock.now + 300
    assert bridge.handle({"cmd": "meeting", "on": True})[0]["meeting"] is True
    day = bridge.handle({"cmd": "get_day", "day": DAY.isoformat()})[0]
    assert day["type"] == "day" and len(day["cells"]) == 144
    week = bridge.handle({"cmd": "get_week", "day": "2026-12-16"})[0]
    assert week["monday"] == "2026-12-14"
    saved = bridge.handle({"cmd": "set_settings", "values": {"warnings": False}})[0]
    assert saved["values"]["warnings"] is False
    exported = bridge.handle({"cmd": "export", "path": str(tmp_path / "a.csv")})[0]
    assert exported["rows"] > 0
    assert bridge.handle({"cmd": "end_session"})[0]["session_start"] is None


def test_bridge_reports_bad_commands_instead_of_crashing(conn):
    engine, clock = make_engine(conn, ["focused"])
    bridge = Bridge(engine)
    assert bridge.handle({"cmd": "nope"})[0]["type"] == "error"
    assert bridge.handle({"cmd": "get_day", "day": "not a date"})[0]["type"] == "error"
    assert bridge.handle({"cmd": "nudge_feedback"})[0]["type"] == "error"


def test_week_counts_growls_and_delete_all_clears_everything(conn):
    end = demo.seed_day(conn, BASE)  # the demo day has 2 growls, both marked fair
    engine, clock = make_engine(conn, ["focused"], start=end + 60)
    bridge = Bridge(engine)
    week = bridge.handle({"cmd": "get_week", "day": DAY.isoformat()})[0]
    assert week["growls"] == 2 and week["fair"] == 2 and week["unfair"] == 0
    events = bridge.handle({"cmd": "delete_all"})
    assert events[0]["rows"] > 0 and events[1]["type"] == "state"
    assert conn.execute("SELECT COUNT(*) FROM windows").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM nudges").fetchone()[0] == 0


def test_a_block_still_in_progress_counts_only_the_time_that_has_passed(conn):
    end = demo.seed_day(conn, BASE)
    now = BASE + 8 * 3600 + 7 * 60  # 2 minutes into the second 5 minute block
    cells = history.day_cells(conn, states.RuleClassifier().classify, DAY, now)
    seen = [c for c in cells if c["state"] is not None]
    assert seen[-1]["minutes"] == 2
    assert all(c["minutes"] == 5 for c in seen[:-1])
    assert end > now


def test_bridge_survives_commands_that_are_not_objects(conn):
    engine, clock = make_engine(conn, ["focused"], start=BASE + 9 * 3600)
    bridge = Bridge(engine)
    for bad in ([], 5, "start_session", None):
        events = bridge.handle(bad)
        assert events[0]["type"] == "error"


def test_export_has_the_session_and_growl_columns_like_the_labeller(conn, tmp_path):
    import csv
    engine, clock = make_engine(conn, ["focused"])
    engine.start_session()
    run_windows(engine, clock, 3)
    conn.execute("INSERT INTO nudges (ts, kind, feedback) VALUES (?, 'drift', 0)", (clock() - 8,))
    conn.commit()
    out = tmp_path / "out.csv"
    engine.export_csv(str(out))
    rows = list(csv.DictReader(open(out)))
    assert list(rows[0])[-4:] == ["nudge_recent", "nudge_feedback", "session_start", "session_end"]
    assert rows[-1]["session_start"] != "" and rows[-1]["session_end"] == ""
    assert rows[-1]["nudge_recent"] == "1" and rows[-1]["nudge_feedback"] == "0"
    assert "label" not in rows[0] and "activity" not in rows[0]
