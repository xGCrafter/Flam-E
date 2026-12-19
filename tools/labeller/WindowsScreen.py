"""The Flam-E tray app for Windows. Run from source:  python -m tools.labeller.Main"""

import os
import queue
import subprocess
import tkinter as tk
from pathlib import Path

import pystray
from PIL import Image

from focus import nudges, sources_windows, store

from tools.labeller import Autostart, Hotkeys
from tools.labeller import Settings
from tools.labeller import assets_dir
from tools.labeller.Logger import LoggerThread
from tools.labeller import WindowsCards
from tools.labeller.Controller import Controller

APPDATA = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
DB_PATH = APPDATA / "Flam-E" / "focus.sqlite"
TICK_MS = 5000


def tray_image(mood):
    """The 40x40 menu icon, cropped to its middle so the flame fills the small tray slot."""
    image = Image.open(assets_dir() / (mood + "_icon.png")).convert("RGBA")
    return image.crop((4, 4, 36, 36)).resize((32, 32), Image.NEAREST)


class WindowsScreen:
    """What the controller calls when it needs something on screen. Runs on the tk thread."""

    def __init__(self, app):
        self.app = app

    def show_checkin(self, span_text, on_done, minutes=15, activity=None):
        self.app.popups.show_checkin(span_text, on_done, minutes, activity)

    def show_warning(self, message, on_answer):
        self.app.popups.show_warning(message, on_answer)

    def answer_checkin(self, choice):
        if self.app.popups.checkin_answer is not None:
            self.app.popups.checkin_answer(choice)

    def set_mood(self, mood):
        self.app.icon.icon = tray_image(mood)

    def set_texts(self, status, session, week):
        self.app.texts = (status, session, week)
        self.app.refresh_menu()

    def set_switches(self, warnings, meeting, paused, interval, session, autostart=False):
        self.app.switches = {"warnings": warnings, "meeting": meeting, "paused": paused,
                             "interval": interval, "session": session, "login": autostart}
        self.app.refresh_menu()

    def alert(self, title, message, ok, cancel):
        return bool(self.app.popups.dialog(title, message, ok, cancel))

    def ask_text(self, message, title, ok="OK"):
        return self.app.popups.dialog(title, message, ok, None, ask=True)

    def reveal(self, path):
        subprocess.Popen(["explorer", "/select," + str(path)])


class FlamEApp:
    def __init__(self):
        WindowsCards.make_dpi_aware()
        self.root = tk.Tk()
        self.root.withdraw()
        self.popups = WindowsCards.Popups(self.root)
        self.jobs = queue.Queue()
        self.texts = ("Focused", "No session running", "Day 1 of 7")
        self.switches = {"warnings": True, "meeting": False, "paused": False,
                         "interval": Settings.DEFAULT_INTERVAL, "session": False, "login": False}

        conn = store.connect(DB_PATH)
        self.control = Controller(conn, WindowsScreen(self), start_logger=self.make_logger,
                               autostart=Autostart.WindowsAutostart(),
                               hotkeys=Hotkeys.HotkeyWatcher())
        self.icon = pystray.Icon("Flam-E", tray_image(nudges.FOCUSED), "Flam-E", self.build_menu())

    def later(self, function, *args):
        """Menu clicks arrive on the tray thread; run them on the tk thread."""
        return lambda icon=None, item=None: self.jobs.put((function, args))

    def build_menu(self):
        item = pystray.MenuItem
        interval_items = [
            item(str(m) + " minutes", self.later(self.control.pick_interval, m),
                 checked=lambda _i, m=m: self.switches["interval"] == m, radio=True)
            for m in range(Settings.MIN_INTERVAL, Settings.MAX_INTERVAL + 1)
        ]
        return pystray.Menu(
            item(lambda _i: self.texts[0], None, enabled=False),
            item(lambda _i: self.texts[1], None, enabled=False),
            item(lambda _i: "End session (take a break)" if self.switches["session"]
                 else "Start focus session", self.later(self.control.toggle_session), default=True),
            pystray.Menu.SEPARATOR,
            item("Warnings", self.later(self.control.toggle_warnings),
                 checked=lambda _i: self.switches["warnings"]),
            item("I'm in a meeting", self.later(self.control.toggle_meeting),
                 checked=lambda _i: self.switches["meeting"]),
            item(lambda _i: "Resume" if self.switches["paused"] else "Pause for 1 hour",
                 self.later(self.control.toggle_pause)),
            item("Check in every", pystray.Menu(
                *interval_items,
                item(lambda _i: ("Custom: " + str(self.switches["interval"]) + " minutes..."
                                 if self.switches["interval"] not in self.preset_intervals() else "Custom..."),
                     self.later(self.control.custom_interval),
                     checked=lambda _i: self.switches["interval"] not in self.preset_intervals()))),
            pystray.Menu.SEPARATOR,
            item(lambda _i: self.texts[2], None, enabled=False),
            item("Answer a missed check-in", self.later(self.control.answer_missed)),
            pystray.Menu.SEPARATOR,
            item("Check that it works", self.later(self.control.start_self_test)),
            item("What is recorded?", self.later(self.control.show_recorded)),
            item("Save my data now", self.later(self.control.save_now)),
            item("Open at login", self.later(self.control.toggle_autostart),
                 checked=lambda _i: self.switches["login"]),
            item("Delete my last 30 minutes", self.later(self.control.delete_recent)),
            item("Start a new week", self.later(self.control.start_new_week)),
            item("Quit Flam-E", self.later(self.quit)),
        )

    def preset_intervals(self):
        return range(Settings.MIN_INTERVAL, Settings.MAX_INTERVAL + 1)

    def refresh_menu(self):
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def make_logger(self):
        logger = LoggerThread(DB_PATH, on_no_input=self.no_input_warning, sources=sources_windows)
        logger.start()
        return logger

    def no_input_warning(self):
        try:
            self.icon.notify("Flam-E cannot see your keyboard or mouse. Try closing and reopening it.",
                             "Flam-E")
        except Exception:
            pass

    def pump(self):
        """Every 100 ms: run the menu clicks that are waiting."""
        try:
            while True:
                function, args = self.jobs.get_nowait()
                try:
                    function(*args)
                except Exception as error:
                    self.texts = ("Problem: " + repr(error)[:60],) + self.texts[1:]
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    def poll_keys(self):
        try:
            self.control.poll_hotkeys()
        except Exception:
            pass
        self.root.after(300, self.poll_keys)

    def tick(self):
        try:
            self.control.tick()
        except Exception as error:
            self.texts = ("Problem: " + repr(error)[:60],) + self.texts[1:]
            self.refresh_menu()
        self.root.after(TICK_MS, self.tick)

    def first_run(self):
        if not self.control.first_run():
            self.quit()
            return
        self.tick()

    def quit(self):
        self.control.stop_logging()
        try:
            self.icon.stop()
        except Exception:
            pass
        self.root.quit()

    def run(self):
        self.icon.run_detached()
        self.root.after(100, self.pump)
        self.root.after(300, self.poll_keys)
        self.root.after(500, self.first_run)
        self.root.mainloop()


def main():
    FlamEApp().run()


if __name__ == "__main__":
    main()
