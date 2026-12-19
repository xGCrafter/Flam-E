"""Seeded random event streams ("a day with Flam-E") for coverage metrics.

The same seed always gives the same session, so every number in the report can
be reproduced exactly.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from . import replay
from .replay import Ev

BLOWS = ("GentlePuff", "HardBlow", "BlowOut")
EVENT_NAMES = ["GentlePuff", "HardBlow", "BlowOut", "Pet", "Notification"]
EVENT_WEIGHTS = [0.35, 0.15, 0.10, 0.20, 0.20]

MEAN_GAP = 5.0                  # seconds between events when someone is around
QUIET_CHANCE = 0.12             # chance of a long quiet gap (nobody around)
QUIET_RANGE = (20.0, 50.0)
HOLD_CHANCE = 0.5               # chance a blow is held (breath kept on)
MEAN_HOLD = 1.2                 # seconds, exponential
MAX_HOLD = 12.0

SESSION_SECONDS = 600.0
SESSION_DT = 0.05               # coarser than the single-event runs (0.01): fast, still plenty exact


def random_session(seed: int, seconds: float = SESSION_SECONDS) -> list[Ev]:
    """One reproducible random session."""
    rng = np.random.default_rng(seed)
    events: list[Ev] = []
    t = float(rng.exponential(MEAN_GAP))
    while t < seconds:
        name = str(rng.choice(EVENT_NAMES, p=EVENT_WEIGHTS))
        strength = round(float(rng.uniform(0.0, 1.0)), 3)
        hold = 0.0
        if name in BLOWS and rng.random() < HOLD_CHANCE:
            hold = round(min(float(rng.exponential(MEAN_HOLD)), MAX_HOLD), 2)
        events.append(Ev(round(t, 3), name, strength, hold))
        if rng.random() < QUIET_CHANCE:
            t += float(rng.uniform(*QUIET_RANGE))
        else:
            t += float(rng.exponential(MEAN_GAP))
    return events


def run_sessions(seeds: list[int], seconds: float = SESSION_SECONDS, dt: float = SESSION_DT,
                 workers: int = 8) -> list[tuple[list[Ev], pd.DataFrame]]:
    """Run many random sessions through the real engine (in parallel)."""
    replay.build()                      # compile once, before the threads start
    sessions = [random_session(s, seconds) for s in seeds]

    def one(events: list[Ev]) -> pd.DataFrame:
        return replay.run(events, end=seconds, dt=dt)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        timelines = list(pool.map(one, sessions))
    return list(zip(sessions, timelines))
