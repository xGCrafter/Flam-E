"""Tests for the Phase 5 focus sensor. Run from the repo root: python -m pytest focus -q"""

from __future__ import annotations

import dataclasses
import math

import pytest

from focus import store
from focus.sampler import KEY, MOUSE, FocusSampler, InputRecorder
from focus.summary import WindowSummary, summarize_window


# --- summarize_window -------------------------------------------------------

def test_counts_only_events_inside_window() -> None:
    s = summarize_window(
        start=100.0, end=105.0,
        key_times=[99.0, 100.5, 102.0, 104.9, 105.0],  # 99 and 105 are outside
        mouse_times=[101.0, 110.0],
        app="Code", app_switches=2, last_input_before_start=None,
    )
    assert s.key_presses == 3
    assert s.mouse_events == 1
    assert s.app_switches == 2


def test_key_interval_mean_and_std() -> None:
    s = summarize_window(0.0, 10.0, [1.0, 2.0, 4.0], [], "A", 0, None)
    # intervals: 1.0 and 2.0 -> mean 1.5, population std 0.5
    assert s.key_interval_mean == pytest.approx(1.5)
    assert s.key_interval_std == pytest.approx(0.5)


def test_interval_fields_none_with_fewer_than_two_presses() -> None:
    none_s = summarize_window(0.0, 5.0, [], [], None, 0, None)
    one_s = summarize_window(0.0, 5.0, [2.0], [], None, 0, None)
    assert none_s.key_interval_mean is None and none_s.key_interval_std is None
    assert one_s.key_interval_mean is None and one_s.key_interval_std is None


def test_idle_is_whole_window_when_no_input_ever() -> None:
    s = summarize_window(0.0, 5.0, [], [], None, 0, None)
    assert s.idle_seconds == pytest.approx(5.0)


def test_idle_counts_from_last_input_in_window() -> None:
    s = summarize_window(0.0, 10.0, [1.0, 3.0], [], None, 0, None)
    assert s.idle_seconds == pytest.approx(7.0)


def test_idle_uses_input_from_before_the_window() -> None:
    s = summarize_window(20.0, 25.0, [], [], None, 0, last_input_before_start=18.0)
    assert s.idle_seconds == pytest.approx(7.0)


def test_idle_uses_mouse_when_it_is_the_latest_input() -> None:
    s = summarize_window(0.0, 10.0, [2.0], [9.0], None, 0, None)
    assert s.idle_seconds == pytest.approx(1.0)


def test_rejects_empty_window() -> None:
    with pytest.raises(ValueError):
        summarize_window(5.0, 5.0, [], [], None, 0, None)


def test_summary_has_no_field_that_could_hold_content() -> None:
    names = {f.name for f in dataclasses.fields(WindowSummary)}
    assert names == {
        "start", "end", "app", "app_switches", "key_presses",
        "key_interval_mean", "key_interval_std", "mouse_events", "idle_seconds",
        # added with the menu bar app: a count and two category words, never content
        "scroll_events", "app_category", "site_category",
    }


# --- store ------------------------------------------------------------------

def test_store_round_trip(tmp_path) -> None:  # type: ignore[no-untyped-def]
    conn = store.connect(tmp_path / "f.sqlite")
    row = summarize_window(0.0, 5.0, [1.0, 1.5], [2.0], "Safari", 1, None)
    store.insert(conn, row)
    rows = store.all_rows(conn)
    assert len(rows) == 1
    start, end, app, switches, keys, mean, std, mouse, idle, label = rows[0][:10]
    assert (start, end, app, switches, keys) == (0.0, 5.0, "Safari", 1, 2)
    assert mean == pytest.approx(0.5)
    assert mouse == 1
    assert idle == pytest.approx(3.0)
    assert label is None  # labels come in Phase 5b
    conn.close()


def test_store_keeps_none_intervals_as_null(tmp_path) -> None:  # type: ignore[no-untyped-def]
    conn = store.connect(tmp_path / "f.sqlite")
    store.insert(conn, summarize_window(0.0, 5.0, [], [], None, 0, None))
    row = store.all_rows(conn)[0]
    assert row[5] is None and row[6] is None
    conn.close()


# --- recorder and sampler ---------------------------------------------------

def test_recorder_drain_clears_buffer() -> None:
    rec = InputRecorder()
    rec.record(KEY, 1.0)
    rec.record(MOUSE, 2.0)
    keys, mouse = rec.drain()
    assert keys == [1.0] and mouse == [2.0]
    assert rec.drain() == ([], [])


def test_recorder_rejects_unknown_kind() -> None:
    with pytest.raises(ValueError):
        InputRecorder().record("gesture", 1.0)


class FakeClock:
    def __init__(self, t: float) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def test_sampler_counts_app_switches_and_resets_each_window() -> None:
    clock = FakeClock(0.0)
    current = {"app": "Code"}

    def app_source() -> str | None:
        return current["app"]

    rec = InputRecorder()
    sampler = FocusSampler(rec, app_source, clock)

    for name in ["Safari", "Code"]:  # two switches in window one
        current["app"] = name
        sampler.poll_app()
    clock.t = 5.0
    first = sampler.tick()
    assert first.app_switches == 2
    assert first.app == "Code"

    clock.t = 10.0
    second = sampler.tick()
    assert second.app_switches == 0  # counter was reset


def test_sampler_passes_input_into_the_right_window() -> None:
    clock = FakeClock(0.0)
    rec = InputRecorder()
    sampler = FocusSampler(rec, lambda: "Code", clock)
    rec.record(KEY, 1.0)
    rec.record(KEY, 2.0)
    clock.t = 5.0
    w1 = sampler.tick()
    assert w1.key_presses == 2

    clock.t = 10.0
    w2 = sampler.tick()
    assert w2.key_presses == 0
    assert math.isclose(w2.idle_seconds, 8.0)  # last key at 2.0, window ends at 10.0


def test_sampler_ignores_unknown_app() -> None:
    clock = FakeClock(0.0)
    state: dict[str, str | None] = {"app": "Code"}
    sampler = FocusSampler(InputRecorder(), lambda: state["app"], clock)
    state["app"] = None
    sampler.poll_app()
    clock.t = 5.0
    row = sampler.tick()
    assert row.app_switches == 0
    assert row.app == "Code"  # last known app is kept


# --- review fixes -----------------------------------------------------------

def test_two_presses_give_mean_but_no_std() -> None:
    s = summarize_window(0.0, 5.0, [1.0, 2.5], [], None, 0, None)
    assert s.key_interval_mean == pytest.approx(1.5)
    assert s.key_interval_std is None  # one interval is not enough to call it "regular"


def test_store_connect_creates_missing_parent_dirs(tmp_path) -> None:  # type: ignore[no-untyped-def]
    conn = store.connect(tmp_path / "data" / "nested" / "f.sqlite")
    store.insert(conn, summarize_window(0.0, 5.0, [], [], None, 0, None))
    assert len(store.all_rows(conn)) == 1
    conn.close()


def test_sampler_counts_event_stamped_before_window_start() -> None:
    clock = FakeClock(0.0)
    rec = InputRecorder()
    sampler = FocusSampler(rec, lambda: "Code", clock)
    clock.t = 5.0
    sampler.tick()
    rec.record(KEY, 4.9999)  # stamped before the boundary, recorded after the drain
    clock.t = 10.0
    assert sampler.tick().key_presses == 1


@pytest.mark.parametrize("bad", ["0", "-5"])
def test_run_rejects_non_positive_window(bad: str) -> None:
    from focus.run import parse_args

    with pytest.raises(SystemExit):
        parse_args(["--window", bad])


def test_run_default_args() -> None:
    from focus.run import parse_args

    args = parse_args([])
    assert args.db == "data/focus.sqlite" and args.window == 5.0


def _quiet() -> WindowSummary:
    return summarize_window(0.0, 5.0, [], [], None, 0, None)


def _busy() -> WindowSummary:
    return summarize_window(0.0, 5.0, [1.0], [], None, 0, None)


def test_watchdog_warns_once_after_a_quiet_streak() -> None:
    from focus.sampler import NoInputWatchdog

    wd = NoInputWatchdog(windows=3)
    assert [wd.observe(_quiet()) for _ in range(5)] == [False, False, True, False, False]


def test_watchdog_resets_after_input_and_can_warn_again() -> None:
    from focus.sampler import NoInputWatchdog

    wd = NoInputWatchdog(windows=2)
    assert wd.observe(_quiet()) is False
    assert wd.observe(_busy()) is False  # input resets the streak
    assert wd.observe(_quiet()) is False
    assert wd.observe(_quiet()) is True
