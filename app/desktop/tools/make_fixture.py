"""Runs the real engine code over the demo day and saves what it says, for the browser preview.

    python app/desktop/tools/make_fixture.py
"""

import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from app.service import classifier, demo, history, settings  # noqa: E402
from focus import store  # noqa: E402

DAY = datetime.date(2026, 12, 18)
OUT = ROOT / "app" / "desktop" / "renderer" / "mock-data.json"


def main() -> None:
    conn = store.connect(":memory:")
    base = history.day_start(DAY)
    # The week before and after the demo day gets a shorter version of the same plan.
    for offset in (-4, -3, -2, -1, 1, 2):
        day = history.day_start(DAY + datetime.timedelta(days=offset))
        plan = demo.DAY_PLAN[offset % 3:] if offset < 0 else demo.DAY_PLAN[: 6 + offset]
        demo.seed_day(conn, day, plan=plan)
    end = demo.seed_day(conn, base)
    now = end + 60
    rule = classifier.RuleClassifier()
    day = history.day_cells(conn, rule.classify, DAY, now)
    monday = history.monday_of(DAY)
    week = history.week_days(conn, rule.classify, monday, now)
    start = history.day_start(monday)
    growls = conn.execute("SELECT COUNT(*) FROM nudges WHERE ts >= ? AND ts < ?", (start, start + 7 * 86400)).fetchone()[0]
    live = {
        "type": "state", "state": "focused", "word": classifier.WORDS["focused"], "sprite": "content",
        "detail": "Typing steadily in Code for the last 12 minutes.", "session_start": now - 5000,
        "paused_until": None, "meeting": False,
        "stats": {"keys_per_min": 214, "switches": 3, "idle_percent": 8}, "now": now,
    }
    data = {
        "live": live, "settings": settings.DEFAULTS,
        "day": {"day": DAY.isoformat(), "cells": day},
        "week": {"type": "week", "monday": monday.isoformat(), "days": week,
                 "growls": growls, "fair": growls, "unfair": 0},
    }
    OUT.write_text(json.dumps(data, separators=(",", ":")))
    print("wrote", OUT, len(OUT.read_bytes()), "bytes")


if __name__ == "__main__":
    main()
