"""Measurements on a mood timeline.

A timeline is the DataFrame from replay.run(): columns t, mood, one row per mood change.
"""
from __future__ import annotations

import math

import pandas as pd


def segments(timeline: pd.DataFrame) -> pd.DataFrame:
    """The timeline as spans: mood, start, end, duration."""
    t = timeline["t"].to_numpy()
    mood = timeline["mood"].to_numpy()
    rows = []
    for i in range(len(t) - 1):
        if t[i + 1] > t[i]:
            rows.append({"mood": mood[i], "start": t[i], "end": t[i + 1], "duration": t[i + 1] - t[i]})
    return pd.DataFrame(rows, columns=["mood", "start", "end", "duration"])


def mood_at(timeline: pd.DataFrame, when: float) -> str:
    """The mood showing at time 'when'."""
    before = timeline[timeline["t"] <= when]
    return str(before.iloc[-1]["mood"])


def first_time_in(timeline: pd.DataFrame, mood: str, after: float = 0.0) -> float | None:
    """First time (>= after) the timeline enters 'mood', or None."""
    hit = timeline[(timeline["mood"] == mood) & (timeline["t"] >= after)]
    return None if hit.empty else float(hit.iloc[0]["t"])


def time_until_content(timeline: pd.DataFrame, after: float) -> float | None:
    """Seconds from 'after' until the flame is back to Content (None if never)."""
    back = timeline[(timeline["t"] > after) & (timeline["mood"] == "Content")]
    return None if back.empty else float(back.iloc[0]["t"]) - after


def reaction_length(timeline: pd.DataFrame, event_time: float) -> float | None:
    """How long the reaction to an event at 'event_time' lasted: the time the
    mood spent away from where it started, until it first settles again."""
    start = mood_at(timeline, event_time - 1e-6)
    left = timeline[(timeline["t"] > event_time) & (timeline["mood"] != start)]
    if left.empty:
        return None
    t_left = float(left.iloc[0]["t"])
    # Walk forward through reaction moods until the timeline returns to a settled mood.
    seg = segments(timeline)
    seg = seg[seg["start"] >= t_left - 1e-6]
    end = t_left
    for _, row in seg.iterrows():
        if row["mood"] in ("Content", "Sleepy") and row["start"] > t_left:
            return float(row["start"]) - t_left
        end = float(row["end"])
    return end - t_left


def sleep_time(timeline: pd.DataFrame) -> float | None:
    """When the flame first falls asleep."""
    return first_time_in(timeline, "Sleepy")


# ---------------------------------------------------------------------------
# Phase 2 session metrics (coverage and invariants on random sessions)
# ---------------------------------------------------------------------------

REST_MOODS = ("Content", "Sleepy")
SLEEP_AFTER_SECONDS = 15.0
RELIGHT_SECONDS = 1.5
MAX_HOLD_PLUS_TAIL = 8.6            # 8 s hold cap plus the 0.6 s recovery tail
LONGEST_REACTION = MAX_HOLD_PLUS_TAIL + RELIGHT_SECONDS

# Mirrors priorityFor() only to discard events that definitely cannot interrupt
# the mood they arrive in. Happy is deliberately mapped to the lower value: a
# Pet can restart a GentlePuff Happy, so that case must stay "maybe accepted".
_EVENT_PRIORITY = {"GentlePuff": 0, "HardBlow": 2, "BlowOut": 3, "Pet": 1, "Notification": 1}
_ACTIVE_PRIORITY = {
    "Content": -1, "Sleepy": -1,
    "Happy": 0,
    "Curious": 1,
    "Scared": 2, "Frustrated": 2,
    "BlownOut": 3,
    "Relighting": 0,
}


def _could_interrupt(event: str, mood: str) -> bool:
    """Could this event be accepted in this mood? True when unsure, so legal reactions are safe."""
    return _EVENT_PRIORITY[event] > _ACTIVE_PRIORITY[mood]


def time_share(timeline: pd.DataFrame) -> pd.Series:
    """Seconds spent in each mood."""
    seg = segments(timeline)
    return seg.groupby("mood")["duration"].sum()


def stretches(timeline: pd.DataFrame) -> pd.DataFrame:
    """Unbroken spans away from the resting moods (Content / Sleepy).

    One row per span: start, end, duration. Back-to-back reaction moods count as one span.
    """
    rows = []
    cur_start = None
    last_end = None
    for _, r in segments(timeline).iterrows():
        if r["mood"] in REST_MOODS:
            if cur_start is not None:
                rows.append({"start": cur_start, "end": last_end, "duration": last_end - cur_start})
                cur_start = None
        else:
            if cur_start is None:
                cur_start = r["start"]
            last_end = r["end"]
    if cur_start is not None:
        rows.append({"start": cur_start, "end": last_end, "duration": last_end - cur_start})
    return pd.DataFrame(rows, columns=["start", "end", "duration"])


def stuck_violations(timeline: pd.DataFrame, events: list, tolerance: float = 0.2,
                     dt: float = 0.01) -> int:
    """Spans that outlast their last accepted trigger (or held blow) by too long.

    The flame must never get stuck in a reaction. A span may be long when events keep
    arriving, so the bound is measured from the last event before the span ends -- but
    rejected events do not restart a reaction, so they must not stretch the bound either.
    Events that cannot interrupt the mood they arrive in (for example anything during
    BlownOut, or a GentlePuff during Relighting) are ignored, EXCEPT held blows: breath
    is still on, and `setBlowHeld` can keep an active blow alive even when the event
    itself was rejected.

    `dt` is the replay step. The mood in effect when an event is handled is the row at
    the event's tick: replay emits changes at t + dt, so rows at or before the tick are
    the state BEFORE this tick's events.
    """
    start = float(timeline["t"].iloc[0])
    sustainers = []
    for e in events:
        tick = math.ceil((e.at - 1e-9) / dt) * dt
        mood = mood_at(timeline, max(start, tick + 1e-6))
        if e.hold > 0 or _could_interrupt(e.event, mood):
            sustainers.append(e.at)
    bad = 0
    for _, s in stretches(timeline).iterrows():
        if s["end"] >= timeline["t"].iloc[-1] - 1e-6:
            continue                        # the session ended mid-reaction
        before = [t for t in sustainers if t <= s["end"]]
        if before and s["end"] - before[-1] > LONGEST_REACTION + tolerance:
            bad += 1
    return bad


def sleep_rule_violations(timeline: pd.DataFrame, events: list, tolerance: float = 0.15) -> int:
    """Sleep must come exactly 15 s after the last activity, and only an event may wake it."""
    seg = segments(timeline).reset_index(drop=True)
    times = sorted(e.at for e in events)
    end_of_session = timeline["t"].iloc[-1]
    bad = 0
    for i, r in seg.iterrows():
        if r["mood"] != "Sleepy":
            continue
        # 1. Falling asleep: the Content stretch before it lasted 15 s. (Not when that
        #    Content was only a "stir": an event while asleep shows Content briefly and
        #    then goes straight back to Sleepy, which is the engine's own table.)
        stirred = i > 1 and seg.loc[i - 2, "mood"] == "Sleepy"
        if i > 0 and seg.loc[i - 1, "mood"] == "Content" and not stirred:
            if abs(seg.loc[i - 1, "duration"] - SLEEP_AFTER_SECONDS) > tolerance:
                bad += 1
        # 2. Waking up: only an event ends Sleepy.
        if r["end"] < end_of_session - 1e-6:
            if not any(r["end"] - tolerance <= t <= r["end"] for t in times):
                bad += 1
    return bad


def blown_out_always_relights(timeline: pd.DataFrame) -> int:
    """Count BlownOut spans NOT followed by Relighting (must be 0)."""
    seg = segments(timeline).reset_index(drop=True)
    bad = 0
    for i, r in seg.iterrows():
        if r["mood"] == "BlownOut" and i + 1 < len(seg) and seg.loc[i + 1, "mood"] != "Relighting":
            bad += 1
    return bad
