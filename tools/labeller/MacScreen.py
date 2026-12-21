"""The Flam-E menu bar app. Run from source:  python -m tools.labeller.Main"""

import subprocess
from pathlib import Path

import rumps

from focus import nudges, sources_macos, store

from tools.labeller import Autostart, Hotkeys
from tools.labeller import Settings
from tools.labeller import MacCards, assets_dir
from tools.labeller.Logger import LoggerThread
from tools.labeller.Controller import Controller

DB_PATH = Path.home() / "Library" / "Application Support" / "Flam-E" / "focus.sqlite"
TICK_SECONDS = 5

PERMISSIONS = (
    "Flam-E needs two permissions to see typing and mouse activity.\n\n"
    "In Privacy & Security, turn Flam-E on under Accessibility and under Input Monitoring. "
    "Then quit Flam-E from its menu and open it again.\n\n"
    "If a website category never shows up, also allow Flam-E to control your browser "
    "when macOS asks."
)


def icon_file(mood):
    return str(assets_dir() / (mood + "_icon.png"))


class MacScreen:
    """What the controller calls when it needs something on screen."""

    def __init__(self, app):
        self.app = app

    def show_checkin(self, span_text, on_done, minutes=15, activity=None):
        MacCards.show_checkin(span_text, on_done, minutes, activity)

    def show_warning(self, message, on_answer):
        MacCards.show_warning(message, on_answer)

    def answer_checkin(self, choice):
        MacCards.answer_checkin(choice)

    def set_mood(self, mood):
        self.app.icon = icon_file(mood)

    def set_texts(self, status, session, week):
        self.app.status_item.title = status
        self.app.session_item.title = session
        self.app.week_item.title = week

    def set_switches(self, warnings, meeting, paused, interval, session, autostart=False):
        app = self.app
        app.warnings_item.state = 1 if warnings else 0
        app.meeting_item.state = 1 if meeting else 0
        app.login_item.state = 1 if autostart else 0
        app.pause_item.title = "Resume" if paused else "Pause for 1 hour"
        app.start_item.title = "End session (take a break)" if session else "Start focus session"
        for minutes, item in app.interval_items.items():
            item.state = 1 if minutes == interval else 0
        custom = interval not in app.interval_items
        app.custom_item.state = 1 if custom else 0
        app.custom_item.title = "Custom: " + str(interval) + " minutes..." if custom else "Custom..."

    def alert(self, title, message, ok, cancel):
        return rumps.alert(title=title, message=message, ok=ok, cancel=cancel) == 1

    def ask_text(self, message, title, ok="OK"):
        return rumps.Window(message=message, title=title, default_text="", ok=ok,
                            cancel=None, dimensions=(260, 24)).run().text

    def reveal(self, path):
        subprocess.run(["open", "-R", str(path)])


def make_logger():
    logger = LoggerThread(DB_PATH)
    logger.start()
    return logger


class FlamEApp(rumps.App):
    def __init__(self):
        super().__init__("Flam-E", title=None, icon=icon_file(nudges.FOCUSED), template=False,
                         quit_button=None)
        conn = store.connect(DB_PATH)

        self.status_item = rumps.MenuItem("Focused")
        self.session_item = rumps.MenuItem("No session running")
        self.start_item = rumps.MenuItem("Start focus session", callback=self.toggle_session)
        self.warnings_item = rumps.MenuItem("Warnings", callback=self.toggle_warnings)
        self.meeting_item = rumps.MenuItem("I'm in a meeting", callback=self.toggle_meeting)
        self.pause_item = rumps.MenuItem("Pause for 1 hour", callback=self.toggle_pause)
        self.login_item = rumps.MenuItem("Open at login", callback=lambda _: self.control.toggle_autostart())
        self.interval_menu = rumps.MenuItem("Check in every")
        self.interval_items = {}
        for minutes in range(Settings.MIN_INTERVAL, Settings.MAX_INTERVAL + 1):
            item = rumps.MenuItem(str(minutes) + " minutes", callback=self.pick_interval)
            item.minutes = minutes
            self.interval_items[minutes] = item
            self.interval_menu.add(item)
        self.custom_item = rumps.MenuItem("Custom...", callback=lambda _: self.control.custom_interval())
        self.interval_menu.add(self.custom_item)
        self.week_item = rumps.MenuItem("Day 1 of 7")

        self.menu = [
            self.status_item,
            self.session_item,
            self.start_item,
            None,
            self.warnings_item,
            self.meeting_item,
            self.pause_item,
            self.interval_menu,
            None,
            self.week_item,
            rumps.MenuItem("Answer a missed check-in", callback=lambda _: self.control.answer_missed()),
            rumps.MenuItem("Change my last answer", callback=lambda _: self.control.fix_last_answer()),
            None,
            rumps.MenuItem("Check that it works", callback=lambda _: self.control.start_self_test()),
            rumps.MenuItem("What is recorded?", callback=lambda _: self.control.show_recorded()),
            rumps.MenuItem("Save my data now", callback=lambda _: self.control.save_now()),
            self.login_item,
            rumps.MenuItem("Delete my last 30 minutes", callback=lambda _: self.control.delete_recent()),
            rumps.MenuItem("Start a new week", callback=lambda _: self.control.start_new_week()),
            rumps.MenuItem("Quit Flam-E", callback=self.quit),
        ]
        self.control = Controller(conn, MacScreen(self), start_logger=make_logger,
                                  autostart=Autostart.MacAutostart(),
                                  hotkeys=Hotkeys.HotkeyWatcher())

        self.start_timer = rumps.Timer(self.first_run, 1)
        self.start_timer.start()
        self.tick_timer = rumps.Timer(self.tick, TICK_SECONDS)
        self.tick_timer.start()
        self.key_timer = rumps.Timer(self.poll_keys, 0.3)
        self.key_timer.start()

    def first_run(self, timer):
        timer.stop()
        if not self.control.first_run():
            rumps.quit_application()
            return
        if not self.control.settings.is_set_up():
            return
        missing = sources_macos.missing_permissions()
        if (missing is not None and any(missing)) or store.get_meta(
                self.control.conn, "permissions_shown") != "1":
            store.set_meta(self.control.conn, "permissions_shown", "1")
            message = PERMISSIONS
            if missing is not None and any(missing):
                names = [name for name, absent in zip(
                    ("Accessibility", "Input Monitoring"), missing) if absent]
                message = ("Flam-E cannot record until you allow: " + " and ".join(names)
                           + ".\n\n" + PERMISSIONS)
            if rumps.alert(title="One more step", message=message, ok="Open settings",
                           cancel="Later") == 1:
                subprocess.run(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"])
                subprocess.run(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"])

    def tick(self, _timer):
        try:
            self.control.tick()
        except Exception as error:
            self.status_item.title = "Problem: " + repr(error)[:60]

    def poll_keys(self, _timer):
        try:
            self.control.poll_hotkeys()
        except Exception:
            pass

    def toggle_session(self, _sender):
        self.control.toggle_session()

    def toggle_warnings(self, _sender):
        self.control.toggle_warnings()

    def toggle_meeting(self, _sender):
        self.control.toggle_meeting()

    def toggle_pause(self, _sender):
        self.control.toggle_pause()

    def pick_interval(self, sender):
        self.control.pick_interval(sender.minutes)

    def quit(self, _sender):
        self.control.stop_logging()
        rumps.quit_application()


def main():
    FlamEApp().run()


if __name__ == "__main__":
    main()
