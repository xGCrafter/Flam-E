"""Tests for the read-only shadow rescue review script."""

from __future__ import annotations

import datetime
import sqlite3
import statistics

from app.service import shadow_review
from app.service.shadow_review import (
    OfferContext,
    SessionReview,
    build_report,
    default_db_path,
    format_report,
    main,
    open_readonly,
    shadow_mode_enabled,
)
from app.service.settings import Settings
from focus import store
from focus.summary import WindowSummary


def seed_windows(conn, ts: float, *, app: str, app_category: str, site_category: str | None,
                 seconds: float = 300.0, keys: int = 10) -> None:
    start = ts - seconds
    step = 0
    while start + 5.0 <= ts:
        store.insert(conn, WindowSummary(
            start=start, end=start + 5.0, app=app, app_switches=0,
            key_presses=keys, key_interval_mean=0.2 if keys else None,
            key_interval_std=0.1 if keys else None, mouse_events=1,
            idle_seconds=0.0, scroll_events=0,
            app_category=app_category, site_category=site_category,
        ))
        start += 5.0
        step += 1


def seed_database(path, shadow: bool = True):
    conn = store.connect(path)
    Settings(conn).update({"shadow_mode": shadow})
    base = datetime.datetime(2026, 12, 20, 9, 0, 0).timestamp()

    store.start_session(conn, base)
    store.end_session(conn, base + 1800)
    store.log_rescue_event(conn, base + 600, "would_offer")
    store.log_rescue_event(conn, base + 1200, "would_offer")

    store.start_session(conn, base + 3600)
    store.end_session(conn, base + 5400)
    store.log_rescue_event(conn, base + 3900, "would_offer")

    store.start_session(conn, base + 7200)
    store.end_session(conn, base + 9000)

    seed_windows(conn, base + 600, app="Code", app_category="work", site_category=None)
    seed_windows(conn, base + 1200, app="Safari", app_category="web", site_category="video",
                 keys=1)
    seed_windows(conn, base + 3900, app="Code", app_category="work", site_category=None)
    return conn, base


def test_groups_offers_by_session_with_gaps_cap_and_safe_context(tmp_path) -> None:
    conn, base = seed_database(tmp_path / "focus.sqlite")
    report = build_report(conn, base - 60, base + 10000)
    assert len(report.sessions) == 3
    first, second, third = report.sessions
    assert isinstance(first, SessionReview)
    assert len(first.offers) == 2 and first.cap_reached is True
    assert [offer.gap for offer in first.offers] == [600.0, 600.0]
    assert len(second.offers) == 1 and second.cap_reached is False
    assert second.offers[0].gap == 300.0
    assert third.offers == [] and third.cap_reached is False

    first_offer, second_offer = first.offers
    assert isinstance(first_offer, OfferContext)
    assert first_offer.app == "Code" and first_offer.app_category == "work"
    assert first_offer.site_category is None
    assert first_offer.state in ("locked_in", "focused", "drifting", "away", "grumpy")
    assert second_offer.app == "Safari" and second_offer.site_category == "video"
    assert report.total_would_offer == 3
    assert report.unattributed_would_offer == 0
    assert report.session_counts == {0: 1, 1: 1, 2: 1}
    assert report.focused_hours == 1.5
    assert round(report.per_hour, 3) == 2.0
    assert report.median_gap == statistics.median([600.0, 600.0, 300.0])
    assert len(report.daily) == 1
    assert report.daily[0]["sessions"] == 3 and report.daily[0]["offers"] == 3
    assert report.daily[0]["date"] == "2026-12-20"
    assert report.warnings == []
    conn.close()


def test_review_opens_database_read_only_and_does_not_modify_it(tmp_path) -> None:
    path = tmp_path / "focus.sqlite"
    conn, base = seed_database(path)
    conn.close()
    before_bytes = path.read_bytes()
    before_tables = sqlite3.connect(path).execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    ).fetchall()

    ro = open_readonly(path)
    try:
        report = build_report(ro, base - 60, base + 10000)
        assert report.total_would_offer == 3
        try:
            ro.execute("INSERT INTO rescue_events (ts, event) VALUES (?, ?)", (base, "x"))
            raise AssertionError("read-only connection accepted a write")
        except sqlite3.OperationalError:
            pass
    finally:
        ro.close()

    assert path.read_bytes() == before_bytes
    check = sqlite3.connect(path)
    try:
        assert check.execute("SELECT COUNT(*) FROM rescue_events").fetchone()[0] == 3
        assert check.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 3
        assert check.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).fetchall() == before_tables
    finally:
        check.close()


def test_warns_when_shadow_mode_is_off_or_live_events_exist(tmp_path) -> None:
    conn, base = seed_database(tmp_path / "focus.sqlite", shadow=False)
    store.log_rescue_event(conn, base + 630, "offered")
    assert shadow_mode_enabled(conn) is False
    report = build_report(conn, base - 60, base + 10000)
    assert report.shadow_mode is False
    assert report.non_shadow_events == 1
    assert any("Shadow mode is currently off" in warning for warning in report.warnings)
    assert any("non-shadow rescue event" in warning for warning in report.warnings)
    text = format_report(report)
    assert "WARNING: Shadow mode is currently off" in text
    conn.close()


def test_events_outside_sessions_are_counted_but_not_dropped(tmp_path) -> None:
    conn, base = seed_database(tmp_path / "focus.sqlite")
    store.log_rescue_event(conn, base + 10000 - 1, "would_offer")  # before any late session? outside all
    report = build_report(conn, base - 60, base + 10000)
    assert report.unattributed_would_offer == 1
    assert report.total_would_offer == 4
    assert "outside any session" in format_report(report)
    conn.close()


def test_cli_prints_report_and_handles_missing_database(tmp_path, capsys) -> None:
    path = tmp_path / "focus.sqlite"
    conn, base = seed_database(path)
    conn.close()
    code = main(["--db", str(path), "--days", "1", "--now", str(base + 10000)])
    out = capsys.readouterr().out
    assert code == 0
    assert "Shadow rescue review" in out
    assert "Sessions with 0/1/2 offers: 1/1/1" in out
    assert "Would-be offers per focused hour: 2.00" in out
    assert "By day" in out

    missing = main(["--db", str(tmp_path / "missing.sqlite")])
    assert missing == 2
    assert "No database at" in capsys.readouterr().err


def test_default_db_path_points_at_the_app_database() -> None:
    path = default_db_path()
    assert path.name == "focus.sqlite"
    assert "Flam-E" in str(path)
