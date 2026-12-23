"""The day and the week as rows of cells, for the Timeline and Week pages."""

from __future__ import annotations

import datetime
import sqlite3

from app.service import classifier as states
from focus.summary import WindowSummary

LOOKBACK = 900  # seconds of earlier windows the classifier gets for each cell
FOCUS_STATES = (states.LOCKED_IN, states.FOCUSED)


def day_start(day: datetime.date) -> float:
    return datetime.datetime.combine(day, datetime.time.min).timestamp()


def windows_between(conn: sqlite3.Connection, since: float, until: float) -> list[WindowSummary]:
    rows = conn.execute(
        "SELECT start, end, app, app_switches, key_presses, key_interval_mean, "
        "key_interval_std, mouse_events, idle_seconds, scroll_events, app_category, "
        "site_category FROM windows WHERE start >= ? AND start < ? ORDER BY start",
        (since, until),
    ).fetchall()
    return [WindowSummary(*r) for r in rows]


def cells_between(conn: sqlite3.Connection, classify, start: float, end: float, cell_seconds: int,
                  now: float) -> list[dict]:
    """One dict per cell from start to end. state is None where nothing was recorded."""
    windows = windows_between(conn, start - LOOKBACK, end)
    nudge_times = [row[0] for row in conn.execute("SELECT ts FROM nudges WHERE ts >= ? AND ts < ?", (start, end))]
    cells = []
    first = 0
    t = start
    while t < end:
        cell_end = t + cell_seconds
        inside = [w for w in windows if w.end > t and w.end <= cell_end]
        cell = {"start": t, "end": cell_end, "state": None, "minutes": 0}
        if inside and t < now:
            while first < len(windows) and windows[first].end <= cell_end - LOOKBACK:
                first += 1
            context = [w for w in windows[first:] if w.end <= cell_end]
            grumpy = any(t <= n < cell_end for n in nudge_times)
            cell["state"] = classify(context, cell_end, cell_end + 1 if grumpy else 0.0)
            cell.update(cell_numbers(inside, cell_seconds))
            cell["minutes"] = min(cell_seconds, now - t) / 60  # a block still in progress counts only what has passed
        cells.append(cell)
        t = cell_end
    return cells


def cell_numbers(inside: list[WindowSummary], cell_seconds: int) -> dict:
    keys = sum(w.key_presses for w in inside)
    covered = sum(w.end - w.start for w in inside) or 1
    counts: dict[str, int] = {}
    for w in inside:
        if w.app:
            counts[w.app] = counts.get(w.app, 0) + 1
    app = max(counts, key=counts.get) if counts else None
    return {
        "keys_per_min": round(keys * 60 / covered),
        "app": app,
        "switches": sum(w.app_switches for w in inside),
    }


def day_cells(conn, classify, day: datetime.date, now: float, first_hour: int = 8,
              last_hour: int = 20, cell_minutes: int = 5) -> list[dict]:
    base = day_start(day)
    return cells_between(conn, classify, base + first_hour * 3600, base + last_hour * 3600,
                         cell_minutes * 60, now)


def week_days(conn, classify, monday: datetime.date, now: float) -> list[dict]:
    """Seven days, 15 minute cells from 07:00 to 23:00, plus the minutes in focus per day."""
    days = []
    for offset in range(7):
        day = monday + datetime.timedelta(days=offset)
        cells = day_cells(conn, classify, day, now, 7, 23, 15)
        minutes = round(sum(c["minutes"] for c in cells if c["state"] in FOCUS_STATES))
        days.append({"date": day.isoformat(), "cells": cells, "focus_minutes": minutes})
    return days


def monday_of(day: datetime.date) -> datetime.date:
    return day - datetime.timedelta(days=day.weekday())
