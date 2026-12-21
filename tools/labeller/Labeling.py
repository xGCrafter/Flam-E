"""Phase 5b labeling logic: no input, no clock, no OS. Everything is passed in, so it is testable."""

from __future__ import annotations

import csv
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Sequence

SLOT_SECONDS = 900.0
MIN_SCORE, MAX_SCORE = 1, 5

COLUMNS = [
    "participant", "slot", "start", "end", "app", "app_switches", "key_presses",
    "key_interval_mean", "key_interval_std", "mouse_events", "idle_seconds",
    "scroll_events", "app_category", "site_category", "nudge_recent", "nudge_feedback",
    "session_start", "session_end", "phone", "activity", "label",
]

PHONE_NO, PHONE_ONCE, PHONE_FEW = 0, 1, 2
ACTIVITIES = ["reading", "writing", "coding", "watching", "chatting", "browsing", "afk", "other"]
NUDGE_MEMORY = 600.0


def activity_label(name: str) -> str:
    """The text on the button."""
    return "AFK" if name == "afk" else name.capitalize()

_PARTICIPANT_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


@dataclass(frozen=True)
class Slot:
    start: float
    end: float


def slot_of(ts: float, every: float = SLOT_SECONDS) -> Slot:
    """The slot that contains ts."""
    start = (ts // every) * every
    return Slot(start, start + every)


def phone_question(minutes: int) -> str:
    """The phone question, worded with the real check-in interval (15 to 20 minutes)."""
    return "Did you pick up your phone in the past " + str(int(minutes)) + " minutes and get distracted?"


def format_span(slot: Slot) -> str:
    """'2:15 to 2:35 pm' (local time). Used in the check-in popup."""
    a = datetime.fromtimestamp(slot.start)
    b = datetime.fromtimestamp(slot.end)
    if a.strftime("%p") == b.strftime("%p"):
        return f"{a.hour % 12 or 12}:{a.minute:02d} to {b.hour % 12 or 12}:{b.minute:02d} {b.strftime('%p').lower()}"
    return (f"{a.hour % 12 or 12}:{a.minute:02d} {a.strftime('%p').lower()} to "
            f"{b.hour % 12 or 12}:{b.minute:02d} {b.strftime('%p').lower()}")


def _check_score(score: int | None) -> None:
    if score is not None and not (MIN_SCORE <= score <= MAX_SCORE):
        raise ValueError(f"score must be {MIN_SCORE}..{MAX_SCORE} or None, got {score!r}")


def apply_label(
    conn: sqlite3.Connection,
    slot: Slot,
    score: int | None,
    now: float,
    phone: int | None = None,
    activity: str | None = None,
) -> int:
    """Label every window that starts in the slot. score=None records a skip."""
    _check_score(score)
    if phone not in (None, PHONE_NO, PHONE_ONCE, PHONE_FEW):
        raise ValueError(f"phone must be 0, 1, 2 or None, got {phone!r}")
    if activity is not None and activity not in ACTIVITIES:
        raise ValueError(f"activity must be one of {ACTIVITIES} or None, got {activity!r}")
    conn.execute(
        "DELETE FROM label_log WHERE slot_start = ? AND slot_end = ?", (slot.start, slot.end)
    )
    cur = conn.execute(
        "UPDATE windows SET label = ?, phone = ?, activity = ? WHERE start >= ? AND start < ?",
        (score, phone, activity, slot.start, slot.end),
    )
    conn.execute(
        "INSERT INTO label_log (slot_start, slot_end, score, created) VALUES (?, ?, ?, ?)",
        (slot.start, slot.end, score, now),
    )
    conn.commit()
    return cur.rowcount


def undo_last(conn: sqlite3.Connection) -> Slot | None:
    """Clear the most recent answer or skip, so that slot is pending again."""
    row = conn.execute(
        "SELECT id, slot_start, slot_end FROM label_log ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    log_id, s, e = row
    conn.execute(
        "UPDATE windows SET label = NULL, phone = NULL, activity = NULL WHERE start >= ? AND start < ?", (s, e)
    )
    conn.execute("DELETE FROM label_log WHERE id = ?", (log_id,))
    conn.commit()
    return Slot(s, e)


def last_answer(conn: sqlite3.Connection):
    """The most recent answer as (slot, score, phone, activity), or None. score is None for a skip."""
    row = conn.execute(
        "SELECT slot_start, slot_end, score FROM label_log ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    s, e, score = row
    first = conn.execute(
        "SELECT phone, activity FROM windows WHERE start >= ? AND start < ? ORDER BY start LIMIT 1", (s, e)
    ).fetchone()
    phone, activity = first if first else (None, None)
    return Slot(s, e), score, phone, activity


def record_prompt(conn: sqlite3.Connection, shown: float, answered: float) -> None:
    if answered < shown:
        raise ValueError("answered must not be before shown")
    conn.execute("INSERT INTO prompts (shown, answered) VALUES (?, ?)", (shown, answered))
    conn.commit()


def slot_stats(conn: sqlite3.Connection, slot: Slot) -> tuple[int, float, float]:
    """(window count, seconds covered by windows, fraction of windows with any input)."""
    n, covered, active = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(end - start), 0), "
        "COALESCE(SUM(key_presses + mouse_events + scroll_events > 0), 0) "
        "FROM windows WHERE start >= ? AND start < ?",
        (slot.start, slot.end),
    ).fetchone()
    return n, float(covered), (active / n if n else 0.0)


def meeting_share(conn: sqlite3.Connection, slot: Slot) -> float:
    """Fraction of the slot's windows spent in a call app or a meeting website."""
    n, meeting = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(app_category = 'meeting' OR site_category = 'meeting'), 0) "
        "FROM windows WHERE start >= ? AND start < ?",
        (slot.start, slot.end),
    ).fetchone()
    return meeting / n if n else 0.0


def askable(conn: sqlite3.Connection, slot: Slot, done: list, min_active: float = 0.10,
            min_coverage: float = 0.5, max_meeting: float = 0.5) -> bool:
    """Is this finished slot worth a check-in? (not answered, recorded, someone was there, no call)"""
    if any(s < slot.end and e > slot.start for s, e in done):
        return False
    n, covered, active = slot_stats(conn, slot)
    if not n or covered < min_coverage * (slot.end - slot.start) or active < min_active:
        return False
    return meeting_share(conn, slot) < max_meeting


def pending_slots(
    conn: sqlite3.Connection,
    now: float,
    every: float = SLOT_SECONDS,
    min_active: float = 0.10,
    min_coverage: float = 0.5,
    max_meeting: float = 0.5,
    since: float | None = None,
    lookback: float = 36 * 3600.0,
) -> list[Slot]:
    """Finished slots that still need a label, newest first."""
    first = conn.execute("SELECT MIN(start) FROM windows WHERE start >= ?",
                         (now - lookback,)).fetchone()[0]
    if first is None:
        return []
    if since is not None:
        first = max(first, since)
        skip = max(0, int((first - since) // every))
        slot = Slot(since + skip * every, since + (skip + 1) * every)
    else:
        slot = slot_of(first, every)
    done = conn.execute("SELECT slot_start, slot_end FROM label_log WHERE slot_end > ?",
                        (first - every,)).fetchall()
    out: list[Slot] = []
    while slot.end <= now:
        if askable(conn, slot, done, min_active, min_coverage, max_meeting):
            out.append(slot)
        slot = Slot(slot.end, slot.end + every)
    out.reverse()
    return out


def delete_since(conn: sqlite3.Connection, cutoff: float) -> int:
    """Throws away everything recorded at or after `cutoff`: windows, warnings, pop-up times and the answers that covered them."""
    slots = conn.execute("SELECT slot_start, slot_end FROM label_log WHERE slot_end > ?",
                         (cutoff,)).fetchall()
    for slot_start, slot_end in slots:
        conn.execute("UPDATE windows SET label = NULL, phone = NULL, activity = NULL WHERE start >= ? AND start < ?",
                     (slot_start, slot_end))
    conn.execute("DELETE FROM label_log WHERE slot_end > ?", (cutoff,))
    deleted = conn.execute("DELETE FROM windows WHERE start >= ?", (cutoff,)).rowcount
    conn.execute("DELETE FROM nudges WHERE ts >= ?", (cutoff,))
    conn.execute("DELETE FROM prompts WHERE answered >= ?", (cutoff,))
    conn.commit()
    return deleted


def final_slot(conn: sqlite3.Connection, since: float, now: float, every: float,
               min_seconds: float = 300.0) -> Slot | None:
    """The unfinished last part of a session, to ask about when the person presses End session."""
    boundary = since + ((now - since) // every) * every
    if now - boundary < min_seconds:
        return None
    slot = Slot(boundary, now)
    done = conn.execute("SELECT slot_start, slot_end FROM label_log WHERE slot_end > ?",
                        (boundary,)).fetchall()
    return slot if askable(conn, slot, done) else None


def status(conn: sqlite3.Connection, now: float, every: float = SLOT_SECONDS,
           since: float = 0.0) -> dict:
    """Progress summary for `--status`. With `since`, only counts from that time on (this week)."""
    by_score = {s: 0 for s in range(MIN_SCORE, MAX_SCORE + 1)}
    for score, count in conn.execute(
        "SELECT score, COUNT(*) FROM label_log WHERE score IS NOT NULL AND created >= ? GROUP BY score",
        (since,),
    ):
        by_score[score] = count
    skipped = conn.execute("SELECT COUNT(*) FROM label_log WHERE score IS NULL AND created >= ?",
                           (since,)).fetchone()[0]
    labeled_windows, labeled_secs = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(end - start), 0) FROM windows WHERE label IS NOT NULL AND start >= ?",
        (since,),
    ).fetchone()
    total_windows = conn.execute("SELECT COUNT(*) FROM windows WHERE start >= ?", (since,)).fetchone()[0]
    return {
        "slots_labeled": sum(by_score.values()),
        "slots_skipped": skipped,
        "slots_pending": len(pending_slots(conn, now, every)),
        "by_score": by_score,
        "labeled_windows": labeled_windows,
        "labeled_hours": labeled_secs / 3600.0,
        "total_windows": total_windows,
    }


def export_rows(
    conn: sqlite3.Connection,
    participant: str,
    every: float = SLOT_SECONDS,
    keep_apps: bool = False,
    since: float | None = None,
) -> list[dict]:
    """Labeled windows as dicts keyed by COLUMNS, ready for CSV."""
    if not _PARTICIPANT_RE.match(participant):
        raise ValueError("participant must be 1-32 characters: letters, digits, _ or -")
    cur = conn.execute(
        "SELECT start, end, app, app_switches, key_presses, key_interval_mean, "
        "key_interval_std, mouse_events, idle_seconds, scroll_events, app_category, "
        "site_category, phone, activity, label, "
        "(SELECT slot_start FROM label_log l WHERE w.start >= l.slot_start AND w.start < l.slot_end), "
        "EXISTS (SELECT 1 FROM nudges n WHERE n.ts >= w.start - ? AND n.ts < w.start), "
        "(SELECT feedback FROM nudges n WHERE n.ts >= w.start - ? AND n.ts < w.start "
        "  ORDER BY n.ts DESC LIMIT 1), "
        "(SELECT start FROM sessions s WHERE w.start >= s.start AND (s.end IS NULL OR w.start < s.end) LIMIT 1), "
        "(SELECT end FROM sessions s WHERE w.start >= s.start AND (s.end IS NULL OR w.start < s.end) LIMIT 1) "
        "FROM windows w "
        "WHERE label IS NOT NULL AND start >= ? AND NOT EXISTS ("
        "  SELECT 1 FROM prompts p WHERE w.start < p.answered AND w.end > p.shown) "
        "ORDER BY start",
        (NUDGE_MEMORY, NUDGE_MEMORY, since or 0.0),
    )
    rows = []
    for (start, end, app, sw, keys, kmean, kstd, mouse, idle, scrolls, app_cat, site_cat,
         phone, activity, label, slot_start, nudge_recent, feedback, session_start, session_end) in cur:
        rows.append({
            "participant": participant,
            "slot": int(slot_start) if slot_start is not None else int(start // every),
            "start": start,
            "end": end,
            "app": (app or "") if keep_apps else "",
            "app_switches": sw,
            "key_presses": keys,
            "key_interval_mean": "" if kmean is None else kmean,
            "key_interval_std": "" if kstd is None else kstd,
            "mouse_events": mouse,
            "idle_seconds": idle,
            "scroll_events": scrolls,
            "app_category": app_cat or "",
            "site_category": site_cat or "",
            "nudge_recent": int(nudge_recent),
            "nudge_feedback": "" if feedback is None else feedback,
            "session_start": "" if session_start is None else session_start,
            "session_end": "" if session_end is None else session_end,
            "phone": "" if phone is None else phone,
            "activity": activity or "",
            "label": label,
        })
    return rows


def write_csv(path: str | Path, rows: Sequence[dict]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def merge_csvs(paths: Sequence[str | Path], out: str | Path) -> int:
    """Combine exports from several people into one CSV. Returns the row count."""
    merged: dict[tuple[str, str], dict] = {}
    for p in paths:
        with open(p, newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != COLUMNS:
                raise ValueError(f"{p}: columns do not match the export format")
            for row in reader:
                if not _PARTICIPANT_RE.match(row["participant"]):
                    raise ValueError(f"{p}: bad participant id {row['participant']!r}")
                if not row["label"].isdigit() or not (MIN_SCORE <= int(row["label"]) <= MAX_SCORE):
                    raise ValueError(f"{p}: label must be 1..5, got {row['label']!r}")
                merged[(row["participant"], row["start"])] = row
    rows = sorted(merged.values(), key=lambda r: (r["participant"], float(r["start"])))
    write_csv(out, rows)
    return len(rows)
