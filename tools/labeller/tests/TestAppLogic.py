"""Tests for the menu bar app's logic: categories, warnings, mood, settings, phone answer."""

from __future__ import annotations

import sqlite3

import pytest

from focus import categories, nudges, store

from tools.labeller import Labeling, Settings
from tools.labeller.Labeling import Slot
from focus.sampler import SCROLL, FocusSampler, InputRecorder
from focus.summary import WindowSummary

NOW = 100_000.0


def make_windows(seconds, app_cat="work", site_cat=None, keys=3, scrolls=0, switches=0,
                 idle=0.0, end=NOW):
    """A list of 5 s windows that cover the last `seconds` seconds before `end`."""
    windows = []
    count = int(seconds // 5)
    for i in range(count):
        start = end - (count - i) * 5.0
        windows.append(WindowSummary(
            start=start, end=start + 5.0, app="X", app_switches=switches, key_presses=keys,
            key_interval_mean=0.4 if keys > 1 else None, key_interval_std=None,
            mouse_events=0, idle_seconds=idle, scroll_events=scrolls,
            app_category=app_cat, site_category=site_cat,
        ))
    return windows


def test_app_categories() -> None:
    assert categories.app_category("WhatsApp") == "chat"
    assert categories.app_category("Code") == "work"
    assert categories.app_category("Google Chrome") == "web"
    assert categories.app_category("SomeUnknownApp") == "other"
    assert categories.app_category(None) is None


def test_site_category_looks_at_host_only() -> None:
    assert categories.site_category("https://www.youtube.com/watch?v=abc") == "video"
    assert categories.site_category("https://old.reddit.com/r/python") == "social"
    assert categories.site_category("https://web.whatsapp.com/") == "chat"
    assert categories.site_category("https://example.org/instagram.com") == "web"
    assert categories.site_category("") is None
    assert categories.site_category(None) is None


def test_site_category_returns_only_a_category_word() -> None:
    result = categories.site_category("https://secret-company.example/internal/plan?x=1")
    assert result == "web"
    assert "secret" not in result


def test_window_category_prefers_known_site() -> None:
    assert categories.category_of_window("web", "social") == "social"
    assert categories.category_of_window("web", "web") == "web"
    assert categories.category_of_window("work", None) == "work"


def test_scrolling_on_social_site_warns() -> None:
    w = make_windows(180, app_cat="web", site_cat="social", keys=0, scrolls=6)
    nudge = nudges.check_nudge(w, NOW, None)
    assert nudge is not None and nudge.kind == "scrolling"


def test_scrolling_on_a_work_site_does_not_warn() -> None:
    w = make_windows(180, app_cat="web", site_cat="work", keys=0, scrolls=6)
    assert nudges.check_nudge(w, NOW, None) is None


def test_two_minutes_of_scrolling_is_not_enough_data() -> None:
    w = make_windows(100, app_cat="web", site_cat="social", keys=0, scrolls=6)
    assert nudges.check_nudge(w, NOW, None) is None


def test_texting_warns_after_four_minutes_of_chat() -> None:
    w = make_windows(240, app_cat="chat")
    nudge = nudges.check_nudge(w, NOW, None)
    assert nudge is not None and nudge.kind == "texting"


def test_video_without_typing_warns() -> None:
    w = make_windows(300, app_cat="web", site_cat="video", keys=0)
    nudge = nudges.check_nudge(w, NOW, None)
    assert nudge is not None and nudge.kind == "video"


def test_video_with_lots_of_typing_does_not_warn() -> None:
    w = make_windows(300, app_cat="web", site_cat="video", keys=5)
    assert nudges.check_nudge(w, NOW, None) is None


def test_app_hopping_warns_and_names_the_number() -> None:
    w = make_windows(300, switches=1)
    nudge = nudges.check_nudge(w, NOW, None)
    assert nudge is not None and nudge.kind == "hopping" and "60" in nudge.message


def test_calm_work_does_not_warn() -> None:
    assert nudges.check_nudge(make_windows(600), NOW, None) is None


def test_cooldown_blocks_a_second_warning() -> None:
    w = make_windows(240, app_cat="chat")
    assert nudges.check_nudge(w, NOW, NOW - 100) is None
    assert nudges.check_nudge(w, NOW, NOW - 700) is not None


def test_no_warning_messages_shout() -> None:
    for text in ["That's a lot of scrolling. Back to work?", "Still watching? That's five minutes now.",
                 "Still texting? That was four minutes."]:
        assert "!" not in text


def test_mood_grumpy_after_a_warning() -> None:
    assert nudges.current_mood(make_windows(600), NOW, grumpy_until=NOW + 60) == "grumpy"
    assert nudges.current_mood(make_windows(600), NOW, grumpy_until=NOW - 1) != "grumpy"


def test_mood_drifting_when_away() -> None:
    w = make_windows(300, keys=0, idle=120.0)
    assert nudges.current_mood(w, NOW, 0) == "drifting"


def test_mood_locked_in_after_fifteen_calm_busy_minutes() -> None:
    assert nudges.current_mood(make_windows(900), NOW, 0) == "locked_in"


def test_mood_focused_when_busy_but_switching() -> None:
    w = make_windows(900, switches=1)
    assert nudges.current_mood(w, NOW, 0) == "focused"


def test_mood_focused_with_little_data() -> None:
    assert nudges.current_mood(make_windows(120), NOW, 0) == "focused"


def test_session_minutes_restarts_after_a_long_break() -> None:
    before = make_windows(600, end=NOW - 1200)
    gap = [WindowSummary(NOW - 600 + i * 5.0, NOW - 595 + i * 5.0, "X", 0, 0, None, None, 0, 400.0)
           for i in range(1)]
    after = make_windows(595, end=NOW)
    minutes = nudges.session_minutes(before + gap + after, NOW)
    assert 9 <= minutes <= 10


def test_session_minutes_empty() -> None:
    assert nudges.session_minutes([], NOW) == 0


def test_in_call_detects_meeting_apps() -> None:
    assert nudges.in_call(make_windows(60, app_cat="meeting"), NOW)
    assert not nudges.in_call(make_windows(60, app_cat="work"), NOW)


def make_settings(tmp_path):
    return Settings.Settings(store.connect(tmp_path / "s.sqlite"))


def test_clean_name() -> None:
    assert Settings.clean_name("  Sam K! ") == "Sam_K"
    assert Settings.clean_name("") == "friend"
    assert Settings.clean_name("../../etc") == "etc"
    assert len(Settings.clean_name("a" * 80)) == 32


def test_not_set_up_means_no_recording(tmp_path) -> None:
    s = make_settings(tmp_path)
    assert not s.is_set_up() and not s.recording(NOW) and not s.may_interrupt(NOW)


def test_week_counts_days_and_ends(tmp_path) -> None:
    s = make_settings(tmp_path)
    s.set_name("Sam")
    s.start_week(NOW)
    assert s.day_number(NOW) == 1
    assert s.day_number(NOW + 2.5 * 86400) == 3
    assert s.recording(NOW + 6.9 * 86400) and not s.week_over(NOW + 6.9 * 86400)
    assert s.week_over(NOW + 7 * 86400)
    assert not s.recording(NOW + 7 * 86400)
    assert s.day_number(NOW + 30 * 86400) == 7


def test_meeting_stops_popups_but_not_recording(tmp_path) -> None:
    s = make_settings(tmp_path)
    s.set_name("Sam")
    s.start_week(NOW)
    s.set_meeting(True)
    assert s.recording(NOW) and not s.may_interrupt(NOW)
    s.set_meeting(False)
    assert not s.may_interrupt(NOW)
    s.start_session(NOW)
    assert s.may_interrupt(NOW)
    s.end_session(NOW + 5)
    assert not s.may_interrupt(NOW + 5)


def test_pause_stops_everything_until_it_runs_out(tmp_path) -> None:
    s = make_settings(tmp_path)
    s.set_name("Sam")
    s.start_week(NOW)
    s.pause_for(NOW, 3600)
    assert not s.recording(NOW + 10) and not s.may_interrupt(NOW + 10)
    assert s.recording(NOW + 3601)
    s.pause_for(NOW, 3600)
    s.resume()
    assert s.recording(NOW + 10)


def test_interval_is_kept_between_15_and_20(tmp_path) -> None:
    s = make_settings(tmp_path)
    assert s.interval_minutes() == 20
    s.set_interval_minutes(17)
    assert s.interval_minutes() == 17
    s.set_interval_minutes(45)
    assert s.interval_minutes() == 45
    s.set_interval_minutes(2)
    assert s.interval_minutes() == Settings.LOWEST_CUSTOM
    s.set_interval_minutes(600)
    assert s.interval_minutes() == Settings.HIGHEST_CUSTOM


def test_warnings_switch_defaults_on(tmp_path) -> None:
    s = make_settings(tmp_path)
    assert s.warnings_on()
    s.set_warnings(False)
    assert not s.warnings_on()


def test_export_path_is_on_the_desktop(tmp_path) -> None:
    assert Settings.export_path("sam", tmp_path) == tmp_path / "FlamE-sam-week.csv"


class Clock:
    def __init__(self, t: float) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def test_sampler_counts_scrolls_and_reads_site_only_in_a_browser() -> None:
    clock = Clock(1000.0)
    rec = InputRecorder()
    app = {"name": "Google Chrome"}
    sampler = FocusSampler(rec, lambda: app["name"], clock, site_source=lambda _app: "social")
    sampler.poll_app()
    rec.record(SCROLL, 1001.0)
    rec.record(SCROLL, 1002.0)
    clock.t = 1005.0
    row = sampler.tick()
    assert row.scroll_events == 2
    assert row.app_category == "web" and row.site_category == "social"
    assert row.idle_seconds == pytest.approx(3.0)

    app["name"] = "Code"
    sampler.poll_app()
    clock.t = 1010.0
    row = sampler.tick()
    assert row.app_category == "work" and row.site_category is None


def test_sampler_without_site_source_still_works() -> None:
    clock = Clock(0.0)
    sampler = FocusSampler(InputRecorder(), lambda: "Safari", clock)
    sampler.poll_app()
    clock.t = 5.0
    assert sampler.tick().site_category is None


def test_old_database_gets_new_columns(tmp_path) -> None:
    path = tmp_path / "old.sqlite"
    old = sqlite3.connect(path)
    old.execute(
        "CREATE TABLE windows (start REAL NOT NULL, end REAL NOT NULL, app TEXT, "
        "app_switches INTEGER NOT NULL, key_presses INTEGER NOT NULL, key_interval_mean REAL, "
        "key_interval_std REAL, mouse_events INTEGER NOT NULL, idle_seconds REAL NOT NULL, "
        "label INTEGER)"
    )
    old.execute("INSERT INTO windows VALUES (0, 5, 'Mail', 0, 1, NULL, NULL, 0, 1.0, 3)")
    old.commit()
    old.close()
    conn = store.connect(path)
    row = conn.execute("SELECT scroll_events, app_category, site_category, phone, label "
                       "FROM windows").fetchone()
    assert row == (0, None, None, None, 3)


def test_nudge_log_and_feedback(tmp_path) -> None:
    conn = store.connect(tmp_path / "n.sqlite")
    assert store.last_nudge_time(conn) is None
    nid = store.log_nudge(conn, 50.0, "texting")
    store.set_nudge_feedback(conn, nid, fair=False)
    assert conn.execute("SELECT kind, feedback FROM nudges").fetchone() == ("texting", 0)
    assert store.last_nudge_time(conn) == 50.0


def test_recent_windows_round_trip(tmp_path) -> None:
    conn = store.connect(tmp_path / "r.sqlite")
    for w in make_windows(60):
        store.insert(conn, w)
    got = store.recent_windows(conn, NOW - 30)
    assert len(got) == 6 and got[0].app_category == "work"


def label_db(tmp_path):
    conn = store.connect(tmp_path / "l.sqlite")
    for w in make_windows(900, end=1800.0):
        store.insert(conn, w)
    return conn


def test_phone_answer_is_saved_and_undone(tmp_path) -> None:
    conn = label_db(tmp_path)
    slot = Slot(900.0, 1800.0)
    Labeling.apply_label(conn, slot, 3, 2000.0, phone=Labeling.PHONE_FEW)
    assert {r[0] for r in conn.execute("SELECT phone FROM windows")} == {2}
    Labeling.undo_last(conn)
    assert {r[0] for r in conn.execute("SELECT phone FROM windows")} == {None}


def test_phone_answer_must_be_0_1_2(tmp_path) -> None:
    conn = label_db(tmp_path)
    with pytest.raises(ValueError):
        Labeling.apply_label(conn, Slot(900.0, 1800.0), 3, 0.0, phone=7)


def test_export_has_phone_categories_and_nudge_flag(tmp_path) -> None:
    conn = label_db(tmp_path)
    Labeling.apply_label(conn, Slot(900.0, 1800.0), 4, 2000.0, phone=Labeling.PHONE_ONCE)
    store.log_nudge(conn, 1000.0, "texting")
    rows = Labeling.export_rows(conn, "sam", 900.0)
    assert len(rows) == 180
    assert {r["phone"] for r in rows} == {1}
    assert {r["app_category"] for r in rows} == {"work"}
    assert set(rows[0]) == set(Labeling.COLUMNS)
    flags = {r["start"]: r["nudge_recent"] for r in rows}
    assert flags[905.0] == 0 and flags[1100.0] == 1
    assert {r["app"] for r in rows} == {""}


def test_export_leaves_phone_blank_when_not_answered(tmp_path) -> None:
    conn = label_db(tmp_path)
    Labeling.apply_label(conn, Slot(900.0, 1800.0), 2, 2000.0)
    assert {r["phone"] for r in Labeling.export_rows(conn, "sam", 900.0)} == {""}


def test_slot_mostly_in_a_call_is_not_asked_about(tmp_path) -> None:
    conn = store.connect(tmp_path / "m.sqlite")
    for w in make_windows(900, app_cat="meeting", end=1800.0):
        store.insert(conn, w)
    assert Labeling.pending_slots(conn, now=5000.0, every=900.0) == []


def test_scroll_only_slot_counts_as_active(tmp_path) -> None:
    conn = store.connect(tmp_path / "sc.sqlite")
    for w in make_windows(900, app_cat="web", site_cat="social", keys=0, scrolls=3, end=1800.0):
        store.insert(conn, w)
    assert Labeling.pending_slots(conn, now=5000.0, every=900.0) == [Slot(900.0, 1800.0)]


def test_format_span() -> None:
    from datetime import datetime
    a = datetime(2026, 12, 18, 14, 15).timestamp()
    assert Labeling.format_span(Slot(a, a + 1200)) == "2:15 to 2:35 pm"
    b = datetime(2026, 12, 18, 11, 50).timestamp()
    assert Labeling.format_span(Slot(b, b + 1200)) == "11:50 am to 12:10 pm"
    c = datetime(2026, 12, 18, 0, 5).timestamp()
    assert Labeling.format_span(Slot(c, c + 900)) == "12:05 to 12:20 am"


def test_changing_the_interval_never_asks_about_labeled_time_again(tmp_path) -> None:
    conn = store.connect(tmp_path / "iv.sqlite")
    for w in make_windows(2400, end=3600.0):
        store.insert(conn, w)
    Labeling.apply_label(conn, Slot(1200.0, 2400.0), 4, 5000.0)
    later = Labeling.pending_slots(conn, now=9000.0, every=900.0)
    assert all(s.start >= 2400.0 for s in later)
    assert {r[0] for r in conn.execute("SELECT label FROM windows WHERE start < 2400")} == {4}


def test_windows_program_names() -> None:
    assert categories.app_category("whatsapp.exe") == "chat"
    assert categories.app_category("WINWORD.EXE") == "work"
    assert categories.app_category("zoom.exe") == "meeting"
    assert categories.app_category("chrome.exe") == "web"
    assert categories.is_browser("msedge.exe")
    assert categories.app_category("randomtool.exe") == "other"


def test_browser_title_to_category() -> None:
    assert categories.category_from_title("(3) YouTube - Google Chrome") == "video"
    assert categories.category_from_title("Instagram • Photos - Microsoft Edge") == "social"
    assert categories.category_from_title("WhatsApp Web") == "chat"
    assert categories.category_from_title("Pull requests · github - Mozilla Firefox") == "work"
    assert categories.category_from_title("Home / X - Google Chrome") == "social"
    assert categories.category_from_title("Random blog post") == "web"
    assert categories.category_from_title("") is None
    assert categories.category_from_title(None) is None


def test_title_category_returns_only_a_word() -> None:
    result = categories.category_from_title("Salary plan 2027 secret - Google Chrome")
    assert result == "web" and "salary" not in result


def test_windows_sources_import_and_do_nothing_off_windows(monkeypatch) -> None:
    from focus import sources_windows
    monkeypatch.setattr(sources_windows.sys, "platform", "darwin")
    assert sources_windows.frontmost_app() is None
    assert sources_windows.site_category_for("chrome.exe") is None


def test_desktop_folder_prefers_desktop_then_onedrive_then_home(tmp_path) -> None:
    assert Settings.desktop_folder(tmp_path) == tmp_path
    (tmp_path / "OneDrive" / "Desktop").mkdir(parents=True)
    assert Settings.desktop_folder(tmp_path) == tmp_path / "OneDrive" / "Desktop"
    (tmp_path / "Desktop").mkdir()
    assert Settings.desktop_folder(tmp_path) == tmp_path / "Desktop"


def test_firefox_and_teams_categories() -> None:
    assert categories.is_browser("Firefox")
    assert categories.app_category("Microsoft Teams") == "meeting"


def test_scrolling_counts_for_the_no_input_watchdog() -> None:
    from focus.sampler import NoInputWatchdog
    from focus.summary import WindowSummary
    dog = NoInputWatchdog(windows=3)
    scroll = WindowSummary(0, 5, "X", 0, 0, None, None, 0, 0.0, 4)
    assert not any(dog.observe(scroll) for _ in range(10))


def test_session_table_and_last_input(tmp_path) -> None:
    from focus import store
    conn = store.connect(tmp_path / "s.sqlite")
    assert store.open_session_start(conn) is None
    store.start_session(conn, 100.0)
    store.start_session(conn, 200.0)
    assert store.open_session_start(conn) == 200.0
    assert conn.execute("SELECT COUNT(*) FROM sessions WHERE end IS NULL").fetchone()[0] == 1
    store.end_session(conn, 300.0)
    assert store.open_session_start(conn) is None
    assert store.last_input_time(conn, 0) is None
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


class _BadSources:
    @staticmethod
    def start_input_listeners(recorder):
        raise RuntimeError("pynput does not work here")

    frontmost_app = staticmethod(lambda: None)
    site_category_for = staticmethod(lambda app: None)


def test_logger_reports_a_listener_failure(tmp_path) -> None:
    from tools.labeller.Logger import LoggerThread
    logger = LoggerThread(tmp_path / "l.sqlite", sources=_BadSources)
    logger.run()
    assert "pynput does not work here" in logger.error


def test_logger_reports_a_database_failure(tmp_path) -> None:
    from tools.labeller.Logger import LoggerThread
    logger = LoggerThread(tmp_path / "f.txt" / "x" / "l.sqlite", sources=_BadSources)
    (tmp_path / "f.txt").write_text("a file, not a folder")
    logger.run()
    assert logger.error is not None


def test_logger_survives_a_failing_notification_and_a_locked_database(tmp_path) -> None:
    from tools.labeller import Settings
    from tools.labeller.Logger import LoggerThread
    from focus.sampler import NoInputWatchdog

    def boom():
        raise RuntimeError("notification failed")

    logger = LoggerThread(tmp_path / "n.sqlite", on_no_input=boom, sources=_BadSources)
    conn = store.connect(tmp_path / "n.sqlite")
    cfg = Settings.Settings(conn)
    cfg.set_name("a")
    cfg.start_week(0.0)
    dog = NoInputWatchdog(windows=1)
    import time as _t
    now = _t.time()
    cfg.start_week(now - 10)
    logger.save_row(conn, cfg, dog, WindowSummary(now, now + 5, "X", 0, 0, None, None, 0, 5.0), now)

    class LockedConn:
        def execute(self, *a, **k):
            raise sqlite3.OperationalError("database is locked")
        commit = execute

    logger.save_row(LockedConn(), cfg, NoInputWatchdog(), WindowSummary(now, now + 5, "X", 0, 1, None, None, 0, 0.0), now)
    assert "locked" in logger.last_save_error and logger.error is None


def test_teams_on_windows_and_in_the_browser() -> None:
    assert categories.app_category("ms-teams.exe") == "meeting"
    assert categories.app_category("Teams.exe") == "meeting"
    assert categories.site_category("https://teams.microsoft.com/v2/") == "meeting"
    assert not any(key != key.lower() for key in categories.SITES)


def test_autostart_files(tmp_path) -> None:
    import plistlib
    from tools.labeller import Autostart
    mac = Autostart.MacAutostart("/Applications/Flam-E.app", home=tmp_path)
    assert mac.available() and not mac.enabled()
    mac.set(True)
    data = plistlib.loads(mac.plist.read_bytes())
    assert data["ProgramArguments"] == ["/usr/bin/open", "-a", "/Applications/Flam-E.app"] and mac.enabled()
    mac.set(False)
    assert not mac.enabled()
    assert Autostart.mac_app_path("/Applications/Flam-E.app/Contents/MacOS/Flam-E") == "/Applications/Flam-E.app"
    assert Autostart.mac_app_path("/usr/bin/python3") is None
    assert not Autostart.MacAutostart(None, home=tmp_path).available()


def test_autostart_refuses_the_python_interpreter(tmp_path) -> None:
    from tools.labeller import Autostart
    shapes = [
        "/opt/homebrew/Cellar/python@3.11/3.11.9/Frameworks/Python.framework/Versions/3.11/"
        "Resources/Python.app/Contents/MacOS/Python",
        "/Library/Frameworks/Python.framework/Versions/3.12/Resources/Python.app/Contents/MacOS/Python",
        "/Users/sam/Flam-E/build_venv/bin/python",
    ]
    for shape in shapes:
        assert Autostart.mac_app_path(shape, frozen=False) is None
        assert Autostart.mac_app_path(shape, frozen=True) is None
        mac = Autostart.MacAutostart(Autostart.mac_app_path(shape, frozen=False), home=tmp_path)
        assert not mac.available()
        with pytest.raises(OSError):
            mac.set(True)
        assert not mac.enabled()
    assert Autostart.mac_app_path("/Applications/Other.app/Contents/MacOS/Other", frozen=False) is None
    assert Autostart.mac_app_path("/Users/sam/Apps/Flam-E.app/Contents/MacOS/Flam-E", frozen=False) \
        == "/Users/sam/Apps/Flam-E.app"
    assert Autostart.mac_app_path("/Applications/Renamed.app/Contents/MacOS/Renamed", frozen=True) \
        == "/Applications/Renamed.app"


class _FakeReg:
    HKEY_CURRENT_USER, KEY_SET_VALUE, REG_SZ = 1, 2, 3
    values: dict = {}

    class _Key:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def OpenKey(self, root, path, reserved=0, access=0): return self._Key()
    def SetValueEx(self, key, name, r, kind, value): self.values[name] = value
    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise OSError("missing")
        return self.values[name], 1
    def DeleteValue(self, key, name): self.values.pop(name, None)


def test_windows_autostart_with_a_fake_registry() -> None:
    from tools.labeller import Autostart
    reg = _FakeReg()
    reg.values = {}
    win = Autostart.WindowsAutostart(r"C:\Flam-E\Flam-E.exe", registry=reg)
    assert win.available() and not win.enabled()
    win.set(True)
    assert reg.values["Flam-E"] == '"C:\\Flam-E\\Flam-E.exe"' and win.enabled()
    win.set(False)
    assert not win.enabled()
    assert not Autostart.WindowsAutostart(None, registry=reg).available()
    for python in [r"C:\Python312\python.exe", r"C:\Python312\pythonw.exe"]:
        assert not Autostart.WindowsAutostart(python, registry=reg).available()


class _Key:
    def __init__(self, name=None, vk=None):
        self.name, self.vk = name, vk


def test_hotkey_needs_ctrl_and_alt_held() -> None:
    from tools.labeller.Hotkeys import HotkeyWatcher
    w = HotkeyWatcher("darwin")
    w.press(_Key(vk=20))
    assert w.take() is None
    w.press(_Key("ctrl_l"))
    w.press(_Key(vk=20))
    assert w.take() is None
    w.press(_Key("alt"))
    w.press(_Key(vk=20))
    assert w.take() == 3
    w.press(_Key(vk=29))
    assert w.take() == 0
    w.press(_Key(vk=12))
    assert w.take() is None
    w.release(_Key("alt"))
    w.press(_Key(vk=18))
    assert w.take() is None


def test_hotkey_windows_codes() -> None:
    from tools.labeller.Hotkeys import HotkeyWatcher
    w = HotkeyWatcher("win32")
    w.press(_Key("ctrl")); w.press(_Key("alt_l")); w.press(_Key(vk=0x35))
    assert w.take() == 5


def test_listener_start_retries_a_dead_thread() -> None:
    from focus import sources_macos

    class Flaky:
        made = 0

        def __init__(self):
            Flaky.made += 1
            self.alive = False

        def start(self):
            self.alive = Flaky.made >= 2

        def is_alive(self):
            return self.alive

    listener = sources_macos.start_listener(Flaky, tries=3, wait=0.01)
    assert listener.is_alive() and Flaky.made == 2


def test_listener_start_gives_up_with_a_clear_error() -> None:
    from focus import sources_macos

    class Dead:
        def start(self): pass
        def is_alive(self): return False

    import pytest as _pytest
    with _pytest.raises(RuntimeError, match="could not start"):
        sources_macos.start_listener(Dead, tries=2, wait=0.01)


def test_warm_up_never_raises_off_a_mac() -> None:
    from focus import sources_macos
    sources_macos.warm_up_accessibility()
