"""Tests for tools/labeller/Controller.py with a fake screen."""

from __future__ import annotations

import csv
import time

import pytest

from focus import categories, store

from tools.labeller import Labeling, Settings
from tools.labeller.Controller import Controller
from focus.summary import WindowSummary


class FakeUI:
    def __init__(self):
        self.checkins = []
        self.warnings = []
        self.alerts = []
        self.moods = []
        self.texts = None
        self.switches = None
        self.revealed = []
        self.agree = True
        self.alert_result = False
        self.typed = "Sam K"

    def show_checkin(self, span, done, minutes=15, activity=None):
        self.checkins.append((span, done))
        self.minutes = minutes
        self.default_activity = activity

    def show_warning(self, message, answer):
        self.warnings.append((message, answer))

    def set_mood(self, mood):
        self.moods.append(mood)

    def set_texts(self, status, session, week):
        self.texts = (status, session, week)

    def set_switches(self, warnings, meeting, paused, interval, session, autostart=False):
        self.switches = (warnings, meeting, paused, interval, session, autostart)

    def alert(self, title, message, ok, cancel):
        self.alerts.append((title, message, ok, cancel))
        if title.startswith("Welcome"):
            return self.agree
        return self.alert_result

    def ask_text(self, message, title, ok="OK"):
        return self.typed

    def reveal(self, path):
        self.revealed.append(path)

    def answer_checkin(self, choice):
        self.answered_with = choice


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(Settings, "desktop_folder", lambda home=None: tmp_path)

    def build(set_up=True, session=True, **extra):
        conn = store.connect(tmp_path / "c.sqlite")
        ui = FakeUI()
        ctl = Controller(conn, ui, **extra)
        if session:
            ctl.idle_end_seconds = 10 ** 9
        if set_up:
            ctl.settings.set_name("Sam K")
            ctl.settings.conn.execute("UPDATE meta SET value = 'Sam_K' WHERE key = 'participant'")
            ctl.settings.start_week(time.time())
            if session:
                ctl.settings.start_session((time.time() - 3 * 3600) // 21600 * 21600)
        return ctl, ui

    return build


def add_windows(ctl, start, count, app_cat="work", site_cat=None, keys=3):
    for i in range(count):
        s = start + i * 5.0
        store.insert(ctl.conn, WindowSummary(
            s, s + 5.0, "X", 0, keys, 0.4, None, 0, 0.0, 0, app_cat, site_cat))


def last_complete_slot(minutes=20):
    every = minutes * 60
    return (time.time() // every - 1) * every


def test_first_run_saves_name_and_starts_the_week(make) -> None:
    ctl, ui = make(set_up=False)
    assert ctl.first_run() is True
    name = ctl.settings.name()
    assert name.startswith("Sam_K-") and len(name) == 10 and ctl.settings.week_start() is not None


def test_first_run_no_thanks_quits(make) -> None:
    ctl, ui = make(set_up=False)
    ui.agree = False
    assert ctl.first_run() is False
    assert not ctl.settings.is_set_up()


def test_first_run_is_skipped_once_set_up(make) -> None:
    ctl, ui = make()
    assert ctl.first_run() is True and ui.alerts == []


def test_check_in_shows_and_saves(make) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    assert len(ui.checkins) == 1 and " to " in ui.checkins[0][0] and ctl.panel_open
    ui.checkins[0][1]("saved", 4, 1)
    assert set(ctl.conn.execute("SELECT label, phone FROM windows")) == {(4, 1)}
    assert ctl.conn.execute("SELECT COUNT(*) FROM prompts").fetchone()[0] == 1
    ctl.tick()
    assert len(ui.checkins) == 1


def test_timeout_keeps_it_waiting_and_menu_brings_it_back(make) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    ui.checkins[0][1]("timeout", None, None)
    assert {r[0] for r in ctl.conn.execute("SELECT label FROM windows")} == {None}
    ctl.tick()
    assert len(ui.checkins) == 1
    ctl.answer_missed()
    assert len(ui.checkins) == 2


def test_answer_missed_with_nothing_waiting(make) -> None:
    ctl, ui = make()
    ctl.answer_missed()
    assert "Nothing is waiting" in ui.alerts[-1][1]


def test_warning_logged_and_feedback_saved(make) -> None:
    ctl, ui = make()
    add_windows(ctl, time.time() - 250, 50, app_cat="chat", keys=2)
    ctl.tick()
    assert len(ui.warnings) == 1 and "texting" in ui.warnings[0][0].lower()
    assert ctl.grumpy_until > time.time()
    ui.warnings[0][1](False)
    assert ctl.conn.execute("SELECT feedback FROM nudges").fetchone() == (0,)
    assert ctl.grumpy_until == 0.0 and not ctl.panel_open


def test_warnings_off_means_no_warning(make) -> None:
    ctl, ui = make()
    add_windows(ctl, time.time() - 250, 50, app_cat="chat", keys=2)
    ctl.toggle_warnings()
    assert ui.switches[0] is False
    ctl.tick()
    assert ui.warnings == []


def test_windows_browser_title_scrolling_flow(make) -> None:
    """A chrome.exe window titled 'Instagram' counts as social, so scrolling warns."""
    ctl, ui = make()
    assert categories.app_category("chrome.exe") == "web"
    site = categories.category_from_title("Instagram - Google Chrome")
    for i in range(36):
        s = time.time() - 180 + i * 5.0
        store.insert(ctl.conn, WindowSummary(s, s + 5, "chrome.exe", 0, 0, None, None, 0, 0.0, 4, "web", site))
    ctl.tick()
    assert len(ui.warnings) == 1 and "scrolling" in ui.warnings[0][0].lower()


def test_meeting_switch_stops_popups_and_skips_meeting_slots(make) -> None:
    ctl, ui = make()
    start = last_complete_slot()
    add_windows(ctl, start, 240)
    add_windows(ctl, time.time() - 250, 50, app_cat="chat", keys=2)
    ctl.toggle_meeting()
    ctl.tick()
    assert ui.checkins == [] and ui.warnings == [] and ui.texts[0] == "Paused"
    ctl.toggle_meeting()
    assert ctl.conn.execute("SELECT COUNT(*) FROM label_log").fetchone()[0] == 0
    ctl.toggle_meeting()
    store.set_meta(ctl.conn, "meeting_since", str(start + 100))
    ctl.toggle_meeting()
    assert ctl.conn.execute("SELECT COUNT(*) FROM label_log WHERE score IS NULL").fetchone()[0] == 1


def test_pause_stops_popups_and_resumes(make) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    ctl.toggle_pause()
    assert ui.switches[2] is True
    ctl.tick()
    assert ui.checkins == []
    ctl.toggle_pause()
    assert ui.switches[2] is False


def test_call_program_in_front_stops_popups(make) -> None:
    ctl, ui = make()
    add_windows(ctl, time.time() - 600, 120, app_cat=categories.app_category("zoom.exe"))
    ctl.tick()
    assert ui.checkins == [] and ui.warnings == []


def test_week_end_saves_file_once_and_stops(make, tmp_path) -> None:
    ctl, ui = make()
    start = last_complete_slot()
    add_windows(ctl, start, 240)
    Labeling.apply_label(ctl.conn, Labeling.Slot(start, start + 1200), 3, time.time(), phone=0)
    ctl.settings.start_week(time.time() - 8 * 86400)
    ui.alert_result = True
    ctl.tick()
    path = tmp_path / "FlamE-Sam_K-week.csv"
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 240 and {r["app"] for r in rows} == {""}
    assert "week is done" in ui.alerts[-1][1] and ui.revealed == [path]
    n = len(ui.alerts)
    ctl.tick()
    assert len(ui.alerts) == n and ui.checkins == []


def test_save_now_and_what_is_recorded(make, tmp_path) -> None:
    ctl, ui = make()
    ctl.save_now()
    assert (tmp_path / "FlamE-Sam_K-week.csv").exists()
    ctl.show_recorded()
    assert "Never saved" in ui.alerts[-1][1] and "thrown away" in ui.alerts[-1][1]


def test_interval_and_texts(make) -> None:
    ctl, ui = make()
    ctl.pick_interval(17)
    assert ui.switches[3] == 17
    ctl.tick()
    assert ui.texts[2].startswith("Day 1 of 7")


class FakeLogger:
    def __init__(self, error=None, alive=False):
        self.error, self.alive, self.stopped = error, alive, False

    def is_alive(self):
        return self.alive

    def stop(self):
        self.stopped = True


def test_no_popups_without_a_session(make) -> None:
    ctl, ui = make(session=False)
    add_windows(ctl, last_complete_slot() - 1200, 240)
    add_windows(ctl, time.time() - 250, 50, app_cat="chat", keys=2)
    ctl.tick()
    assert ui.checkins == [] and ui.warnings == [] and ui.texts[0] == "On a break"
    ctl.start_session()
    assert ui.switches[4] is True
    ctl.tick()
    assert len(ui.warnings) == 1


def test_break_time_is_not_asked_about(make) -> None:
    ctl, ui = make(session=False)
    start = last_complete_slot()
    add_windows(ctl, start, 240)
    ctl.settings.start_session(time.time() - 100)
    ctl.tick()
    assert ui.checkins == []


def test_session_button_toggles_and_ends_when_idle(make) -> None:
    ctl, ui = make(session=False)
    ctl.toggle_session()
    assert ctl.settings.session_active() and ui.switches[4] is True
    ctl.toggle_session()
    assert not ctl.settings.session_active()
    ctl.settings.start_session(time.time() - 20 * 60)
    ctl.tick()
    assert not ctl.settings.session_active() and ui.switches[4] is False


def test_session_with_recent_typing_stays_open(make) -> None:
    ctl, ui = make(session=False)
    ctl.settings.start_session(time.time() - 3600)
    add_windows(ctl, time.time() - 120, 20)
    ctl.tick()
    assert ctl.settings.session_active() and ui.texts[1].startswith("This session: 60")


def test_popup_that_fails_to_show_does_not_block_later_ones(make) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)

    def broken(span, done):
        raise RuntimeError("window failed")

    ui.show_checkin = broken
    ctl.tick()
    assert ctl.panel_open is False


def test_failing_save_still_frees_the_popup(make, monkeypatch) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    monkeypatch.setattr(Labeling, "apply_label", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        ui.checkins[0][1]("saved", 3, 0)
    assert ctl.panel_open is False


def test_popup_that_never_answers_is_forgotten(make) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    assert ctl.panel_open
    ctl.panel_opened_at -= 1000
    ctl.tick()
    assert ctl.panel_open is False


def test_timed_out_check_in_keeps_the_data(make) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    ui.checkins[0][1]("timeout", None, None)
    assert ctl.conn.execute("SELECT COUNT(*) FROM prompts").fetchone()[0] == 0


def test_failed_week_end_save_is_retried(make, tmp_path, monkeypatch) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    Labeling.apply_label(ctl.conn, Labeling.Slot(last_complete_slot(), last_complete_slot() + 1200),
                         3, time.time())
    ctl.settings.start_week(time.time() - 8 * 86400)
    real = Settings.export_path
    monkeypatch.setattr(Settings, "export_path", lambda name, folder=None: tmp_path / "nope" / "x" / "\0")
    ctl.tick()
    assert store.get_meta(ctl.conn, "exported") != "1" and "could not be saved" in ui.alerts[-1][1]
    n = len(ui.alerts)
    ctl.tick()
    assert len(ui.alerts) == n
    monkeypatch.setattr(Settings, "export_path", real)
    ctl.export_retry_at = 0
    ctl.tick()
    assert store.get_meta(ctl.conn, "exported") == "1" and "week is done" in ui.alerts[-1][1]


def test_save_now_failure_is_reported(make, monkeypatch) -> None:
    ctl, ui = make()
    monkeypatch.setattr(ctl, "export_file", lambda: (_ for _ in ()).throw(OSError("disk full")))
    ctl.save_now()
    assert "disk full" in ui.alerts[-1][1]


def test_missing_meeting_since_does_not_crash(make) -> None:
    ctl, ui = make()
    ctl.settings.set_meeting(True)
    ctl.toggle_meeting()
    assert not ctl.settings.in_meeting()


def test_new_week_resets_the_export(make) -> None:
    ctl, ui = make()
    ctl.settings.start_week(time.time() - 8 * 86400)
    store.set_meta(ctl.conn, "exported", "1")
    ui.alert_result = True
    ctl.start_new_week()
    assert not ctl.settings.week_over(time.time()) and store.get_meta(ctl.conn, "exported") == "0"
    ui.alert_result = False
    old = ctl.settings.week_start()
    ctl.start_new_week()
    assert ctl.settings.week_start() == old


def test_dead_logger_is_reported_and_restarted(make) -> None:
    ctl, ui = make()
    made = []
    ctl.start_logger = lambda: made.append(FakeLogger(alive=True)) or made[-1]
    add_windows(ctl, time.time() - 120, 20)
    ctl.logger = FakeLogger(error="PermissionError('no access')")
    ctl.logger_restarted = time.time() - 120
    ctl.tick()
    assert "not recording" in ui.alerts[-1][0] and "no access" in ui.alerts[-1][1]
    assert len(made) == 1 and ctl.logger is made[0]
    n = len(ui.alerts)
    ctl.tick()
    assert len(ui.alerts) == n


def test_quit_stops_the_logger(make) -> None:
    ctl, ui = make()
    logger = FakeLogger(alive=True)
    ctl.logger = logger
    ctl.stop_logging()
    assert logger.stopped


def test_chat_app_with_no_typing_counts_as_a_call(make) -> None:
    from focus import nudges
    ctl, ui = make()
    now = time.time()
    for i in range(24):
        s = now - 120 + i * 5.0
        store.insert(ctl.conn, WindowSummary(s, s + 5, "Discord", 0, 0, None, None, 3, 0.0, 0, "chat", None))
    wins = store.recent_windows(ctl.conn, now - 300)
    assert nudges.in_call(wins, now) is True


class FakeAutostart:
    def __init__(self, available=True):
        self.on, self.ok = False, available

    def available(self):
        return self.ok

    def enabled(self):
        return self.on

    def set(self, on):
        self.on = on


def typing_windows(ctl, seconds=300):
    add_windows(ctl, time.time() - seconds, seconds // 5, keys=8)


def test_offers_a_session_when_you_are_clearly_working(make) -> None:
    ctl, ui = make(session=False)
    typing_windows(ctl)
    ui.alert_result = True
    ctl.tick()
    assert ui.alerts[-1][0] == "Start a focus session?" and ctl.settings.session_active()
    assert ui.switches[4] is True


def test_offer_not_now_waits_and_does_not_repeat(make) -> None:
    ctl, ui = make(session=False)
    typing_windows(ctl)
    ctl.tick()
    n = len(ui.alerts)
    assert not ctl.settings.session_active()
    ctl.tick()
    assert len(ui.alerts) == n


def test_no_offer_when_idle_or_just_after_ending_a_session(make) -> None:
    ctl, ui = make(session=False)
    ctl.tick()
    assert ui.alerts == []
    typing_windows(ctl)
    ctl.start_session()
    ctl.end_session()
    ctl.tick()
    assert [a for a in ui.alerts if a[0].startswith("Start a focus")] == []


def test_no_offer_in_a_meeting(make) -> None:
    ctl, ui = make(session=False)
    typing_windows(ctl)
    ctl.settings.set_meeting(True)
    ctl.tick()
    assert ui.alerts == []


def test_phone_question_uses_the_interval(make) -> None:
    ctl, ui = make()
    ctl.pick_interval(18)
    add_windows(ctl, last_complete_slot(18), 216)
    ctl.tick()
    assert ui.minutes == 18
    assert "18 minutes" in Labeling.phone_question(ui.minutes)


def test_check_in_count_is_for_this_week_only(make) -> None:
    ctl, ui = make()
    start = last_complete_slot()
    add_windows(ctl, start, 240)
    Labeling.apply_label(ctl.conn, Labeling.Slot(start, start + 1200), 4, time.time(), phone=0)
    ctl.tick()
    assert "1 check-ins answered" in ui.texts[2]
    ui.alert_result = True
    ctl.start_new_week()
    ctl.tick()
    assert "0 check-ins answered" in ui.texts[2]
    assert Labeling.status(ctl.conn, time.time(), since=ctl.settings.week_start())["slots_labeled"] == 0
    assert Labeling.status(ctl.conn, time.time())["slots_labeled"] == 1


def test_new_week_ends_the_open_session(make) -> None:
    ctl, ui = make()
    assert ctl.settings.session_active()
    ui.alert_result = True
    ctl.start_new_week()
    assert not ctl.settings.session_active() and ui.switches[4] is False


def test_failed_warning_popup_is_not_logged_and_retries_later(make) -> None:
    ctl, ui = make()
    add_windows(ctl, time.time() - 250, 50, app_cat="chat", keys=2)

    def broken(message, answer):
        raise RuntimeError("no window")

    ui.show_warning = broken
    ctl.tick()
    assert ctl.conn.execute("SELECT COUNT(*) FROM nudges").fetchone()[0] == 0
    assert ctl.grumpy_until == 0.0 and ctl.panel_open is False
    ctl.tick()
    assert ctl.conn.execute("SELECT COUNT(*) FROM nudges").fetchone()[0] == 0
    ui.show_warning = lambda message, answer: ui.warnings.append((message, answer))
    ctl.warn_retry_at = 0
    ctl.tick()
    assert len(ui.warnings) == 1 and ctl.conn.execute("SELECT COUNT(*) FROM nudges").fetchone()[0] == 1


def test_database_error_during_export_is_reported(make, monkeypatch) -> None:
    import sqlite3
    ctl, ui = make()
    monkeypatch.setattr(Labeling, "export_rows", lambda *a, **k: (_ for _ in ()).throw(sqlite3.OperationalError("locked")))
    ctl.save_now()
    assert "locked" in ui.alerts[-1][1]
    ctl.settings.start_week(time.time() - 8 * 86400)
    ctl.tick()
    assert store.get_meta(ctl.conn, "exported") != "1"


def test_open_at_login_is_offered_and_toggled(make) -> None:
    auto = FakeAutostart()
    ctl, ui = make(set_up=False, autostart=auto)
    ui.alert_result = True
    assert ctl.first_run() is True
    assert auto.on is True and ui.switches[5] is True
    ctl.toggle_autostart()
    assert auto.on is False and ui.switches[5] is False


def test_open_at_login_unavailable_from_source(make) -> None:
    ctl, ui = make(autostart=FakeAutostart(available=False))
    ctl.toggle_autostart()
    assert "packaged" in ui.alerts[-1][1]


def test_unique_ids_for_same_nickname(make, tmp_path) -> None:
    ctl, ui = make(set_up=False)
    ctl.settings.set_name("Sam")
    first = ctl.settings.name()
    ctl.settings.set_name("Sam")
    assert first != ctl.settings.name() and first.startswith("Sam-")


def quiet_windows(ctl, seconds):
    for i in range(seconds // 5):
        s = time.time() - seconds + i * 5.0
        store.insert(ctl.conn, WindowSummary(s, s + 5, "X", 0, 0, None, None, 0, 300.0, 0, "work", None))


def test_inactivity_is_not_reported_as_missing_permission(make) -> None:
    ctl, ui = make(session=False)
    now = time.time()
    ctl.clock = lambda: now
    ctl.settings.start_session(now - 3 * 60)
    quiet_windows(ctl, 3 * 60)
    ctl.tick()
    assert ctl.settings.session_active()
    assert not any("cannot see" in a[0] for a in ui.alerts)
    assert "see your keyboard" not in ui.texts[0]


def test_zero_input_still_gets_the_still_working_prompt(make) -> None:
    ctl, ui = make(session=False)
    now = time.time()
    ctl.clock = lambda: now
    ctl.settings.start_session(now - 20 * 60)
    quiet_windows(ctl, 20 * 60)
    ui.alert_result = True
    ctl.tick()
    assert len(asked_still_working(ui)) == 1
    assert ctl.settings.session_active()
    assert not any("cannot see" in a[0] for a in ui.alerts)


def idle_session(make, alert_result):
    """A session that began 40 minutes ago, with one minute of typing and then silence."""
    ctl, ui = make(session=False)
    now = time.time()
    clock = [now]
    ctl.clock = lambda: clock[0]
    ctl.settings.start_session(now - 40 * 60)
    add_windows(ctl, now - 40 * 60, 12)
    quiet_windows(ctl, 39 * 60)
    ui.alert_result = alert_result
    return ctl, ui, clock


def asked_still_working(ui):
    return [a for a in ui.alerts if a[0] == "Still working?"]


def test_long_silence_asks_and_ends_if_you_say_so(make) -> None:
    ctl, ui, clock = idle_session(make, alert_result=False)
    ctl.tick()
    assert len(asked_still_working(ui)) == 1 and "15" in ui.alerts[-1][1]
    assert not ctl.settings.session_active()


def test_reading_keeps_the_session_open_until_an_hour(make) -> None:
    ctl, ui, clock = idle_session(make, alert_result=True)
    ctl.tick()
    ctl.tick()
    assert len(asked_still_working(ui)) == 1 and ctl.settings.session_active()
    clock[0] += 10 * 60
    ctl.tick()
    assert len(asked_still_working(ui)) == 1 and ctl.settings.session_active()
    clock[0] += 25 * 60
    ctl.tick()
    assert not ctl.settings.session_active()
    assert ui.alerts[-1][0] == "Your session ended" and "hour" in ui.alerts[-1][1]


def test_typing_again_starts_a_new_quiet_stretch(make) -> None:
    ctl, ui, clock = idle_session(make, alert_result=True)
    ctl.tick()
    assert len(asked_still_working(ui)) == 1
    clock[0] += 5 * 60
    add_windows(ctl, clock[0] - 10, 2)
    clock[0] += 16 * 60
    ctl.tick()
    assert len(asked_still_working(ui)) == 2 and ctl.settings.session_active()


def test_silence_in_a_meeting_or_pause_is_not_idle(make) -> None:
    ctl, ui, clock = idle_session(make, alert_result=False)
    ctl.settings.set_meeting(True)
    ctl.tick()
    assert asked_still_working(ui) == [] and ctl.settings.session_active()
    ctl.settings.set_meeting(False)
    ctl.tick()
    assert asked_still_working(ui) == []
    clock[0] += 16 * 60
    ctl.tick()
    assert len(asked_still_working(ui)) == 1


def test_first_question_comes_one_interval_after_start(make) -> None:
    ctl, ui = make(session=False)
    now = time.time()
    ctl.settings.start_session(now - 21 * 60)
    add_windows(ctl, now - 21 * 60, 252)
    ctl.tick()
    assert len(ui.checkins) == 1
    ui.checkins[0][1]("saved", 4, 0)
    assert {r[0] for r in ctl.conn.execute("SELECT label FROM windows WHERE start < ?", (now - 60,))} == {4}


def test_not_asked_before_one_interval(make) -> None:
    ctl, ui = make(session=False)
    now = time.time()
    ctl.settings.start_session(now - 15 * 60)
    add_windows(ctl, now - 15 * 60, 180)
    ctl.tick()
    assert ui.checkins == []


def test_ending_a_short_session_asks_about_it(make) -> None:
    ctl, ui = make(session=False)
    now = time.time()
    ctl.settings.start_session(now - 14 * 60)
    add_windows(ctl, now - 14 * 60, 168)
    ctl.end_session()
    assert len(ui.checkins) == 1 and not ctl.settings.session_active()
    ui.checkins[0][1]("saved", 3, 1)
    assert ctl.conn.execute("SELECT COUNT(*) FROM label_log WHERE score = 3").fetchone()[0] == 1


def test_ending_right_after_starting_asks_nothing(make) -> None:
    ctl, ui = make(session=False)
    ctl.settings.start_session(time.time() - 60)
    add_windows(ctl, time.time() - 60, 12)
    ctl.end_session()
    assert ui.checkins == []


def test_custom_interval(make) -> None:
    ctl, ui = make()
    ui.typed = "35"
    ctl.custom_interval()
    assert ctl.settings.interval_minutes() == 35 and ui.switches[3] == 35
    for bad in ["abc", "3", "90", "1.5"]:
        ui.typed = bad
        ctl.custom_interval()
        assert ctl.settings.interval_minutes() == 35 and "whole number" in ui.alerts[-1][1]
    ui.typed = ""
    n = len(ui.alerts)
    ctl.custom_interval()
    assert len(ui.alerts) == n


class FakeKeys:
    def __init__(self):
        self.started = self.stopped = 0
        self.pressed = []

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def take(self):
        return self.pressed.pop(0) if self.pressed else None


def test_self_test_all_good(make) -> None:
    ctl, ui = make(set_up=True)
    ui.alert_result = True
    ctl.start_self_test()
    assert ctl.test_started is not None
    t0 = ctl.test_started
    for i in range(6):
        store.insert(ctl.conn, WindowSummary(t0 + i * 5, t0 + i * 5 + 5, "X", 0, 4, 0.2, None, 3, 0.0, 1, "web", "social"))
    ctl.check_self_test(t0 + 10)
    assert ui.alerts[-1][0] == "Check that it works" or ctl.test_started is not None
    ctl.check_self_test(t0 + 40)
    assert ui.alerts[-1][0] == "Check result" and "All good" in ui.alerts[-1][1] and ctl.test_started is None


def test_self_test_sees_nothing(make) -> None:
    ctl, ui = make()
    ui.alert_result = True
    ctl.start_self_test()
    t0 = ctl.test_started
    for i in range(6):
        store.insert(ctl.conn, WindowSummary(t0 + i * 5, t0 + i * 5 + 5, "X", 0, 0, None, None, 0, 90.0, 0, "work", None))
    ctl.check_self_test(t0 + 40)
    text = ui.alerts[-1][1]
    assert "X Typing: not seen" in text and "permission" in text.lower() or "Allow Flam-E" in text


def test_self_test_with_no_rows_says_not_recording(make) -> None:
    ctl, ui = make()
    ui.alert_result = True
    ctl.start_self_test()
    ctl.check_self_test(ctl.test_started + 40)
    assert "not recording at all" in ui.alerts[-1][1]


def test_self_test_can_be_cancelled(make) -> None:
    ctl, ui = make()
    ui.alert_result = False
    ctl.start_self_test()
    assert ctl.test_started is None


def test_first_run_offers_the_check(make) -> None:
    ctl, ui = make(set_up=False)
    ui.alert_result = True
    ctl.first_run()
    assert ctl.test_started is not None


def test_delete_last_30_minutes(make) -> None:
    ctl, ui = make()
    now = time.time()
    add_windows(ctl, now - 3600, 120)
    add_windows(ctl, now - 1500, 300)
    Labeling.apply_label(ctl.conn, Labeling.Slot(now - 3600, now - 2400), 4, now)
    Labeling.apply_label(ctl.conn, Labeling.Slot(now - 1500, now - 300), 2, now, phone=1)
    store.log_nudge(ctl.conn, now - 200, "scrolling")
    ui.alert_result = False
    ctl.delete_recent()
    assert ctl.conn.execute("SELECT COUNT(*) FROM windows").fetchone()[0] == 420
    ui.alert_result = True
    ctl.delete_recent()
    assert ctl.conn.execute("SELECT COUNT(*) FROM windows").fetchone()[0] == 120
    assert ctl.conn.execute("SELECT COUNT(*) FROM nudges").fetchone()[0] == 0
    assert ctl.conn.execute("SELECT score FROM label_log").fetchall() == [(4,)]
    assert "Deleted" in ui.alerts[-1][1] and "300" in ui.alerts[-1][1]


def test_delete_clears_an_answer_that_was_half_deleted(make) -> None:
    ctl, ui = make()
    now = time.time()
    add_windows(ctl, now - 2400, 480)
    Labeling.apply_label(ctl.conn, Labeling.Slot(now - 2400, now), 5, now)
    ui.alert_result = True
    ctl.delete_recent()
    left = ctl.conn.execute("SELECT COUNT(*), COUNT(label) FROM windows").fetchone()
    assert left[0] in (120, 121) and left[1] == 0
    assert ctl.conn.execute("SELECT COUNT(*) FROM label_log").fetchone()[0] == 0


def test_recap_once_a_day_after_three_check_ins(make) -> None:
    ctl, ui = make()
    now = time.time()
    for k in range(3):
        Labeling.apply_label(ctl.conn, Labeling.Slot(now - 5000 + k * 1000, now - 4000 + k * 1000), 4, now)
    ctl.end_session()
    assert ui.alerts[-1][0] == "Today with Flam-E" and "3 check-ins answered" in ui.alerts[-1][1]
    n = len(ui.alerts)
    ctl.start_session()
    ctl.end_session()
    assert len(ui.alerts) == n


def test_no_recap_with_few_check_ins(make) -> None:
    ctl, ui = make()
    ctl.end_session()
    assert not any(a[0] == "Today with Flam-E" for a in ui.alerts)


def test_week_text_shows_today(make) -> None:
    ctl, ui = make()
    now = time.time()
    Labeling.apply_label(ctl.conn, Labeling.Slot(now - 2000, now - 1000), 3, now)
    ctl.tick()
    assert "1 check-ins answered (1 today)" in ui.texts[2]


def test_keyboard_answer_reaches_the_card(make) -> None:
    keys = FakeKeys()
    ctl, ui = make(hotkeys=keys)
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    assert keys.started == 1 and ctl.checkin_open
    keys.pressed.append(4)
    ctl.poll_hotkeys()
    assert ui.answered_with == 4
    ui.checkins[0][1]("saved", 4, None)
    assert keys.stopped >= 1 and not ctl.checkin_open
    keys.pressed.append(2)
    ctl.poll_hotkeys()
    assert ui.answered_with == 4


def test_hotkey_failure_does_not_break_the_card(make) -> None:
    keys = FakeKeys()
    keys.start = lambda: (_ for _ in ()).throw(RuntimeError("no listener"))
    ctl, ui = make(hotkeys=keys)
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    assert len(ui.checkins) == 1


def test_activity_is_saved_with_the_answer_and_remembered(make) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    assert ui.default_activity is None
    ui.checkins[0][1]("saved", 4, 0, "reading")
    assert set(ctl.conn.execute("SELECT activity FROM windows WHERE label IS NOT NULL")) == {("reading",)}
    assert store.get_meta(ctl.conn, "last_activity") == "reading"
    rows = Labeling.export_rows(ctl.conn, "Sam_K", ctl.every_seconds())
    assert {r["activity"] for r in rows} == {"reading"} and "activity" in Labeling.COLUMNS


def test_next_card_preselects_the_last_activity(make) -> None:
    ctl, ui = make()
    store.set_meta(ctl.conn, "last_activity", "coding")
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    assert ui.default_activity == "coding"


def test_activity_is_optional_and_checked(make) -> None:
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    ui.checkins[0][1]("saved", 3, None)
    assert set(ctl.conn.execute("SELECT activity FROM windows WHERE label IS NOT NULL")) == {(None,)}
    with pytest.raises(ValueError):
        Labeling.apply_label(ctl.conn, Labeling.Slot(0, 1), 3, 0, activity="sleeping")


def test_skipping_does_not_change_the_remembered_activity(make) -> None:
    ctl, ui = make()
    store.set_meta(ctl.conn, "last_activity", "writing")
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    ui.checkins[0][1]("skipped", None, None, "coding")
    assert store.get_meta(ctl.conn, "last_activity") == "writing"


# leftover check-ins after a session ends

def ended_session(make, minutes, **extra):
    """A session of `minutes` that ends right now, typing the whole time."""
    ctl, ui = make(session=False, **extra)
    ctl.settings.set_interval_minutes(15)
    now = 1_800_000_000.0
    ctl.clock = lambda: now
    ctl.settings.start_week(now - 3600)
    ctl.settings.start_session(now - minutes * 60)
    add_windows(ctl, now - minutes * 60, int(minutes * 12))
    return ctl, ui, now


def test_ending_on_a_slot_boundary_keeps_the_last_full_slot(make) -> None:
    ctl, ui, now = ended_session(make, 30)
    ctl.end_session()
    assert len(ui.checkins) == 1
    assert len(ctl.pending(now)) == 2
    ui.checkins[0][1]("saved", 4, 0)
    left = ctl.pending(now)
    assert len(left) == 1 and left[0].end == now - 15 * 60
    ctl.answer_missed()
    assert len(ui.checkins) == 2
    ui.checkins[1][1]("skipped", None, 0)
    assert ctl.pending(now) == []


def test_a_timed_out_final_card_is_still_waiting(make) -> None:
    ctl, ui, now = ended_session(make, 20)
    ctl.end_session()
    ui.checkins[0][1]("timeout", None, 0)
    assert len(ctl.pending(now)) >= 1
    ctl.answer_missed()
    assert len(ui.checkins) == 2


def test_a_short_tail_is_dropped_and_a_long_one_asked(make) -> None:
    ctl, ui, now = ended_session(make, 15 + 4)
    ctl.end_session()
    assert [slot.end for slot in ctl.pending(now)] == [now - 4 * 60]
    ctl2, ui2, now2 = ended_session(make, 15 + 7)
    ctl2.end_session()
    assert [slot.end for slot in ctl2.pending(now2)][0] == now2


def test_leftover_survives_a_restart_and_expires_after_a_day(make) -> None:
    ctl, ui, now = ended_session(make, 20)
    ctl.end_session()
    again = Controller(ctl.conn, FakeUI(), lambda: now + 3600)
    assert len(again.pending(now + 3600)) == 2
    assert again.pending(now + 26 * 3600) == []


def test_a_failed_card_clears_the_recap_flag(make) -> None:
    ctl, ui, now = ended_session(make, 20)
    for k in range(3):
        Labeling.apply_label(ctl.conn, Labeling.Slot(now - 9000 + k * 1000, now - 8000 + k * 1000), 4, now)

    def broken(span, done, minutes=15, activity=None):
        raise RuntimeError("no window")

    ui.show_checkin = broken
    ctl.end_session()
    assert not ctl.recap_pending and not ctl.panel_open
    assert ui.alerts[-1][0] == "Today with Flam-E"
    assert len(ctl.pending(now)) == 2


def test_recap_comes_after_the_final_card_only(make) -> None:
    ctl, ui, now = ended_session(make, 30)
    for k in range(3):
        Labeling.apply_label(ctl.conn, Labeling.Slot(now - 9000 + k * 1000, now - 8000 + k * 1000), 4, now)
    ctl.end_session()
    assert not any(a[0] == "Today with Flam-E" for a in ui.alerts)
    ui.checkins[0][1]("saved", 3, 0)
    assert [a[0] for a in ui.alerts].count("Today with Flam-E") == 1
    ctl.answer_missed()
    ui.checkins[1][1]("saved", 3, 0)
    assert [a[0] for a in ui.alerts].count("Today with Flam-E") == 1


def test_idle_end_leaves_the_last_slots_to_answer_later(make) -> None:
    ctl, ui = make(session=False)
    ctl.settings.set_interval_minutes(15)
    now = time.time()
    ctl.clock = lambda: now
    ctl.settings.start_session(now - 60 * 60)
    add_windows(ctl, now - 60 * 60, 12 * 20)
    quiet_windows(ctl, 40 * 60)
    ctl.tick()
    assert not ctl.settings.session_active() and ui.checkins == []
    assert len(ctl.pending(now)) >= 1


def answered_once(make, score=2, phone=1, activity="coding"):
    ctl, ui = make()
    add_windows(ctl, last_complete_slot(), 240)
    ctl.tick()
    ui.checkins[0][1]("saved", score, phone, activity)
    return ctl, ui


def test_change_my_last_answer_replaces_the_mis_click(make) -> None:
    ctl, ui = answered_once(make)
    ctl.fix_last_answer()
    assert len(ui.checkins) == 2 and ctl.panel_open
    assert ui.default_activity == "coding"  # the old tag is pre-selected
    ui.checkins[1][1]("saved", 5, 0, "afk")
    assert set(ctl.conn.execute("SELECT label, phone, activity FROM windows")) == {(5, 0, "afk")}
    assert ctl.conn.execute("SELECT COUNT(*) FROM label_log").fetchone()[0] == 1


def test_closing_the_changed_card_keeps_the_old_answer(make) -> None:
    ctl, ui = answered_once(make)
    ctl.fix_last_answer()
    ui.checkins[1][1]("timeout", None, None)
    assert set(ctl.conn.execute("SELECT label, phone, activity FROM windows")) == {(2, 1, "coding")}
    assert ctl.conn.execute("SELECT COUNT(*) FROM label_log").fetchone()[0] == 1


def test_change_my_last_answer_can_turn_an_answer_into_a_skip_and_back(make) -> None:
    ctl, ui = answered_once(make)
    ctl.fix_last_answer()
    ui.checkins[1][1]("skipped", None, None)
    assert {r[0] for r in ctl.conn.execute("SELECT label FROM windows")} == {None}
    assert ctl.conn.execute("SELECT score FROM label_log").fetchone()[0] is None


def test_change_my_last_answer_with_nothing_answered(make) -> None:
    ctl, ui = make()
    ctl.fix_last_answer()
    assert "no answer to change" in ui.alerts[-1][1] and not ctl.panel_open
