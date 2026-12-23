"""Small app settings, kept as one JSON string in the meta table."""

from __future__ import annotations

import json
import sqlite3

from focus import store

DEFAULTS = {
    "warnings": True,
    "sensitivity": "normal",  # gentle, normal or strict: how long between two warnings
    "pause_in_meetings": True,
    "away_after_minutes": 5,
    "open_at_login": False,
    "mirror_to_device": True,
    "device_brightness": 60,
    "shadow_mode": True,
    "task_lock": True,
    "os_shield": False,
}

COOLDOWN_SECONDS = {"gentle": 1200, "normal": 600, "strict": 300}
KEY = "app_settings"


class Settings:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def all(self) -> dict:
        values = dict(DEFAULTS)
        try:
            saved = json.loads(store.get_meta(self.conn, KEY) or "{}")
        except ValueError:
            saved = {}
        for name, value in saved.items():
            if name in DEFAULTS and type(value) is type(DEFAULTS[name]):
                values[name] = value
        return values

    def update(self, changes: dict) -> dict:
        values = self.all()
        for name, value in changes.items():
            if name not in DEFAULTS or type(value) is not type(DEFAULTS[name]):
                continue
            if name == "sensitivity" and value not in COOLDOWN_SECONDS:
                continue
            if name == "away_after_minutes" and not 1 <= value <= 60:
                continue
            if name == "device_brightness" and not 5 <= value <= 100:
                continue
            values[name] = value
        store.set_meta(self.conn, KEY, json.dumps(values))
        return values

    def cooldown_seconds(self) -> int:
        return COOLDOWN_SECONDS[self.all()["sensitivity"]]
