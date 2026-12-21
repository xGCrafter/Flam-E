"""Tests for Phase 5b Labeling. Run from the repo root: python -m pytest focus -q"""

from __future__ import annotations

import csv
import io

import pytest

from focus import store

from tools.labeller import Label, Labeling
from tools.labeller.Labeling import Slot
from focus.summary import WindowSummary

EVERY = 900.0


def make_db(tmp_path, slots_active: dict[int, float] | None = None):
    """DB with 180 windows per slot index given; value = fraction of windows with input."""
    conn = store.connect(tmp_path / "t.sqlite")
    for k, frac in (slots_active or {}).items():
        for i in range(180):
            start = k * EVERY + i * 5.0
            active = i < int(frac * 180)
            store.insert(conn, WindowSummary(
                start=start, end=start + 5.0, app="Code", app_switches=0,
                key_presses=4 if active else 0, key_interval_mean=0.5 if active else None,
                key_interval_std=None, mouse_events=0, idle_seconds=0.0 if active else 5.0,
            ))
    return conn


def labels(conn) -> list:
    return [r[0] for r in conn.execute("SELECT label FROM windows ORDER BY start")]


def test_slot_of_is_aligned_and_contains_ts() -> None:
    s = Labeling.slot_of(1000.0, EVERY)
    assert s == Slot(900.0, 1800.0)
    assert Labeling.slot_of(900.0, EVERY) == Slot(900.0, 1800.0)


def test_apply_label_sets_every_window_in_slot_only(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0, 2: 1.0})
    n = Labeling.apply_label(conn, Slot(1 * EVERY, 2 * EVERY), 4, now=5000.0)
    assert n == 180
    got = labels(conn)
    assert got[:180] == [4] * 180 and got[180:] == [None] * 180


def test_score_out_of_range_rejected(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    for bad in (0, 6, -1):
        with pytest.raises(ValueError):
            Labeling.apply_label(conn, Slot(EVERY, 2 * EVERY), bad, now=0.0)


def test_relabel_replaces_and_keeps_one_log_row(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    slot = Slot(EVERY, 2 * EVERY)
    Labeling.apply_label(conn, slot, 2, 10.0)
    Labeling.apply_label(conn, slot, 5, 20.0)
    assert set(labels(conn)) == {5}
    assert conn.execute("SELECT COUNT(*) FROM label_log").fetchone()[0] == 1


def test_undo_clears_labels_and_makes_slot_pending_again(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    slot = Slot(EVERY, 2 * EVERY)
    Labeling.apply_label(conn, slot, 3, 10.0)
    assert Labeling.pending_slots(conn, now=10 * EVERY) == []
    assert Labeling.undo_last(conn) == slot
    assert set(labels(conn)) == {None}
    assert Labeling.pending_slots(conn, now=10 * EVERY) == [slot]


def test_undo_with_nothing_logged(tmp_path) -> None:
    assert Labeling.undo_last(make_db(tmp_path, {1: 1.0})) is None


def test_pending_newest_first_and_only_finished_slots(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0, 2: 1.0, 3: 1.0})
    got = Labeling.pending_slots(conn, now=3 * EVERY + 10, every=EVERY)
    assert got == [Slot(2 * EVERY, 3 * EVERY), Slot(1 * EVERY, 2 * EVERY)]


def test_idle_slot_is_not_asked_about(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 0.02, 2: 1.0})
    got = Labeling.pending_slots(conn, now=5 * EVERY, every=EVERY)
    assert got == [Slot(2 * EVERY, 3 * EVERY)]


def test_slot_with_logger_mostly_off_is_not_asked_about(tmp_path) -> None:
    conn = store.connect(tmp_path / "t.sqlite")
    for i in range(20):
        s = EVERY + i * 5.0
        store.insert(conn, WindowSummary(s, s + 5, "A", 0, 3, 0.5, None, 0, 0.0))
    assert Labeling.pending_slots(conn, now=5 * EVERY, every=EVERY) == []


def test_skipped_slot_is_not_pending(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    Labeling.apply_label(conn, Slot(EVERY, 2 * EVERY), None, 10.0)
    assert Labeling.pending_slots(conn, now=5 * EVERY, every=EVERY) == []
    assert set(labels(conn)) == {None}


def test_empty_db_has_nothing_pending(tmp_path) -> None:
    assert Labeling.pending_slots(store.connect(tmp_path / "e.sqlite"), now=1e9) == []


def test_status_counts(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0})
    Labeling.apply_label(conn, Slot(1 * EVERY, 2 * EVERY), 5, 1.0)
    Labeling.apply_label(conn, Slot(2 * EVERY, 3 * EVERY), 5, 2.0)
    Labeling.apply_label(conn, Slot(3 * EVERY, 4 * EVERY), None, 3.0)
    s = Labeling.status(conn, now=10 * EVERY, every=EVERY)
    assert s["slots_labeled"] == 2 and s["slots_skipped"] == 1 and s["slots_pending"] == 1
    assert s["by_score"][5] == 2
    assert s["labeled_windows"] == 360
    assert s["labeled_hours"] == pytest.approx(0.5)


def test_export_only_labeled_rows_and_drops_apps_by_default(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0, 2: 1.0})
    Labeling.apply_label(conn, Slot(EVERY, 2 * EVERY), 4, 1.0)
    rows = Labeling.export_rows(conn, "sam", EVERY)
    assert len(rows) == 180
    assert {r["app"] for r in rows} == {""}
    assert {r["slot"] for r in rows} == {int(EVERY)}
    assert Labeling.export_rows(conn, "sam", EVERY, keep_apps=True)[0]["app"] == "Code"


def test_export_drops_windows_overlapping_a_prompt(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    Labeling.apply_label(conn, Slot(EVERY, 2 * EVERY), 4, 1.0)
    Labeling.record_prompt(conn, 1000.0, 1030.0)
    rows = Labeling.export_rows(conn, "sam", EVERY)
    assert len(rows) == 180 - 6
    assert all(not (1000.0 <= r["start"] < 1030.0) for r in rows)


def test_export_rejects_bad_participant_id(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    for bad in ("", "a b", "x/y", "a" * 33):
        with pytest.raises(ValueError):
            Labeling.export_rows(conn, bad)


def test_export_has_no_content_columns() -> None:
    assert not {"key", "keys", "text", "title", "url", "x", "y"} & set(Labeling.COLUMNS)


def _export(tmp_path, name, who, score):
    conn = make_db(tmp_path, {1: 1.0})
    Labeling.apply_label(conn, Slot(EVERY, 2 * EVERY), score, 1.0)
    path = tmp_path / f"{who}.csv"
    Labeling.write_csv(path, Labeling.export_rows(conn, who, EVERY))
    conn.close()
    (tmp_path / "t.sqlite").unlink()
    return path


def test_merge_combines_people_and_later_file_wins(tmp_path) -> None:
    a = _export(tmp_path, "a", "sam", 2)
    b = _export(tmp_path, "b", "ria", 5)
    out = tmp_path / "all.csv"
    assert Labeling.merge_csvs([a, b], out) == 360
    with open(out, newline="") as f:
        rows = list(csv.DictReader(f))
    assert {r["participant"] for r in rows} == {"sam", "ria"}
    a2 = _export(tmp_path, "a2", "sam", 4)
    assert Labeling.merge_csvs([a, b, a2], out) == 360
    with open(out, newline="") as f:
        sam = [r for r in csv.DictReader(f) if r["participant"] == "sam"]
    assert {r["label"] for r in sam} == {"4"}


def test_merge_rejects_wrong_columns_and_bad_labels(tmp_path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError):
        Labeling.merge_csvs([bad], tmp_path / "o.csv")
    good = _export(tmp_path, "g", "sam", 3)
    text = good.read_text().replace(",3\n", ",9\n", 1)
    tampered = tmp_path / "t.csv"
    tampered.write_text(text)
    with pytest.raises(ValueError):
        Labeling.merge_csvs([tampered], tmp_path / "o.csv")


def run_ask(conn, slots, answers):
    it = iter(answers)
    ticks = iter(range(10_000, 20_000))
    out = io.StringIO()
    result = Label.ask(conn, list(slots), lambda _p: next(it), lambda: float(next(ticks)), out)
    return result, out.getvalue()


def test_ask_saves_score_and_logs_prompt_interval(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    slot = Slot(EVERY, 2 * EVERY)
    result, _ = run_ask(conn, [slot], ["4"])
    assert result == "done" and set(labels(conn)) == {4}
    shown, answered = conn.execute("SELECT shown, answered FROM prompts").fetchone()
    assert answered >= shown


def test_ask_invalid_input_reprompts(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    _, out = run_ask(conn, [Slot(EVERY, 2 * EVERY)], ["9", "", "3"])
    assert "Please type" in out and set(labels(conn)) == {3}


def test_ask_late_moves_to_older_slot(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0, 2: 1.0})
    new, old = Slot(2 * EVERY, 3 * EVERY), Slot(EVERY, 2 * EVERY)
    run_ask(conn, [new, old], ["l", "2"])
    got = labels(conn)
    assert got[:180] == [2] * 180 and got[180:] == [None] * 180


def test_ask_late_with_no_older_slot_says_so(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    _, out = run_ask(conn, [Slot(EVERY, 2 * EVERY)], ["l", "s"])
    assert "No older" in out


def test_ask_undo_reasks_the_same_slot(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0, 2: 1.0})
    new, old = Slot(2 * EVERY, 3 * EVERY), Slot(EVERY, 2 * EVERY)
    Labeling.apply_label(conn, old, 1, 1.0)
    run_ask(conn, [new], ["u", "5"])
    assert labels(conn)[:180] == [5] * 180


def test_ask_quit_and_eof(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    assert run_ask(conn, [Slot(EVERY, 2 * EVERY)], ["q"])[0] == "quit"
    assert set(labels(conn)) == {None}

    def eof(_p):
        raise EOFError

    out = io.StringIO()
    assert Label.ask(conn, [Slot(EVERY, 2 * EVERY)], eof, lambda: 1.0, out) == "quit"


def test_parse_args_requires_participant_for_export() -> None:
    with pytest.raises(SystemExit):
        Label.parse_args(["--export", "x.csv"])
    with pytest.raises(SystemExit):
        Label.parse_args(["--merge", "a.csv"])
    with pytest.raises(SystemExit):
        Label.parse_args(["--every", "0"])


def test_export_has_session_times_and_nudge_feedback(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    Labeling.apply_label(conn, Slot(EVERY, 2 * EVERY), 4, 1.0)
    conn.execute("INSERT INTO sessions (start, end) VALUES (?, ?)", (EVERY - 60, 2 * EVERY - 300))
    conn.commit()
    first = store.log_nudge(conn, EVERY + 100, "texting")
    store.set_nudge_feedback(conn, first, fair=False)
    rows = Labeling.export_rows(conn, "sam", EVERY)
    by_start = {r["start"]: r for r in rows}
    inside, after = by_start[EVERY + 5.0], by_start[2 * EVERY - 100.0]
    assert inside["session_start"] == EVERY - 60 and inside["session_end"] == 2 * EVERY - 300
    assert after["session_start"] == "" and after["session_end"] == ""
    near = by_start[EVERY + 105.0]
    assert near["nudge_recent"] == 1 and near["nudge_feedback"] == 0
    assert inside["nudge_feedback"] == ""


def test_afk_is_an_activity_with_its_own_button_text() -> None:
    assert "afk" in Labeling.ACTIVITIES and Labeling.activity_label("afk") == "AFK"
    assert Labeling.activity_label("reading") == "Reading"


def test_last_answer_reports_what_was_saved(tmp_path) -> None:
    conn = make_db(tmp_path, {1: 1.0})
    assert Labeling.last_answer(conn) is None
    slot = Slot(EVERY, 2 * EVERY)
    Labeling.apply_label(conn, slot, 4, 10.0, phone=2, activity="afk")
    assert Labeling.last_answer(conn) == (slot, 4, 2, "afk")
    Labeling.apply_label(conn, slot, None, 11.0)
    assert Labeling.last_answer(conn) == (slot, None, None, None)
