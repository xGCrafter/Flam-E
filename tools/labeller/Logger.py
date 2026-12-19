"""Runs the focus sensor in a background thread while the menu bar app is open."""

from __future__ import annotations

import sqlite3
import threading
import time
from typing import Callable

from tools.labeller import Settings
from focus import sources_macos, store
from focus.sampler import FocusSampler, InputRecorder, NoInputWatchdog

WINDOW_SECONDS = 5.0


class LoggerThread(threading.Thread):
    def __init__(self, db_path, on_no_input: Callable[[], None] | None = None,
                 sources=sources_macos) -> None:
        """sources is sources_macos or sources_windows: anything with the same four functions."""
        super().__init__(daemon=True)
        self.sources = sources
        self.db_path = db_path
        self.on_no_input = on_no_input
        self.stop_flag = threading.Event()
        self.error: str | None = None
        self.last_save_error: str | None = None

    def run(self) -> None:
        conn = None
        listeners = []
        try:
            conn = store.connect(self.db_path)
            settings = Settings.Settings(conn)
            recorder = InputRecorder()
            listeners = self.sources.start_input_listeners(recorder)
            sampler = FocusSampler(
                recorder, self.sources.frontmost_app, time.time,
                site_source=self.sources.site_category_for,
            )
            watchdog = NoInputWatchdog()
            next_tick = time.time() + WINDOW_SECONDS
            while not self.stop_flag.is_set():
                sampler.poll_app()
                now = time.time()
                if now >= next_tick:
                    row = sampler.tick()
                    self.save_row(conn, settings, watchdog, row, now)
                    if now - next_tick < WINDOW_SECONDS:
                        next_tick = next_tick + WINDOW_SECONDS
                    else:
                        next_tick = now + WINDOW_SECONDS
                self.stop_flag.wait(min(1.0, max(0.01, next_tick - time.time())))
        except Exception as error:
            self.error = repr(error)
        finally:
            for listener in listeners:
                try:
                    listener.stop()  # type: ignore[attr-defined]
                except Exception:
                    pass
            if conn is not None:
                conn.close()

    def save_row(self, conn, settings, watchdog, row, now) -> None:
        """One 5 second window. A busy or locked database loses this one row, not the whole logger."""
        try:
            if settings.recording(now):
                store.insert(conn, row)
                if watchdog.observe(row):
                    self.warn_no_input()
        except sqlite3.Error as error:
            self.last_save_error = repr(error)

    def warn_no_input(self) -> None:
        if self.on_no_input is None:
            return
        try:
            self.on_no_input()
        except Exception:
            pass

    def stop(self) -> None:
        self.stop_flag.set()
