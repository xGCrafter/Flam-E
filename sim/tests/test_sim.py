"""Simulator tests: the REAL engine, driven by scripted events, must follow the rules.

Run from the repo root:  python -m pytest sim
"""
import pandas as pd
import pytest

from sim import metrics, replay, scenarios
from sim.replay import EVENTS, Ev
from sim.run_all import (BASE_HOLD, EXTRA, PRIORITY, blow_scale, expected_held_length,
                         measure_priority_matrix, measure_reaction_table)
from sim import random_sessions


def length(events, at=1.0, end=40):
    return metrics.reaction_length(replay.run(events, end=end), at)


def test_single_puff_timeline_is_content_happy_content():
    tl = replay.run([Ev(1.0, "GentlePuff")], end=10)
    assert list(tl["mood"]) == ["Content", "Happy", "Content", "Content"]
    assert tl["t"].iloc[1] == pytest.approx(1.01, abs=0.02)
    assert tl["t"].iloc[2] == pytest.approx(3.61, abs=0.03)


@pytest.mark.parametrize("event", ["GentlePuff", "HardBlow", "BlowOut"])
@pytest.mark.parametrize("strength", [0.0, 0.25, 0.5, 0.75, 1.0])
def test_blow_length_follows_the_strength_rule(event, strength):
    got = length([Ev(1.0, event, strength)])
    assert got == pytest.approx(BASE_HOLD[event] * blow_scale(strength) + EXTRA[event], abs=0.03)


def test_default_strength_is_the_original_timing():
    assert length([Ev(1.0, "GentlePuff")]) == pytest.approx(2.6, abs=0.03)


@pytest.mark.parametrize("event", ["Pet", "Notification"])
def test_pet_and_notification_ignore_strength(event):
    assert length([Ev(1.0, event, 0.0)]) == pytest.approx(length([Ev(1.0, event, 1.0)]), abs=0.02)


@pytest.mark.parametrize("hold", [0.2, 1, 2.6, 3, 5, 8, 9, 12])
def test_held_blow_length(hold):
    got = length([Ev(1.0, "GentlePuff", 0.5, hold)])
    assert got == pytest.approx(expected_held_length(hold), abs=0.04)


def test_hold_is_capped_at_8_seconds_plus_tail():
    assert length([Ev(1.0, "GentlePuff", 0.5, 30)], end=60) == pytest.approx(8.6, abs=0.05)


def test_priority_matrix_matches_the_priority_table():
    interrupts, expected = measure_priority_matrix()
    assert (interrupts == expected).all().all()


def test_equal_priority_events_do_not_interrupt_each_other():
    assert PRIORITY["Pet"] == PRIORITY["Notification"]
    tl = replay.run(scenarios.priority_pair("Pet", "Notification"), end=20)
    assert "Curious" not in set(tl["mood"])


def test_falls_asleep_after_15_idle_seconds():
    tl = replay.run(scenarios.idle_only(), end=30)
    assert metrics.sleep_time(tl) == pytest.approx(15.0, abs=0.05)


def test_every_event_changes_the_mood_awake_and_asleep():
    table = measure_reaction_table()
    assert len(table) == 2 * len(EVENTS)
    assert (table["seconds"] > 0).all()
    awake = table[table["start"] == "awake"]
    assert (awake["shows"] != "Content").all()


def test_waking_blow_scales_with_strength():
    soft = length([Ev(16.0, "HardBlow", 0.0)], at=16.0)
    hard = length([Ev(16.0, "HardBlow", 1.0)], at=16.0)
    assert soft == pytest.approx(1.56, abs=0.03)
    assert hard == pytest.approx(3.64, abs=0.03)


def test_blow_out_relights_then_settles_to_content():
    tl = replay.run([Ev(1.0, "BlowOut", 1.0)], end=20)
    assert metrics.mood_at(tl, 3.0) == "BlownOut"
    assert metrics.mood_at(tl, 7.0) == "Relighting"      # 1.0 + 5.6 = 6.6 .. 8.1
    assert metrics.mood_at(tl, 9.0) == "Content"
    assert metrics.blown_out_always_relights(tl) == 0


def test_relighting_lasts_1_5_seconds():
    tl = replay.run([Ev(1.0, "BlowOut", 0.5)], end=20)
    seg = metrics.segments(tl)
    assert seg[seg["mood"] == "Relighting"]["duration"].iloc[0] == pytest.approx(1.5, abs=0.03)


def test_gentle_puff_does_not_interrupt_relighting_but_hard_blow_does():
    base = [Ev(1.0, "BlowOut", 0.5)]                     # BlownOut 1.0..5.0, Relighting 5.0..6.5
    puff = replay.run(base + [Ev(5.5, "GentlePuff", 1.0)], end=20)
    hard = replay.run(base + [Ev(5.5, "HardBlow", 1.0)], end=20)
    assert metrics.mood_at(puff, 6.0) == "Relighting"
    assert metrics.mood_at(hard, 6.0) == "Frustrated"


def test_blow_out_during_relighting_puts_it_out_again():
    tl = replay.run([Ev(1.0, "BlowOut", 0.5), Ev(5.5, "BlowOut", 0.5)], end=25)
    assert metrics.mood_at(tl, 6.0) == "BlownOut"        # put out again at 5.5
    assert metrics.mood_at(tl, 9.0) == "BlownOut"        # 5.5 + 4.0 = 9.5
    assert metrics.mood_at(tl, 10.0) == "Relighting"     # 9.5 to 11.0
    assert metrics.mood_at(tl, 12.0) == "Content"


# ---- Random sessions (coverage and invariants) --------------------------------

def test_same_seed_gives_the_same_session():
    assert random_sessions.random_session(7) == random_sessions.random_session(7)
    assert random_sessions.random_session(7) != random_sessions.random_session(8)


def test_same_seed_gives_the_same_timeline():
    a = random_sessions.run_sessions([3], seconds=120)[0][1]
    b = random_sessions.run_sessions([3], seconds=120)[0][1]
    assert a.equals(b)


@pytest.fixture(scope="module")
def runs():
    return random_sessions.run_sessions(list(range(60)))


def test_random_sessions_reach_every_mood(runs):
    seen = set()
    for _, tl in runs:
        seen |= set(tl["mood"])
    assert seen == set(replay.MOODS)


def test_random_sessions_never_get_stuck(runs):
    assert sum(metrics.stuck_violations(tl, ev, dt=random_sessions.SESSION_DT)
               for ev, tl in runs) == 0
    # A rejected event must not stretch the legal bound: the synthetic span is
    # stuck (19 s) and the Pet at 12 s arrives during BlownOut, so it is ignored.
    # Replay emits a change at t + dt, so the BlownOut row starts at 1.01.
    tl = pd.DataFrame({"t": [0.0, 1.01, 20.0, 21.0],
                       "mood": ["Content", "BlownOut", "Content", "Content"]})
    events = [Ev(1.0, "BlowOut"), Ev(12.0, "Pet")]
    assert metrics.stuck_violations(tl, events) == 1
    # A held blow still counts even when rejected: breath can extend a blow.
    held = [Ev(1.0, "BlowOut"), Ev(12.0, "GentlePuff", 0.5, 2.0)]
    assert metrics.stuck_violations(tl, held) == 0


def test_random_sessions_follow_the_sleep_rule(runs):
    assert sum(metrics.sleep_rule_violations(tl, ev) for ev, tl in runs) == 0


def test_every_blown_out_relights_in_random_sessions(runs):
    assert sum(metrics.blown_out_always_relights(tl) for _, tl in runs) == 0
    assert any("BlownOut" in set(tl["mood"]) for _, tl in runs)


def test_a_stir_while_asleep_is_not_counted_as_falling_asleep():
    # Asleep, then a gentle puff: Content for 1.56 s, then back to Sleepy.
    events = [Ev(16.0, "GentlePuff", 0.0)]
    tl = replay.run(events, end=40)
    assert metrics.sleep_rule_violations(tl, events) == 0


def test_stretches_merge_back_to_back_reactions():
    # A Pet (Happy, 3 s) interrupted by a HardBlow (Frustrated, 2.6 s) is one span.
    tl = replay.run([Ev(1.0, "Pet"), Ev(2.0, "HardBlow", 0.5)], end=20)
    spans = metrics.stretches(tl)
    assert len(spans) == 1
    assert spans["duration"].iloc[0] == pytest.approx(1.0 + 2.6, abs=0.05)
