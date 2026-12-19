"""Checks the macOS screen part (tools/labeller/MacScreen.py) with fake rumps and fake pop-ups."""

from __future__ import annotations

import importlib
import sys
import types

import pytest


class FakeMenuItem:
    def __init__(self, title, callback=None):
        self.title = title
        self.callback = callback
        self.state = 0

    def add(self, item):
        pass


class FakeApp:
    def __init__(self, name, title=None, icon=None, template=None, quit_button=None):
        self.icon = icon
        self.menu = []


class FakeTimer:
    def __init__(self, callback, interval):
        pass

    def start(self):
        pass


@pytest.fixture
def main(tmp_path, monkeypatch):
    calls = {"alerts": [], "checkins": [], "warnings": []}
    fake_rumps = types.ModuleType("rumps")
    fake_rumps.App = FakeApp
    fake_rumps.MenuItem = FakeMenuItem
    fake_rumps.Timer = FakeTimer
    fake_rumps.alert = lambda **kw: calls["alerts"].append(kw) or 1
    fake_rumps.notification = lambda *a, **k: None
    fake_rumps.quit_application = lambda: calls.setdefault("quit", True)
    fake_panels = types.ModuleType("tools.labeller.MacCards")
    fake_panels.show_checkin = lambda span, done, minutes=15, activity=None: calls["checkins"].append((span, done))
    fake_panels.show_warning = lambda msg, done: calls["warnings"].append((msg, done))
    fake_panels.answer_checkin = lambda choice: calls.setdefault("answers", []).append(choice)
    monkeypatch.setitem(sys.modules, "rumps", fake_rumps)
    monkeypatch.setitem(sys.modules, "tools.labeller.MacCards", fake_panels)
    monkeypatch.setattr("tools.labeller.MacCards", fake_panels, raising=False)
    sys.modules.pop("tools.labeller.MacScreen", None)
    module = importlib.import_module("tools.labeller.MacScreen")
    monkeypatch.setattr(module, "DB_PATH", tmp_path / "app.sqlite")
    module.calls = calls
    yield module
    sys.modules.pop("tools.labeller.MacScreen", None)


def test_menu_is_wired_to_the_controller(main) -> None:
    app = main.FlamEApp()
    assert app.start_item.title == "Start focus session"
    app.toggle_session(None)
    assert app.start_item.title == "End session (take a break)"
    app.toggle_session(None)
    assert app.start_item.title == "Start focus session"
    app.toggle_warnings(None)
    assert app.warnings_item.state == 0
    app.pick_interval(types.SimpleNamespace(minutes=16))
    assert app.interval_items[16].state == 1 and app.interval_items[20].state == 0
    app.toggle_meeting(None)
    assert app.meeting_item.state == 1
    app.toggle_pause(None)
    assert app.pause_item.title == "Resume"


def test_controller_screen_calls_reach_the_menu(main) -> None:
    app = main.FlamEApp()
    screen = app.control.ui
    screen.set_texts("On a break", "No session running", "Day 1 of 7, 0 check-ins answered")
    assert app.status_item.title == "On a break" and app.week_item.title.startswith("Day 1")
    screen.set_mood("grumpy")
    assert app.icon.endswith("grumpy_icon.png")
    assert screen.alert("T", "M", "OK", "No") is True
    screen.show_checkin("10:00 to 10:20", lambda *a: None)
    screen.show_warning("hey", lambda a: None)
    assert len(main.calls["checkins"]) == 1 and len(main.calls["warnings"]) == 1


def test_a_failing_tick_does_not_crash_the_app(main, monkeypatch) -> None:
    app = main.FlamEApp()
    monkeypatch.setattr(app.control, "tick", lambda: 1 / 0)
    app.tick(None)
    assert app.status_item.title.startswith("Problem")
