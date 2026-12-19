"""Settings and the 7 day limit, saved in the `meta` table of the focus database."""

from __future__ import annotations

import re
import secrets
import sqlite3
from pathlib import Path

from focus import store

WEEK_DAYS = 7
DAY = 86400.0
MIN_INTERVAL = 15
MAX_INTERVAL = 20
LOWEST_CUSTOM = 5
HIGHEST_CUSTOM = 60
DEFAULT_INTERVAL = 20


def clean_name(text: str) -> str:
    """Turns what someone typed into a short id: letters, digits, _ and - only."""
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", text.strip()).strip("_")[:32]
    return name or "friend"


class Settings:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def name(self) -> str | None:
        return store.get_meta(self.conn, "participant")

    def set_name(self, text: str) -> None:
        store.set_meta(self.conn, "participant", clean_name(text)[:24] + "-" + secrets.token_hex(2))

    def week_start(self) -> float | None:
        value = store.get_meta(self.conn, "week_start")
        return float(value) if value else None

    def start_week(self, now: float) -> None:
        store.set_meta(self.conn, "week_start", str(now))

    def is_set_up(self) -> bool:
        return self.name() is not None and self.week_start() is not None

    def day_number(self, now: float) -> int:
        """1 on the first day. Stays at 7 until the week is over."""
        start = self.week_start()
        if start is None:
            return 1
        return min(WEEK_DAYS, int((now - start) // DAY) + 1)

    def week_over(self, now: float) -> bool:
        start = self.week_start()
        return start is not None and now - start >= WEEK_DAYS * DAY

    def new_week(self, now: float) -> None:
        """Starts another 7 days (the old rows stay in the file but are not exported again)."""
        self.start_week(now)
        store.set_meta(self.conn, "exported", "0")

    def session_start(self) -> float | None:
        return store.open_session_start(self.conn)

    def session_active(self) -> bool:
        return self.session_start() is not None

    def start_session(self, now: float) -> None:
        store.start_session(self.conn, now)

    def end_session(self, now: float) -> None:
        store.end_session(self.conn, now)

    def interval_minutes(self) -> int:
        value = int(store.get_meta(self.conn, "interval", str(DEFAULT_INTERVAL)))
        return max(LOWEST_CUSTOM, min(HIGHEST_CUSTOM, value))

    def set_interval_minutes(self, minutes: int) -> None:
        minutes = max(LOWEST_CUSTOM, min(HIGHEST_CUSTOM, int(minutes)))
        store.set_meta(self.conn, "interval", str(minutes))

    def warnings_on(self) -> bool:
        return store.get_meta(self.conn, "warnings", "1") == "1"

    def set_warnings(self, on: bool) -> None:
        store.set_meta(self.conn, "warnings", "1" if on else "0")

    def in_meeting(self) -> bool:
        return store.get_meta(self.conn, "meeting", "0") == "1"

    def set_meeting(self, on: bool) -> None:
        store.set_meta(self.conn, "meeting", "1" if on else "0")

    def paused_until(self) -> float:
        return float(store.get_meta(self.conn, "paused_until", "0"))

    def pause_for(self, now: float, seconds: float) -> None:
        store.set_meta(self.conn, "paused_until", str(now + seconds))

    def resume(self) -> None:
        store.set_meta(self.conn, "paused_until", "0")

    def is_paused(self, now: float) -> bool:
        return now < self.paused_until()

    def recording(self, now: float) -> bool:
        """False when the week is over, or the person paused. A meeting stops pop-ups, not recording."""
        if not self.is_set_up() or self.week_over(now):
            return False
        return not self.is_paused(now)

    def may_interrupt(self, now: float) -> bool:
        """False on a break (no session), in a meeting, when paused, or when the week is over: no pop-ups."""
        return self.recording(now) and not self.in_meeting() and self.session_active()


def desktop_folder(home: Path | None = None) -> Path:
    """The Desktop. On Windows with OneDrive it can live in OneDrive; if neither exists, the home folder."""
    home = home or Path.home()
    for candidate in [home / "Desktop", home / "OneDrive" / "Desktop"]:
        if candidate.is_dir():
            return candidate
    return home


def export_path(name: str, folder: Path | None = None) -> Path:
    """Where the final file goes: the Desktop, so it is easy to find and send on WhatsApp."""
    folder = folder or desktop_folder()
    return folder / ("FlamE-" + name + "-week.csv")
