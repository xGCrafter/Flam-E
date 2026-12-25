"""Read-only review of shadow-mode rescue events.

Shows when rescue would have offered help during focus sessions, how far apart the offers
were, whether the two-offer cap was reached, and the safe context around each offer.
It opens the database read-only and never writes or changes anything.

Run it with: python -m app.service.shadow_review --days 3
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sqlite3
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from app.service import classifier as states
from focus.summary import WindowSummary

MAX_OFFERS = 2
CONTEXT_SECONDS = 300.0
CLASSIFIER_LOOKBACK = 900.0


def default_db_path() -> Path:
    """The same per-user database the Electron app uses."""
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Flam-E" / "focus.sqlite"
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
        return base / "Flam-E" / "focus.sqlite"
    base = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
    return base / "Flam-E" / "focus.sqlite"


def open_readonly(path: str | Path) -> sqlite3.Connection:
    target = Path(path).expanduser().resolve()
    if not target.exists():
        raise FileNotFoundError(str(target))
    conn = sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)
    conn.execute("PRAGMA query_only = ON")
    return conn


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


def shadow_mode_enabled(conn: sqlite3.Connection) -> bool:
    if not _has_table(conn, "meta"):
        return True
    row = conn.execute("SELECT value FROM meta WHERE key = 'app_settings'").fetchone()
    if not row:
        return True
    try:
        values = json.loads(row[0])
    except (TypeError, ValueError):
        return True
    if not isinstance(values, dict):
        return True
    return values.get("shadow_mode", True) is not False


@dataclass(frozen=True)
class OfferContext:
    ts: float
    gap: float
    state: str | None
    app: str | None
    app_category: str | None
    site_category: str | None


@dataclass
class SessionReview:
    id: int
    start: float
    end: float
    open: bool
    duration: float
    offers: list[OfferContext] = field(default_factory=list)

    @property
    def cap_reached(self) -> bool:
        return len(self.offers) >= MAX_OFFERS


@dataclass
class Report:
    since: float
    until: float
    shadow_mode: bool
    sessions: list[SessionReview]
    total_would_offer: int
    unattributed_would_offer: int
    non_shadow_events: int
    focused_hours: float
    per_hour: float | None
    session_counts: dict[int, int]
    median_gap: float | None
    daily: list[dict]
    warnings: list[str]


def _top(values) -> str | None:
    counts: dict[str, int] = {}
    for value in values:
        if value:
            counts[value] = counts.get(value, 0) + 1
    if not counts:
        return None
    return max(counts.items(), key=lambda item: item[1])[0]


def _context(conn: sqlite3.Connection, ts: float, classifier) -> tuple[str | None, str | None, str | None, str | None]:
    """Estimated state and main app/category in the five minutes before an offer."""
    if not _has_table(conn, "windows"):
        return None, None, None, None
    rows = conn.execute(
        "SELECT start, end, app, app_switches, key_presses, key_interval_mean, "
        "key_interval_std, mouse_events, idle_seconds, scroll_events, app_category, "
        "site_category FROM windows WHERE start >= ? AND start <= ? ORDER BY start",
        (ts - CLASSIFIER_LOOKBACK, ts),
    ).fetchall()
    windows = [WindowSummary(*row) for row in rows]
    state = classifier.classify(windows, ts) if windows else None
    recent = [w for w in windows if w.end > ts - CONTEXT_SECONDS]
    return (
        state,
        _top(w.app for w in recent),
        _top(w.app_category for w in recent),
        _top(w.site_category for w in recent),
    )


def build_report(conn: sqlite3.Connection, since: float, until: float, classifier=None) -> Report:
    classifier = classifier or states.RuleClassifier()
    shadow = shadow_mode_enabled(conn)
    warnings: list[str] = []
    if not shadow:
        warnings.append(
            "Shadow mode is currently off in the app settings; rescue_events in this window "
            "may be live offers and responses, not only would-be offers."
        )

    sessions: list[SessionReview] = []
    if _has_table(conn, "sessions"):
        rows = conn.execute(
            "SELECT id, start, end FROM sessions WHERE start >= ? AND start < ? ORDER BY start, id",
            (since, until),
        ).fetchall()
        for row in rows:
            session_id, start, end = row[0], row[1], row[2]
            is_open = end is None
            effective_end = until if is_open else min(end, until)
            sessions.append(SessionReview(
                id=int(session_id), start=float(start), end=float(effective_end),
                open=is_open, duration=max(0.0, effective_end - start),
            ))

    events: list[tuple[float, str]] = []
    if _has_table(conn, "rescue_events"):
        events = [
            (float(row[0]), str(row[1]))
            for row in conn.execute(
                "SELECT ts, event FROM rescue_events WHERE ts >= ? AND ts < ? ORDER BY ts, id",
                (since, until),
            ).fetchall()
        ]

    non_shadow_events = sum(1 for _ts, event in events if event != "would_offer")
    if non_shadow_events:
        warnings.append(
            f"Found {non_shadow_events} non-shadow rescue event(s) in this window; "
            "the app may have been in live rescue mode for part of it."
        )

    unattributed = 0
    previous_offer_ts: dict[int, float] = {}
    for ts, event in events:
        if event != "would_offer":
            continue
        owner: SessionReview | None = None
        for session in sessions:  # oldest first; the last match is the current session
            if session.start <= ts <= session.end:
                owner = session
        if owner is None:
            unattributed += 1
            continue
        gap = ts - previous_offer_ts.get(owner.id, owner.start)
        previous_offer_ts[owner.id] = ts
        state, app, app_category, site_category = _context(conn, ts, classifier)
        owner.offers.append(OfferContext(
            ts=ts, gap=gap, state=state, app=app,
            app_category=app_category, site_category=site_category,
        ))

    total_would_offer = sum(len(session.offers) for session in sessions) + unattributed
    focused_hours = sum(session.duration for session in sessions) / 3600.0
    per_hour = total_would_offer / focused_hours if focused_hours > 0 else None
    session_counts = {0: 0, 1: 0, 2: 0}
    for session in sessions:
        session_counts[min(len(session.offers), MAX_OFFERS)] += 1
    gaps = [offer.gap for session in sessions for offer in session.offers]
    median_gap = statistics.median(gaps) if gaps else None

    daily: dict[str, dict] = {}
    for session in sessions:
        day = datetime.date.fromtimestamp(session.start).isoformat()
        bucket = daily.setdefault(day, {"sessions": 0, "offers": 0, "seconds": 0.0})
        bucket["sessions"] += 1
        bucket["offers"] += len(session.offers)
        bucket["seconds"] += session.duration
    daily_rows = []
    for day in sorted(daily):
        bucket = daily[day]
        hours = bucket["seconds"] / 3600.0
        daily_rows.append({
            "date": day,
            "sessions": bucket["sessions"],
            "offers": bucket["offers"],
            "focused_hours": hours,
            "per_hour": bucket["offers"] / hours if hours > 0 else None,
        })

    return Report(
        since=since, until=until, shadow_mode=shadow, sessions=sessions,
        total_would_offer=total_would_offer, unattributed_would_offer=unattributed,
        non_shadow_events=non_shadow_events, focused_hours=focused_hours,
        per_hour=per_hour, session_counts=session_counts, median_gap=median_gap,
        daily=daily_rows, warnings=warnings,
    )


def _stamp(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def _duration(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def format_report(report: Report) -> str:
    lines: list[str] = []
    lines.append("Shadow rescue review")
    lines.append(f"Window: {_stamp(report.since)} to {_stamp(report.until)}")
    for warning in report.warnings:
        lines.append("WARNING: " + warning)
    lines.append("")
    lines.append("Sessions")
    if not report.sessions:
        lines.append("  No focus sessions in this window.")
    for index, session in enumerate(report.sessions, 1):
        cap = " [cap reached]" if session.cap_reached else ""
        end_text = "open" if session.open else _stamp(session.end)
        lines.append(
            f"  #{index} session {session.id}: {_stamp(session.start)} to {end_text} "
            f"({_duration(session.duration)}) - {len(session.offers)} would_offer{cap}"
        )
        for number, offer in enumerate(session.offers, 1):
            context = [
                f"state={offer.state or 'unknown'}",
                f"app={offer.app or 'unknown'}",
                f"app_category={offer.app_category or 'unknown'}",
                f"site_category={offer.site_category or 'unknown'}",
            ]
            lines.append(
                f"      offer {number} at {_stamp(offer.ts)} "
                f"(+{_duration(offer.gap)} from session start/previous offer): "
                + ", ".join(context)
            )
    if report.unattributed_would_offer:
        lines.append(f"  {report.unattributed_would_offer} would_offer event(s) were outside any session.")
    lines.append("")
    lines.append("Totals")
    per_hour = f"{report.per_hour:.2f}" if report.per_hour is not None else "n/a"
    median_gap = _duration(report.median_gap) if report.median_gap is not None else "n/a"
    counts = report.session_counts
    lines.append(f"  Sessions: {len(report.sessions)} | would_offer: {report.total_would_offer} | focused hours: {report.focused_hours:.2f}")
    lines.append(f"  Would-be offers per focused hour: {per_hour}")
    lines.append(f"  Sessions with 0/1/2 offers: {counts[0]}/{counts[1]}/{counts[2]}")
    lines.append(f"  Median offer gap: {median_gap}")
    lines.append("")
    lines.append("By day")
    if not report.daily:
        lines.append("  No sessions in this window.")
    for day in report.daily:
        per = f"{day['per_hour']:.2f}" if day["per_hour"] is not None else "n/a"
        lines.append(
            f"  {day['date']}: {day['sessions']} session(s), {day['offers']} would_offer, "
            f"{day['focused_hours']:.2f} focused hours, {per} per focused hour"
        )
    return "\n".join(lines)


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Review shadow-mode rescue events from the Flam-E database (read-only)."
    )
    parser.add_argument("--db", default=None, help="path to focus.sqlite (default: this computer's app database)")
    parser.add_argument("--days", type=float, default=3.0, help="how many days back to review (default: 3)")
    parser.add_argument("--now", type=float, default=None, help="pretend the current Unix time is this value")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    path = Path(args.db).expanduser() if args.db else default_db_path()
    if args.days <= 0:
        print("--days must be greater than zero", file=sys.stderr)
        return 2
    if not path.exists():
        print(f"No database at {path}. Open Flam-E first, or pass --db with the right path.", file=sys.stderr)
        return 2
    until = args.now if args.now is not None else time.time()
    since = until - args.days * 86400
    try:
        conn = open_readonly(path)
        try:
            report = build_report(conn, since, until)
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as error:
        print(f"Could not read {path}: {error}", file=sys.stderr)
        return 2
    print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
