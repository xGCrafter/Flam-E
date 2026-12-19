"""What the app does, with no screen code in it. Used by the Windows app."""

from __future__ import annotations

import datetime
import json
import sqlite3
import time
from typing import Callable

from focus import nudges, store

from tools.labeller import Labeling
from tools.labeller import Settings

TICK_SECONDS = 5

WELCOME = (
    "Flam-E watches how you use this computer for one week. When you press Start in its menu, "
    "it asks you a quick question every 15 to 20 minutes, and warns you if you drift.\n\n"
    "It saves: when you type, click or scroll (never what you type), which program is in front, "
    "and one category word for a website, like \"social\" or \"work\".\n\n"
    "To pick that word, Flam-E looks at the browser's address or tab title for a moment on "
    "your computer, then throws it away. The address and title are never saved or sent. "
    "It never saves what you type, your screen or your messages.\n\n"
    "After 7 days it stops by itself and saves one file to your Desktop. You send that file "
    "to the person who gave you this app. You can pause or quit any time."
)

WHAT_IS_RECORDED = (
    "Saved, in 5 second pieces:\n"
    "- how many keys you pressed and how fast (not which keys)\n"
    "- how many clicks, mouse moves and scrolls\n"
    "- the name of the front program (blanked in the file you send)\n"
    "- one category word for the front website: work, chat, social, video, email, meeting or web\n"
    "- your check-in answers\n\n"
    "Looked at for a moment, then thrown away: the browser's address or tab title, only to pick "
    "the category word.\n\n"
    "Never saved: what you type, your screen, page titles, web addresses, your messages.\n\n"
    "Everything stays on this computer until you send the file yourself.\n\n"
    "While a check-in card is open, Flam-E also listens for the shortcut Ctrl+Option+1 to 5 "
    "(Ctrl+Alt on Windows) so you can answer from the keyboard. It ignores every other key "
    "and stores nothing from it."
)

START_HINT = (
    "To begin, open Flam-E's menu and choose Start focus session when you sit down to study or "
    "work. Choose End session when you take a break. Flam-E only asks questions and gives "
    "warnings during a session. A session also ends by itself after 15 minutes with no typing "
    "or mouse use."
)

PERMISSION_HELP = (
    "Allow Flam-E to see keyboard and mouse use in your computer's privacy settings, "
    "then quit and open Flam-E again."
)

MOOD_NAMES = {
    nudges.FOCUSED: "Focused",
    nudges.LOCKED_IN: "Locked in",
    nudges.DRIFTING: "Drifting",
    nudges.GRUMPY: "Grumpy",
    nudges.PAUSED: "Paused",
}


IDLE_END_SECONDS = 15 * 60
STUCK_PANEL_SECONDS = 150
START_OFFER_AFTER_END = 30 * 60
START_OFFER_GAP = 60 * 60
START_OFFER_GAP_NOT_NOW = 90 * 60
WARN_RETRY_SECONDS = 60
BLIND_ROWS = 30
IDLE_HARD_END_SECONDS = 60 * 60
LEFTOVER_KEEP_SECONDS = 24 * 3600
FINAL_CHECK_IN_MIN = 300
SELF_TEST_SECONDS = 25
DELETE_MINUTES = 30
RECAP_MIN_CHECK_INS = 3
RETRY_SECONDS = 300
LOGGER_RESTART_SECONDS = 60


class Controller:
    def __init__(self, conn, ui, clock: Callable[[], float] = time.time,
                 start_logger: Callable[[], object] | None = None, autostart=None,
                 hotkeys=None) -> None:
        """start_logger makes and starts a new LoggerThread (object with is_alive() and .error)."""
        self.conn = conn
        self.ui = ui
        self.clock = clock
        self.start_logger = start_logger
        self.autostart = autostart
        self.hotkeys = hotkeys
        self.checkin_open = False
        self.test_started: float | None = None
        self.last_test = ""
        self.recap_pending = False
        self.recap_slot: float | None = None
        self.idle_floor = 0.0
        self.idle_confirmed: float | None = None
        self.start_offer_after = 0.0
        self.warn_retry_at = 0.0
        self.idle_end_seconds = IDLE_END_SECONDS
        self.blind = False
        self.blind_told_for: float | None = None
        self.logger = None
        self.logger_restarted = 0.0
        self.shown_logger_error: str | None = None
        self.settings = Settings.Settings(conn)

        self.mood = nudges.FOCUSED
        self.grumpy_until = 0.0
        self.seen_slots: set[float] = set()
        self.panel_open = False
        self.panel_opened_at = 0.0
        self.export_retry_at = 0.0
        self.refresh_switches()

    def first_run(self) -> bool:
        """Returns False if the person said no (the app should quit)."""
        if not self.settings.is_set_up():
            agreed = self.ui.alert("Welcome to Flam-E", WELCOME, "I agree", "No thanks")
            if not agreed:
                return False
            name = self.ui.ask_text(
                "What should we call you? A nickname is fine. It goes in your file.", "Flam-E",
                "Start my week")
            self.settings.set_name(name)
            self.settings.start_week(self.clock())
            self.begin_logging()
            self.offer_autostart()
            self.ui.alert("Flam-E", START_HINT, "OK", None)
            if self.ui.alert("Check that it works",
                             "Do a 25 second check now that Flam-E can see your keyboard and mouse? "
                             "It is worth doing once, so you do not find out a week later.",
                             "Check now", "Later"):
                self.start_self_test(ask=False)
        if self.logger is None:
            self.begin_logging()
        return True

    def begin_logging(self) -> None:
        if self.start_logger is not None:
            self.logger = self.start_logger()
            self.logger_restarted = self.clock()

    def stop_logging(self) -> None:
        if self.logger is not None:
            self.logger.stop()
            self.logger = None
            self.start_logger = None

    def watch_logger(self, now: float) -> None:
        """If the recording thread died (no permission, database trouble), say so and try again."""
        if self.logger is None or self.logger.is_alive():
            return
        error = self.logger.error or "the recorder stopped"
        if error != self.shown_logger_error:
            self.shown_logger_error = error
            self.ui.alert(
                "Flam-E is not recording",
                "Flam-E could not read your keyboard and mouse, so nothing is being saved.\n\n"
                + PERMISSION_HELP + "\n\nWhat went wrong: " + error, "OK", None)
        if self.start_logger is not None and now - self.logger_restarted >= LOGGER_RESTART_SECONDS:
            self.begin_logging()

    def tick(self) -> None:
        now = self.clock()
        self.watch_logger(now)
        self.check_week_end(now)
        if self.panel_open and now - self.panel_opened_at > STUCK_PANEL_SECONDS:
            self.panel_open = False
            self.checkin_open = False
            self.recap_pending = False
            self.stop_hotkeys()
        self.check_self_test(now)
        self.check_blind(now)
        self.end_session_if_idle(now)

        windows = store.recent_windows(self.conn, now - 3 * 3600)
        in_session = self.settings.session_active()
        if not self.settings.recording(now) or self.settings.in_meeting() or not in_session:
            mood = nudges.PAUSED
        else:
            mood = nudges.current_mood(windows, now, self.grumpy_until)
        self.show_mood(mood, windows, now)

        if not in_session:
            self.maybe_offer_session(windows, now)
            return
        if self.panel_open or not self.settings.may_interrupt(now):
            return
        if nudges.in_call(windows, now):
            return
        if self.settings.warnings_on() and self.maybe_warn(windows, now):
            return
        self.maybe_check_in(now)

    def show_mood(self, mood: str, windows, now: float) -> None:
        if mood != self.mood:
            self.mood = mood
            self.ui.set_mood(mood)
        answered = self.conn.execute(
            "SELECT COUNT(*) FROM label_log WHERE score IS NOT NULL AND created >= ?",
            (self.settings.week_start() or 0.0,)).fetchone()[0]
        day = self.settings.day_number(now)
        started = self.settings.session_start()
        if self.settings.week_over(now):
            status = "Week finished"
        elif self.blind:
            status = "Can't see your keyboard or mouse"
        elif started is None:
            status = "On a break"
        else:
            status = MOOD_NAMES[mood]
        session = ("This session: " + str(int((now - started) // 60)) + " min"
                   if started is not None else "No session running")
        self.ui.set_texts(
            status, session,
            "Day " + str(day) + " of 7, " + str(answered) + " check-ins answered ("
            + str(self.day_stats(now)["check_ins"]) + " today)")

    def start_session(self) -> None:
        self.settings.start_session(self.clock())
        self.refresh_switches()

    def end_session(self) -> None:
        now = self.clock()
        newest = self.finish_session(now)
        self.start_offer_after = max(self.start_offer_after, now + START_OFFER_AFTER_END)
        if newest is not None and not self.panel_open:
            if self.open_check_in(newest, recap=True):
                return
        self.maybe_recap()

    def finish_session(self, end_time: float):
        """Ends the session and remembers the slots nobody answered yet. Returns the newest one."""
        started = self.settings.session_start()
        self.settings.end_session(end_time)
        self.refresh_switches()
        if started is None:
            return None
        every = self.every_seconds()
        slots = Labeling.pending_slots(self.conn, end_time, every, since=started)
        tail = Labeling.final_slot(self.conn, started, end_time, every, FINAL_CHECK_IN_MIN)
        if tail is not None:
            slots.insert(0, tail)
        self.save_leftover(slots + self.leftover(end_time))
        left = self.leftover(end_time)
        return left[0] if left else None

    def leftover(self, now: float):
        """Slots from ended sessions that still need an answer, newest first. They last a day."""
        try:
            saved = json.loads(store.get_meta(self.conn, "leftover_slots") or "[]")
        except ValueError:
            return []
        done = self.conn.execute("SELECT slot_start, slot_end FROM label_log").fetchall()
        out = []
        for start, end in saved:
            slot = Labeling.Slot(float(start), float(end))
            if now - slot.end > LEFTOVER_KEEP_SECONDS or slot.start in [s.start for s in out]:
                continue
            if Labeling.askable(self.conn, slot, done):
                out.append(slot)
        out.sort(key=lambda s: s.start, reverse=True)
        return out

    def save_leftover(self, slots) -> None:
        unique = {slot.start: slot for slot in slots}
        store.set_meta(self.conn, "leftover_slots",
                       json.dumps([[s.start, s.end] for s in unique.values()]))

    def maybe_offer_session(self, windows, now: float) -> None:
        """If you are clearly working but never pressed Start, ask once in a while."""
        if (self.panel_open or now < self.start_offer_after or not self.settings.recording(now)
                or self.settings.in_meeting()):
            return
        recent = nudges.last_seconds(windows, now, 180)
        if not nudges.covers(recent, 180):
            return
        busy = sum(1 for w in recent if w.key_presses + w.mouse_events + w.scroll_events > 0)
        if busy < 0.6 * len(recent) or sum(w.key_presses for w in recent) < 30:
            return
        self.start_offer_after = now + START_OFFER_GAP
        if self.ui.alert("Start a focus session?",
                         "It looks like you're working. Flam-E only asks questions during a "
                         "focus session. Start one now?", "Start session", "Not now"):
            self.settings.start_session(self.clock())
            self.refresh_switches()
        else:
            self.start_offer_after = now + START_OFFER_GAP_NOT_NOW

    def toggle_session(self) -> None:
        if self.settings.session_active():
            self.end_session()
        else:
            self.start_session()

    def check_blind(self, now: float) -> None:
        """No keyboard or mouse events at all since the session began means the recorder is blind (missing permission), not that the person did nothing."""
        started = self.settings.session_start()
        if started is None or not self.settings.recording(now) or self.settings.in_meeting():
            self.blind = False
            return
        self.blind = (self.rows_since(started) >= BLIND_ROWS
                      and store.last_input_time(self.conn, started) is None)
        if self.blind and self.blind_told_for != started:
            self.blind_told_for = started
            self.ui.alert("Flam-E cannot see your keyboard or mouse",
                          "Flam-E has not seen any typing or mouse use since you started this session. "
                          "If you have been using the computer, a permission is missing, so nothing "
                          "useful is being recorded.\n\n" + PERMISSION_HELP, "OK", None)

    def rows_since(self, since: float) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM windows WHERE start >= ?", (since,)).fetchone()[0]

    def end_session_if_idle(self, now: float) -> None:
        """Quiet for 15 minutes: ask once. Reading counts as quiet, so 'still here' waits up to an hour."""
        started = self.settings.session_start()
        if started is None or self.blind:
            return
        if not self.settings.recording(now) or self.settings.in_meeting():
            self.idle_floor = now
            return
        last = max(store.last_input_time(self.conn, started) or started, self.idle_floor)
        quiet = now - last
        if self.idle_confirmed == last:
            if quiet >= IDLE_HARD_END_SECONDS:
                self.finish_session(last)
                self.ui.alert("Your session ended",
                              "Flam-E ended your session because it saw no typing or mouse use for an "
                              "hour. Press Start focus session when you are back.", "OK", None)
            return
        if quiet < self.idle_end_seconds:
            return
        self.idle_confirmed = last
        still_here = self.ui.alert(
            "Still working?",
            "Flam-E has not seen typing or mouse use for 15 minutes. Are you reading or "
            "watching something? Keep the session going, or end it now.",
            "I'm still here", "End session")
        if not still_here:
            self.finish_session(last)
            self.start_offer_after = max(self.start_offer_after, now + START_OFFER_AFTER_END)

    def open_panel(self, show) -> bool:
        """Runs show() and keeps the 'a pop-up is open' flag honest if it fails."""
        self.panel_open = True
        self.panel_opened_at = self.clock()
        try:
            show()
        except Exception:
            self.panel_open = False
            return False
        return True

    def maybe_warn(self, windows, now: float) -> bool:
        if now < self.warn_retry_at:
            return False
        nudge = nudges.check_nudge(windows, now, store.last_nudge_time(self.conn))
        if nudge is None:
            return False
        holder = {}

        shown = self.open_panel(lambda: self.ui.show_warning(
            nudge.message, lambda answer: self.warning_answered(holder.get("id"), answer)))
        if not shown:
            self.warn_retry_at = now + WARN_RETRY_SECONDS
            return False
        holder["id"] = store.log_nudge(self.conn, now, nudge.kind)
        self.grumpy_until = now + nudges.GRUMPY_SECONDS
        return True

    def warning_answered(self, nudge_id: int, answer) -> None:
        try:
            if answer is None or nudge_id is None:
                return
            store.set_nudge_feedback(self.conn, nudge_id, fair=answer)
            if answer is False:
                self.grumpy_until = 0.0
        finally:
            self.panel_open = False

    def every_seconds(self) -> float:
        return self.settings.interval_minutes() * 60.0

    def session_pending(self, now: float):
        started = self.settings.session_start()
        if started is None:
            return []
        return Labeling.pending_slots(self.conn, now, self.every_seconds(), since=started)

    def pending(self, now: float):
        """Slots of this session plus slots left over from sessions that ended, newest first."""
        slots = {slot.start: slot for slot in self.session_pending(now) + self.leftover(now)}
        return sorted(slots.values(), key=lambda s: s.start, reverse=True)

    def maybe_check_in(self, now: float) -> None:
        pending = self.session_pending(now)
        if not pending or pending[0].start in self.seen_slots:
            return
        for slot in pending:
            self.seen_slots.add(slot.start)
        self.open_check_in(pending[0])

    def open_check_in(self, slot, recap: bool = False) -> bool:
        shown = self.clock()
        minutes = self.settings.interval_minutes()
        last = store.get_meta(self.conn, "last_activity") or None
        opened = self.open_panel(lambda: self.ui.show_checkin(
            Labeling.format_span(slot),
            lambda kind, score, phone, activity=None: self.check_in_done(
                slot, shown, kind, score, phone, activity),
            minutes, last))
        if opened:
            self.checkin_open = True
            self.recap_pending = recap
            self.recap_slot = slot.start if recap else None
            self.start_hotkeys()
        else:
            self.recap_pending = False
        return opened

    def check_in_done(self, slot, shown: float, kind: str, score, phone, activity=None) -> None:
        now = self.clock()
        try:
            if kind == "saved":
                Labeling.apply_label(self.conn, slot, score, now, phone=phone, activity=activity)
                if activity in Labeling.ACTIVITIES:
                    store.set_meta(self.conn, "last_activity", activity)
            elif kind == "skipped":
                Labeling.apply_label(self.conn, slot, None, now)
            if kind in ("saved", "skipped"):
                Labeling.record_prompt(self.conn, shown, max(shown, now))
        finally:
            self.panel_open = False
            self.checkin_open = False
            self.stop_hotkeys()
        if self.recap_pending and slot.start == self.recap_slot:
            self.recap_pending = False
            self.recap_slot = None
            self.maybe_recap()

    def answer_missed(self) -> None:
        if self.panel_open:
            return
        pending = self.pending(self.clock())
        if not pending:
            self.ui.alert("Flam-E", "Nothing is waiting for an answer.", "OK", None)
            return
        self.open_check_in(pending[0])

    def refresh_switches(self) -> None:
        self.ui.set_switches(
            self.settings.warnings_on(),
            self.settings.in_meeting(),
            self.settings.is_paused(self.clock()),
            self.settings.interval_minutes(),
            self.settings.session_active(),
            self.autostart_on(),
        )

    def toggle_warnings(self) -> None:
        self.settings.set_warnings(not self.settings.warnings_on())
        self.refresh_switches()

    def toggle_meeting(self) -> None:
        now = self.clock()
        if self.settings.in_meeting():
            self.settings.set_meeting(False)
            since = float(store.get_meta(self.conn, "meeting_since") or now)
            self.skip_meeting_slots(since, now)
        else:
            self.settings.set_meeting(True)
            store.set_meta(self.conn, "meeting_since", str(now))
        self.refresh_switches()

    def skip_meeting_slots(self, since: float, now: float) -> None:
        """After a meeting, do not ask how focused you were during it."""
        for slot in self.pending(now):
            if slot.end > since:
                Labeling.apply_label(self.conn, slot, None, now)

    def toggle_pause(self) -> None:
        now = self.clock()
        if self.settings.is_paused(now):
            self.settings.resume()
        else:
            self.settings.pause_for(now, 3600)
        self.refresh_switches()

    def pick_interval(self, minutes: int) -> None:
        self.settings.set_interval_minutes(minutes)
        self.refresh_switches()

    def custom_interval(self) -> None:
        low, high = Settings.LOWEST_CUSTOM, Settings.HIGHEST_CUSTOM
        text = self.ui.ask_text(
            "How many minutes between check-ins? Type a number from " + str(low) + " to " + str(high) + ".",
            "Flam-E", "Save")
        if not text or not text.strip():
            return
        try:
            minutes = int(text.strip())
        except ValueError:
            minutes = 0
        if not low <= minutes <= high:
            self.ui.alert("Flam-E", "Please type a whole number from " + str(low) + " to " + str(high) + ".",
                          "OK", None)
            return
        self.pick_interval(minutes)

    def show_recorded(self) -> None:
        self.ui.alert("What Flam-E records", WHAT_IS_RECORDED, "OK", None)

    def start_new_week(self) -> None:
        now = self.clock()
        if not self.ui.alert(
                "Start a new week?",
                "This starts another 7 days. Data from before now stays on this computer but is "
                "left out of the next file. Make sure you already sent your last file.",
                "Start new week", "Cancel"):
            return
        self.settings.end_session(now)
        self.settings.new_week(now)
        self.seen_slots.clear()
        self.refresh_switches()

    def start_hotkeys(self) -> None:
        if self.hotkeys is None:
            return
        try:
            self.hotkeys.start()
        except Exception:
            pass

    def stop_hotkeys(self) -> None:
        if self.hotkeys is not None:
            self.hotkeys.stop()

    def poll_hotkeys(self) -> None:
        """Called a few times a second by the screen part."""
        if self.hotkeys is None or not self.checkin_open:
            return
        choice = self.hotkeys.take()
        if choice is not None:
            self.ui.answer_checkin(choice)

    def start_self_test(self, ask: bool = True) -> None:
        if self.test_started is not None:
            return
        if ask and not self.ui.alert(
                "Check that it works",
                "Click OK, then for about 25 seconds: type a few words anywhere, move the mouse, "
                "scroll, and open your web browser. Flam-E will tell you what it could see.",
                "OK", "Cancel"):
            return
        if not ask:
            self.ui.alert("Check that it works",
                          "Click OK, then for about 25 seconds: type a few words anywhere, move the "
                          "mouse, scroll, and open your web browser.", "OK", None)
        self.test_started = self.clock()

    def check_self_test(self, now: float) -> None:
        if self.test_started is None or now - self.test_started < SELF_TEST_SECONDS + 6:
            return
        started, self.test_started = self.test_started, None
        keys, mouse, scrolls, count, sites = self.conn.execute(
            "SELECT COALESCE(SUM(key_presses), 0), COALESCE(SUM(mouse_events), 0), "
            "COALESCE(SUM(scroll_events), 0), COUNT(*), COALESCE(SUM(site_category IS NOT NULL), 0) "
            "FROM windows WHERE start >= ?", (started,)).fetchone()
        lines = []
        if count == 0:
            lines.append("X Flam-E is not recording at all."
                         + ((" Problem: " + str(self.logger.error)) if self.logger and self.logger.error else ""))
        else:
            lines.append(("OK" if keys else "X") + " Typing: "
                         + ("seen (" + str(keys) + " key presses, never which keys)" if keys else "not seen"))
            lines.append(("OK" if mouse + scrolls else "X") + " Mouse and scrolling: "
                         + ("seen" if mouse + scrolls else "not seen"))
            lines.append(("OK" if sites else "-") + " Website category: "
                         + ("seen" if sites else "not seen (only matters for website warnings; if you "
                            "opened a browser, allow Flam-E to control it when your computer asks)"))
        failed = count == 0 or not keys or not (mouse + scrolls)
        text = "\n".join(lines)
        if failed:
            text += "\n\n" + PERMISSION_HELP
        else:
            text += "\n\nAll good. Flam-E can see how you work."
        self.last_test = text
        self.ui.alert("Check result", text, "OK", None)

    def delete_recent(self) -> None:
        now = self.clock()
        if not self.ui.alert(
                "Delete the last " + str(DELETE_MINUTES) + " minutes?",
                "This permanently deletes everything Flam-E recorded in the last " + str(DELETE_MINUTES)
                + " minutes, including any check-in answers that covered it. It cannot be undone.",
                "Delete", "Cancel"):
            return
        try:
            deleted = Labeling.delete_since(self.conn, now - DELETE_MINUTES * 60)
        except sqlite3.Error as error:
            self.ui.alert("Flam-E", "Could not delete: " + str(error), "OK", None)
            return
        self.seen_slots.clear()
        self.ui.alert("Flam-E", "Deleted the last " + str(DELETE_MINUTES) + " minutes ("
                      + str(deleted) + " pieces of 5 seconds).", "OK", None)

    def day_stats(self, now: float) -> dict:
        midnight = datetime.datetime.fromtimestamp(now).replace(
            hour=0, minute=0, second=0, microsecond=0).timestamp()
        sessions, seconds = 0, 0.0
        for start, end in self.conn.execute(
                "SELECT start, end FROM sessions WHERE COALESCE(end, ?) > ?", (now, midnight)):
            sessions += 1
            seconds += max(0.0, (end if end is not None else now) - max(start, midnight))
        check_ins = self.conn.execute(
            "SELECT COUNT(*) FROM label_log WHERE score IS NOT NULL AND created >= ?",
            (midnight,)).fetchone()[0]
        return {"sessions": sessions, "minutes": int(seconds // 60), "check_ins": check_ins,
                "day_key": datetime.date.fromtimestamp(midnight).isoformat()}

    def maybe_recap(self) -> None:
        """Once a day, after you end a session, a short thank-you with the day's numbers."""
        now = self.clock()
        stats = self.day_stats(now)
        if stats["check_ins"] < RECAP_MIN_CHECK_INS or store.get_meta(self.conn, "recap_day") == stats["day_key"]:
            return
        store.set_meta(self.conn, "recap_day", stats["day_key"])
        hours, minutes = divmod(stats["minutes"], 60)
        total = self.conn.execute(
            "SELECT COUNT(*) FROM label_log WHERE score IS NOT NULL AND created >= ?",
            (self.settings.week_start() or 0.0,)).fetchone()[0]
        self.ui.alert(
            "Today with Flam-E",
            "Today: " + str(stats["sessions"]) + " session" + ("" if stats["sessions"] == 1 else "s")
            + ", " + (str(hours) + " h " if hours else "") + str(minutes) + " min in sessions, "
            + str(stats["check_ins"]) + " check-ins answered.\n\nDay " + str(self.settings.day_number(now))
            + " of 7, " + str(total) + " check-ins so far this week. Thank you.", "OK", None)

    def autostart_on(self) -> bool:
        try:
            return bool(self.autostart and self.autostart.available() and self.autostart.enabled())
        except Exception:
            return False

    def offer_autostart(self) -> None:
        if self.autostart is None or not self.autostart.available():
            return
        if self.ui.alert("Open Flam-E at login?",
                         "If Flam-E is not running, nothing is recorded. Open it automatically "
                         "when you log in? You can change this in the menu.", "Yes, open at login", "No"):
            self.set_autostart(True)

    def set_autostart(self, on: bool) -> None:
        try:
            self.autostart.set(on)
        except Exception as error:
            self.ui.alert("Flam-E", "Could not change the setting: " + str(error), "OK", None)
        self.refresh_switches()

    def toggle_autostart(self) -> None:
        if self.autostart is None or not self.autostart.available():
            self.ui.alert("Flam-E", "Open at login only works in the packaged app, not when "
                          "Flam-E is run from source.", "OK", None)
            return
        self.set_autostart(not self.autostart_on())

    def export_file(self):
        name = self.settings.name() or "friend"
        rows = Labeling.export_rows(self.conn, name, self.every_seconds(), keep_apps=False,
                                    since=self.settings.week_start())
        path = Settings.export_path(name)
        Labeling.write_csv(path, rows)
        return path

    def save_now(self) -> None:
        try:
            path = self.export_file()
        except (OSError, ValueError, sqlite3.Error) as error:
            self.ui.alert("Flam-E", "Could not save the file: " + str(error), "OK", None)
            return
        self.show_file(path, "Saved a copy of your data so far.")

    def check_week_end(self, now: float) -> None:
        if not self.settings.week_over(now):
            return
        if self.settings.session_active():
            self.settings.end_session(now)
            self.refresh_switches()
        if store.get_meta(self.conn, "exported") == "1" or now < self.export_retry_at:
            return
        try:
            path = self.export_file()
        except (OSError, ValueError, sqlite3.Error) as error:
            self.export_retry_at = now + RETRY_SECONDS
            self.ui.alert("Flam-E", "Your week is done, but the file could not be saved: "
                          + str(error) + "\nFlam-E will try again in a few minutes.", "OK", None)
            return
        store.set_meta(self.conn, "exported", "1")
        self.show_file(path, "Your week is done. Thank you. Flam-E has stopped recording.")

    def show_file(self, path, first_line: str) -> None:
        message = (first_line + "\n\nYour file is on your Desktop:\n" + str(path) +
                   "\n\nSend it on WhatsApp to the person who gave you this app.")
        if self.ui.alert("Flam-E", message, "Show in folder", "Close"):
            self.ui.reveal(path)
