"""The engine: reads the sensor, picks a state, gives warnings, keeps the session.

It never touches the screen. It returns small dicts ("events") and the bridge sends them to
the window. The clock and the sampler are passed in, so tests run without any OS access.
"""

from __future__ import annotations

import csv
import sqlite3

from app.service import classifier as states
from app.service.off_task import OffTaskTracker
from app.service.rescue import RescueService
from app.service.settings import Settings
from app.service.shield import FlowShield
from app.service.task_set import TaskSet
from focus import categories, nudges, store
from focus.sampler import FocusSampler, NoInputWatchdog

WINDOW_SECONDS = 5.0
LOOKBACK = 900
STATS_SECONDS = 600
NUDGE_MEMORY = 600.0  # a growl counts as "recent" for this many seconds after it (same as the labeller export)
MIN_SESSION_NOTE = 1

BLIND_MESSAGE = (
    "Flam-E has not seen any typing or mouse use for a while. If you have been using the computer, "
    "a permission is missing (macOS: Accessibility and Input Monitoring)."
)


class Engine:
    def __init__(self, conn: sqlite3.Connection, sampler: FocusSampler, clock, classifier=None,
                 window_seconds: float = WINDOW_SECONDS, task_set: TaskSet | None = None,
                 os_quiet=None) -> None:
        self.conn = conn
        self.sampler = sampler
        self.clock = clock
        self.task_set = task_set if task_set is not None else TaskSet()
        self.off_task = OffTaskTracker(self.task_set)
        self.settings = Settings(conn)
        self.task_set.set_enabled(self.settings.all()["task_lock"])
        self.rescue = RescueService(self.task_set, self.settings)
        self.shield = FlowShield(conn, self.settings, os_quiet)
        self.classifier = classifier or states.RuleClassifier(self.settings.all()["away_after_minutes"] * 60)
        self.window_seconds = window_seconds
        self.watchdog = NoInputWatchdog()
        self.next_tick = clock() + window_seconds
        self.grumpy_until = 0.0
        self.paused_until = 0.0
        self.meeting = False
        self.state = states.AWAY
        self.detail = "Waiting for the first minute of data."

    # ---- called about once a second --------------------------------------

    def tick(self) -> list[dict]:
        events: list[dict] = self.shield.drain_events()
        self.sampler.poll_app()
        now = self.clock()
        if now < self.next_tick:
            return events
        row = self.sampler.tick()
        paused = self.is_paused(now)
        eligible = False
        if not paused:
            try:
                store.insert(self.conn, row)
            except sqlite3.Error as error:
                events.append({"type": "error", "message": "Could not save a window: " + repr(error)})
            eligible = self._track_off_task(row)
        else:
            self.off_task.reset()
        if self.watchdog.observe(row) and not paused:
            events.append({"type": "blind", "message": BLIND_MESSAGE})
        if now - self.next_tick < self.window_seconds:
            self.next_tick += self.window_seconds
        else:
            self.next_tick = now + self.window_seconds
        if not paused:
            events += self.maybe_rescue(now, eligible)
        events += self.after_window(now, paused)
        return events

    def _track_off_task(self, row) -> bool:
        if self.session_start() is None or not self.settings.all()["task_lock"]:
            self.off_task.reset()
            return False
        episode = self.off_task.observe(row)
        if episode is not None:
            store.set_off_task(self.conn, episode[0], episode[1])
            return True
        return False

    def maybe_rescue(self, now: float, eligible: bool) -> list[dict]:
        if self.shield.active or not eligible or self.session_start() is None or self.paused_by(now):
            return []
        offer = self.rescue.consider(now, eligible=True)
        if offer is None:
            return []
        event_name = "would_offer" if offer.shadow else "offered"
        rescue_id = store.log_rescue_event(self.conn, now, event_name)
        if offer.shadow:
            return []
        return [{
            "type": "rescue",
            "id": rescue_id,
            "window_label": offer.label,
            "prompt": "Still on task?",
            "actions": ["Take me back", "I'm fine", "Allow this"],
        }]

    def after_window(self, now: float, paused: bool = False) -> list[dict]:
        events = []
        windows = store.recent_windows(self.conn, now - LOOKBACK)
        self.state = self.classifier.classify(windows, now, self.grumpy_until)
        was_active = self.shield.active
        self.shield.observe(now, states.AWAY if paused else self.state)
        if not was_active and self.shield.active:
            self.rescue.cancel_open()
        events += self.shield.drain_events()
        nudge = self.maybe_warn(windows, now)
        if nudge is not None:
            events.append(nudge)
        self.state = self.classifier.classify(windows, now, self.grumpy_until)
        self.detail = self.describe(windows, now)
        events.append(self.state_event(now, windows))
        return events

    def maybe_warn(self, windows, now: float) -> dict | None:
        values = self.settings.all()
        if self.shield.active or not values["warnings"] or self.paused_by(now) or self.session_start() is None:
            return None
        if self.state == states.AWAY:
            return None
        last = store.last_nudge_time(self.conn)
        if last is not None and now - last < self.settings.cooldown_seconds():
            return None
        found = nudges.check_nudge(windows, now, None)
        if found is None:
            return None
        nudge_id = store.log_nudge(self.conn, now, found.kind)
        self.grumpy_until = now + nudges.GRUMPY_SECONDS
        return {"type": "nudge", "id": nudge_id, "kind": found.kind, "message": found.message}

    # ---- what the window shows -------------------------------------------

    def state_event(self, now: float, windows=None) -> dict:
        if windows is None:
            windows = store.recent_windows(self.conn, now - LOOKBACK)
        return {
            "type": "state",
            "state": self.state,
            "word": states.WORDS[self.state],
            "sprite": states.SPRITES[self.state],
            "detail": self.detail,
            "session_start": self.session_start(),
            "paused_until": self.paused_until if now < self.paused_until else None,
            "meeting": self.meeting,
            "rescue": self.rescue.state,
            "shield": self.shield.active,
            "quiet": self.shield.quiet,
            "shield_error": self.shield.error,
            "stats": self.stats(windows, now),
            "now": now,
        }

    def stats(self, windows, now: float) -> dict:
        recent = nudges.last_seconds(windows, now, STATS_SECONDS)
        covered = sum(w.end - w.start for w in recent)
        if covered <= 0:
            return {"keys_per_min": 0, "switches": 0, "idle_percent": 0}
        keys = sum(w.key_presses for w in recent)
        idle = sum(1 for w in recent if w.key_presses + w.mouse_events + w.scroll_events == 0)
        return {
            "keys_per_min": round(keys * 60 / covered),
            "switches": sum(w.app_switches for w in recent),
            "idle_percent": round(100 * idle / len(recent)),
        }

    def describe(self, windows, now: float) -> str:
        recent = nudges.last_seconds(windows, now, 300)
        app = recent[-1].app if recent else None
        if self.state == states.GRUMPY:
            return "I growled. Tell me if that was fair."
        if self.state == states.AWAY:
            return "No typing or mouse use for a while."
        if self.state == states.DRIFTING:
            word = nudges.window_category(recent[-1]) if recent else None
            if word in nudges.DISTRACTING or word == categories.CHAT:
                return "Mostly " + word + " for the last few minutes."
            return "Typing has slowed down."
        minutes = nudges.session_minutes(windows, now)
        if app and self.state == states.LOCKED_IN:
            return app + " for " + str(minutes) + " minutes, no app hopping."
        if app:
            return "Working in " + app + "."
        return "Steady typing."

    # ---- commands from the window ----------------------------------------

    def session_start(self) -> float | None:
        return store.open_session_start(self.conn)

    def start_session(self) -> None:
        now = self.clock()
        store.start_session(self.conn, now)
        self.task_set.start_session(now)
        self.off_task.reset()
        self.rescue.start_session(now)
        self.shield.start_session(now)

    def end_session(self) -> None:
        now = self.clock()
        store.end_session(self.conn, now)
        self.task_set.end_session()
        self.off_task.reset()
        self.rescue.end_session()
        self.shield.end_session(now)

    def respond_rescue(self, response: str) -> list[dict]:
        now = self.clock()
        outcome = self.rescue.respond(now, response)
        store.log_rescue_event(self.conn, now, outcome.event)
        if outcome.snapshot is not None:
            self.task_set.allow_signature(outcome.snapshot)
        return [self.state_event(now)]

    def shield_off(self) -> list[dict]:
        now = self.clock()
        self.shield.manual_off(now)
        return self.shield.drain_events() + [self.state_event(now)]

    def pause(self, minutes: float) -> None:
        self.paused_until = self.clock() + minutes * 60
        self.off_task.reset()
        self.shield.pause(self.clock())

    def resume(self) -> None:
        self.paused_until = 0.0

    def is_paused(self, now: float) -> bool:
        return now < self.paused_until

    def paused_by(self, now: float) -> bool:
        """True when warnings should stay quiet: paused, or in a meeting and the setting says so."""
        if self.is_paused(now):
            return True
        return self.meeting and self.settings.all()["pause_in_meetings"]

    def set_meeting(self, on: bool) -> None:
        self.meeting = bool(on)

    def update_settings(self, changes: dict) -> dict:
        values = self.settings.update(changes)
        if isinstance(self.classifier, states.RuleClassifier):
            self.classifier.away_after_seconds = values["away_after_minutes"] * 60
        self.task_set.set_enabled(values["task_lock"])
        if not values["task_lock"]:
            self.off_task.reset()
            self.rescue.end_session()
        self.shield.settings_changed(self.clock())
        return values

    def shutdown(self) -> None:
        self.shield.shutdown(self.clock())

    def nudge_feedback(self, nudge_id: int, fair: bool) -> None:
        store.set_nudge_feedback(self.conn, nudge_id, fair)

    def delete_recent(self, minutes: float) -> int:
        cutoff = self.clock() - minutes * 60
        cur = self.conn.execute("DELETE FROM windows WHERE end >= ?", (cutoff,))
        self.conn.execute("DELETE FROM nudges WHERE ts >= ?", (cutoff,))
        self.conn.execute("DELETE FROM rescue_events WHERE ts >= ?", (cutoff,))
        self.conn.commit()
        return cur.rowcount

    def delete_all(self) -> int:
        cur = self.conn.execute("DELETE FROM windows")
        self.conn.execute("DELETE FROM nudges")
        self.conn.execute("DELETE FROM rescue_events")
        self.conn.execute("DELETE FROM sessions")
        self.conn.commit()
        return cur.rowcount

    def growl_counts(self, since: float, until: float) -> dict:
        """How many times Flam-E growled in a time range, and how many of those you called fair."""
        row = self.conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN feedback = 1 THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN feedback = 0 THEN 1 ELSE 0 END) FROM nudges WHERE ts >= ? AND ts < ?",
            (since, until),
        ).fetchone()
        return {"growls": row[0] or 0, "fair": row[1] or 0, "unfair": row[2] or 0}

    def export_csv(self, path: str, include_apps: bool = False) -> int:
        """Writes every window to a CSV file. App names are left blank unless include_apps is True."""
        rows = self.conn.execute(
            "SELECT start, end, app, app_switches, key_presses, key_interval_mean, key_interval_std, "
            "mouse_events, idle_seconds, scroll_events, app_category, site_category, "
            "EXISTS (SELECT 1 FROM nudges n WHERE n.ts >= w.start - ? AND n.ts < w.start), "
            "(SELECT feedback FROM nudges n WHERE n.ts >= w.start - ? AND n.ts < w.start "
            "  ORDER BY n.ts DESC LIMIT 1), "
            "(SELECT start FROM sessions s WHERE w.start >= s.start AND (s.end IS NULL OR w.start < s.end) LIMIT 1), "
            "(SELECT end FROM sessions s WHERE w.start >= s.start AND (s.end IS NULL OR w.start < s.end) LIMIT 1) "
            "FROM windows w ORDER BY start",
            (NUDGE_MEMORY, NUDGE_MEMORY),
        ).fetchall()
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["start", "end", "app", "app_switches", "key_presses", "key_interval_mean",
                             "key_interval_std", "mouse_events", "idle_seconds", "scroll_events",
                             "app_category", "site_category", "nudge_recent", "nudge_feedback",
                             "session_start", "session_end"])
            for row in rows:
                row = ["" if value is None else value for value in row]
                if not include_apps:
                    row[2] = ""
                writer.writerow(row)
        return len(rows)
