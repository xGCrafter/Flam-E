"""SQLite storage for window summaries. Local file only; never uploaded."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from focus.summary import WindowSummary

SCHEMA = """
CREATE TABLE IF NOT EXISTS windows (
    start REAL NOT NULL,
    end REAL NOT NULL,
    app TEXT,
    app_switches INTEGER NOT NULL,
    key_presses INTEGER NOT NULL,
    key_interval_mean REAL,
    key_interval_std REAL,
    mouse_events INTEGER NOT NULL,
    idle_seconds REAL NOT NULL,
    label INTEGER,  -- 1 to 5, filled in by the labeling step (Phase 5b); NULL until then
    scroll_events INTEGER NOT NULL DEFAULT 0,
    app_category TEXT,
    site_category TEXT,
    phone INTEGER,  -- 0 no, 1 once, 2 a few times; same value for the whole labeled slot
    activity TEXT,  -- what the person said they mostly did: reading, writing, coding...
    off_task INTEGER NOT NULL DEFAULT 0  -- rule-derived database flag; never exported as a label
);
CREATE INDEX IF NOT EXISTS windows_start ON windows(start);

-- Phase 5b. One row per answered or skipped time slot. score NULL means skipped.
CREATE TABLE IF NOT EXISTS label_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_start REAL NOT NULL,
    slot_end REAL NOT NULL,
    score INTEGER,
    created REAL NOT NULL
);
-- Times when the labeling prompt was open. Typing the answer shows up as key
-- presses and app switches, so exports drop windows that overlap these.
CREATE TABLE IF NOT EXISTS prompts (
    shown REAL NOT NULL,
    answered REAL NOT NULL
);
-- Every warning Flam-E gave. feedback: 1 = "fair", 0 = "I was working", NULL = no answer.
CREATE TABLE IF NOT EXISTS nudges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    kind TEXT NOT NULL,
    feedback INTEGER
);
-- Focus sessions: the person presses Start and End. end NULL means one is open now.
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start REAL NOT NULL,
    end REAL
);
-- Small settings: name, week start, check-in interval, switches.
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- Rescue offers and responses. Deliberately no titles, hosts or app names.
CREATE TABLE IF NOT EXISTS rescue_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    event TEXT NOT NULL
);
"""

# Columns added after the first version. Old database files get them when opened.
NEW_WINDOW_COLUMNS = {
    "label": "INTEGER",
    "scroll_events": "INTEGER NOT NULL DEFAULT 0",
    "app_category": "TEXT",
    "site_category": "TEXT",
    "phone": "INTEGER",
    "activity": "TEXT",
    "off_task": "INTEGER NOT NULL DEFAULT 0",
}


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: the logger thread and the menu thread each open their own
    # connection, but this keeps simple scripts from tripping over it.
    conn = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA secure_delete = ON")  # deleted rows are overwritten, not just unlinked
    try:
        conn.execute("PRAGMA journal_mode = WAL")  # the logger writes while the menu app reads
    except sqlite3.DatabaseError:
        pass  # some folders (network drives) do not allow it; the normal mode still works
    conn.executescript(SCHEMA)
    add_missing_columns(conn)
    return conn


def add_missing_columns(conn: sqlite3.Connection) -> None:
    have = [row[1] for row in conn.execute("PRAGMA table_info(windows)")]
    for name, kind in NEW_WINDOW_COLUMNS.items():
        if name not in have:
            conn.execute("ALTER TABLE windows ADD COLUMN " + name + " " + kind)
    conn.commit()


def insert(conn: sqlite3.Connection, row: WindowSummary) -> None:
    conn.execute(
        "INSERT INTO windows (start, end, app, app_switches, key_presses, "
        "key_interval_mean, key_interval_std, mouse_events, idle_seconds, "
        "scroll_events, app_category, site_category) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            row.start,
            row.end,
            row.app,
            row.app_switches,
            row.key_presses,
            row.key_interval_mean,
            row.key_interval_std,
            row.mouse_events,
            row.idle_seconds,
            row.scroll_events,
            row.app_category,
            row.site_category,
        ),
    )
    conn.commit()


def all_rows(conn: sqlite3.Connection) -> list[tuple]:
    return conn.execute("SELECT * FROM windows ORDER BY start").fetchall()


def set_off_task(conn: sqlite3.Connection, start: float, end: float) -> int:
    """Mark windows fully inside a qualified off-task episode. Database-only, never exported."""
    cur = conn.execute(
        "UPDATE windows SET off_task = 1 WHERE start >= ? AND end <= ?",
        (start, end),
    )
    conn.commit()
    return cur.rowcount


def recent_windows(conn: sqlite3.Connection, since: float) -> list[WindowSummary]:
    """Windows that started at or after `since`, oldest first."""
    rows = conn.execute(
        "SELECT start, end, app, app_switches, key_presses, key_interval_mean, "
        "key_interval_std, mouse_events, idle_seconds, scroll_events, app_category, "
        "site_category FROM windows WHERE start >= ? ORDER BY start",
        (since,),
    ).fetchall()
    return [WindowSummary(*r) for r in rows]


# ---- meta (settings) -------------------------------------------------------

def get_meta(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()


# ---- nudges ----------------------------------------------------------------

def log_nudge(conn: sqlite3.Connection, ts: float, kind: str) -> int:
    cur = conn.execute("INSERT INTO nudges (ts, kind) VALUES (?, ?)", (ts, kind))
    conn.commit()
    return int(cur.lastrowid)


def set_nudge_feedback(conn: sqlite3.Connection, nudge_id: int, fair: bool) -> None:
    conn.execute("UPDATE nudges SET feedback = ? WHERE id = ?", (1 if fair else 0, nudge_id))
    conn.commit()


def last_nudge_time(conn: sqlite3.Connection) -> float | None:
    return conn.execute("SELECT MAX(ts) FROM nudges").fetchone()[0]


# ---- rescue events ---------------------------------------------------------

def log_rescue_event(conn: sqlite3.Connection, ts: float, event: str) -> int:
    cur = conn.execute("INSERT INTO rescue_events (ts, event) VALUES (?, ?)", (ts, event))
    conn.commit()
    return int(cur.lastrowid)


# ---- sessions --------------------------------------------------------------

def open_session_start(conn: sqlite3.Connection) -> float | None:
    """Start time of the session that is open now, or None."""
    row = conn.execute("SELECT start FROM sessions WHERE end IS NULL ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else None


def start_session(conn: sqlite3.Connection, now: float) -> None:
    end_session(conn, now)  # never two open at once
    conn.execute("INSERT INTO sessions (start) VALUES (?)", (now,))
    conn.commit()


def end_session(conn: sqlite3.Connection, now: float) -> None:
    conn.execute("UPDATE sessions SET end = ? WHERE end IS NULL", (now,))
    conn.commit()


def last_input_time(conn: sqlite3.Connection, since: float) -> float | None:
    """End time of the newest window at or after `since` that had any key, mouse or scroll input."""
    return conn.execute(
        "SELECT MAX(end) FROM windows WHERE start >= ? AND key_presses + mouse_events + scroll_events > 0",
        (since,),
    ).fetchone()[0]
