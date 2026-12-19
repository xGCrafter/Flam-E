"""Run every scenario on the real engine and write the plots.

    python -m sim.run_all [--out docs/preview]

Needs: pandas, matplotlib. Builds engine/tools/replay.cpp on first run.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from . import metrics, plots, random_sessions, replay, report, scenarios
from .replay import EVENTS, Ev

PRIORITY = {"BlowOut": 3, "HardBlow": 2, "Pet": 1, "Notification": 1, "GentlePuff": 0}
BASE_HOLD = {"GentlePuff": 2.6, "HardBlow": 2.6, "BlowOut": 4.0}
RELIGHT_SECONDS = 1.5       # a blow-out relights for 1.5 s after the BlownOut stage
EXTRA = {"GentlePuff": 0.0, "HardBlow": 0.0, "BlowOut": RELIGHT_SECONDS}


def blow_scale(strength: float) -> float:
    """Mirror of the engine rule, used only as the EXPECTED line in plots/tests."""
    return 0.6 + 0.8 * min(1.0, max(0.0, strength))


def measure_reaction_table() -> pd.DataFrame:
    rows = []
    for start, make in (("awake", scenarios.reaction_table_awake), ("asleep", scenarios.reaction_table_asleep)):
        for event in EVENTS:
            evs = make(event)
            at = evs[0].at
            tl = replay.run(evs, end=at + 25)
            length = metrics.reaction_length(tl, at)
            rows.append({
                "event": event, "start": start,
                "shows": metrics.mood_at(tl, at + 0.05),
                "settles": metrics.mood_at(tl, at + (length or 0) + 0.05),
                "seconds": length or 0.0,
            })
    return pd.DataFrame(rows)


def measure_strength_sweep() -> dict[str, pd.DataFrame]:
    strengths = [round(x, 3) for x in np.linspace(0, 1, 9)]
    out = {}
    for event in ("GentlePuff", "HardBlow", "BlowOut"):
        rows = []
        for s, evs in zip(strengths, scenarios.strength_sweep(event, strengths)):
            tl = replay.run(evs, end=20)
            rows.append({"strength": s, "measured": metrics.reaction_length(tl, 1.0),
                         "expected": BASE_HOLD[event] * blow_scale(s) + EXTRA[event]})
        out[event] = pd.DataFrame(rows)
    return out


def expected_held_length(hold: float, base: float = 2.6, cap: float = 8.0, tail: float = 0.6) -> float:
    if hold <= base:
        return base
    return min(hold, cap) + tail


def measure_held_sweep() -> pd.DataFrame:
    holds = [0.2, 0.5, 1, 2, 2.6, 3, 4, 5, 6, 8, 9, 12]
    rows = []
    for h, evs in zip(holds, scenarios.held_sweep("GentlePuff", holds)):
        tl = replay.run(evs, end=40)
        rows.append({"hold": h, "measured": metrics.reaction_length(tl, 1.0), "expected": expected_held_length(h)})
    return pd.DataFrame(rows)


def measure_priority_matrix() -> tuple[pd.DataFrame, pd.DataFrame]:
    interrupts = pd.DataFrame(False, index=EVENTS, columns=EVENTS)
    expected = pd.DataFrame(False, index=EVENTS, columns=EVENTS)
    for first in EVENTS:
        alone = metrics.reaction_length(replay.run([Ev(1.0, first)], end=20), 1.0)
        for second in EVENTS:
            tl = replay.run(scenarios.priority_pair(first, second), end=25)
            with_second = metrics.reaction_length(tl, 1.0)
            interrupts.loc[first, second] = bool(abs(with_second - alone) > 0.05)
            expected.loc[first, second] = PRIORITY[second] > PRIORITY[first]
    return interrupts, expected


def measure_fixed_events_error() -> float:
    """Pet / Notification must ignore strength: worst difference between strength 0 and 1."""
    worst = 0.0
    for event in ("Pet", "Notification"):
        lo = metrics.reaction_length(replay.run([Ev(1.0, event, 0.0)], end=15), 1.0)
        hi = metrics.reaction_length(replay.run([Ev(1.0, event, 1.0)], end=15), 1.0)
        worst = max(worst, abs(lo - hi))
    return worst


def measure_random_sessions(n: int) -> dict:
    """Run n seeded random sessions and compute the coverage and invariant metrics."""
    runs = random_sessions.run_sessions(list(range(n)))
    share = pd.Series(0.0, index=replay.MOODS)
    reached = pd.Series(0.0, index=replay.MOODS)
    stuck = sleep_bad = relight_bad = asleep = n_events = 0
    spans = []
    for events, tl in runs:
        ts = metrics.time_share(tl)
        for mood, secs in ts.items():
            share[mood] += secs
            reached[mood] += 1
        stuck += metrics.stuck_violations(tl, events, dt=random_sessions.SESSION_DT)
        sleep_bad += metrics.sleep_rule_violations(tl, events)
        relight_bad += metrics.blown_out_always_relights(tl)
        asleep += int(metrics.sleep_time(tl) is not None)
        n_events += len(events)
        spans += list(metrics.stretches(tl)["duration"])
    total = share.sum()
    spans = np.array(spans)
    return {
        "n": n, "minutes": random_sessions.SESSION_SECONDS / 60, "hours": total / 3600, "events": n_events,
        "share": share / total, "reach": reached / n, "spans": spans,
        "stuck_bad": stuck, "sleep_bad": sleep_bad, "relight_bad": relight_bad,
        "asleep_share": asleep / n,
        "stretch_median": float(np.median(spans)), "stretch_p99": float(np.percentile(spans, 99)),
        "stretch_max": float(spans.max()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(replay.ROOT / "docs" / "preview"))
    parser.add_argument("--sessions", type=int, default=1000, help="number of random sessions")
    args = parser.parse_args()
    out = Path(args.out)
    replay.build()

    # Single-event plots
    session = scenarios.demo_session()
    plots.mood_timeline(replay.run(session, end=55), session, out / "sim_mood_timeline.png",
                        "Mood timeline: the demo's varied-blow session, then idle until asleep")
    sweep = measure_strength_sweep()
    plots.strength_sweep(sweep, out / "sim_strength_sweep.png")
    held = measure_held_sweep()
    plots.held_sweep(held, out / "sim_held_sweep.png")
    inter, exp = measure_priority_matrix()
    plots.priority_matrix(inter, exp, out / "sim_priority_matrix.png")
    plots.reaction_table(measure_reaction_table(), out / "sim_reaction_table.png")

    # Random sessions
    print(f"running {args.sessions} random sessions ...")
    rs = measure_random_sessions(args.sessions)
    plots.mood_share(rs["share"], rs["reach"], out / "sim_mood_share.png")
    plots.stretch_hist(rs["spans"], out / "sim_stretch_hist.png")

    # Report
    idle_tl = replay.run(scenarios.idle_only(), end=30)
    results = {
        "strength_err": max((df["measured"] - df["expected"]).abs().max() for df in sweep.values()),
        "hold_err": (held["measured"] - held["expected"]).abs().max(),
        "fixed_err": measure_fixed_events_error(),
        "priority_bad": int((inter != exp).to_numpy().sum()),
        "sleep_time": metrics.sleep_time(idle_tl),
        "sleep_bad": rs["sleep_bad"], "stuck_bad": rs["stuck_bad"], "relight_bad": rs["relight_bad"],
        "n": rs["n"], "minutes": rs["minutes"], "hours": rs["hours"], "events": rs["events"],
        "mood_table": [(m, rs["share"][m], rs["reach"][m]) for m in replay.MOODS],
        "moods_reached": int((rs["reach"] > 0).sum()),
        "asleep_share": rs["asleep_share"],
        "stretch_median": rs["stretch_median"], "stretch_p99": rs["stretch_p99"], "stretch_max": rs["stretch_max"],
    }
    path = report.write(replay.ROOT / "sim" / "REPORT.md", results)
    print("wrote 7 plots to", out)
    print("wrote", path)
    failed = [k for k in ("priority_bad", "sleep_bad", "stuck_bad", "relight_bad") if results[k]]
    print("violations:", failed or "none")


if __name__ == "__main__":
    main()
