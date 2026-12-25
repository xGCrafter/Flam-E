"""Reads the labeller's CSV exports and turns them into training examples."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from focus import features
from focus.summary import WindowSummary

# The labeller's export columns, in order (Flam-E-labeller Labeling.py COLUMNS).
COLUMNS = [
    "participant", "slot", "start", "end", "app", "app_switches", "key_presses",
    "key_interval_mean", "key_interval_std", "mouse_events", "idle_seconds",
    "scroll_events", "app_category", "site_category", "nudge_recent", "nudge_feedback",
    "session_start", "session_end", "phone", "activity", "label",
]

SAMPLE_EVERY = 60  # seconds between two examples inside a slot
FIRST_SAMPLE = 300  # the first example is this long after a slot starts


@dataclass
class Example:
    person: str
    time: float
    label: int  # 1 to 5, what the person answered
    activity: str  # the tag, only used to slice results, never as a feature
    numbers: dict


def number(text: str, default=None):
    return float(text) if text not in ("", None) else default


def read_rows(paths: Sequence[str | Path]) -> list[dict]:
    """All rows from all files. A file with the wrong columns stops the run with its name."""
    rows: dict[tuple[str, str], dict] = {}
    for path in paths:
        with open(path, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != COLUMNS:
                raise ValueError(f"{path}: columns do not match the labeller export (expected {len(COLUMNS)} columns)")
            for row in reader:
                if not row["label"].isdigit() or not 1 <= int(row["label"]) <= 5:
                    raise ValueError(f"{path}: label must be 1 to 5, got {row['label']!r}")
                rows[(row["participant"], row["start"])] = row  # the same row twice counts once
    return sorted(rows.values(), key=lambda r: (r["participant"], float(r["start"])))


def to_window(row: dict) -> WindowSummary:
    return WindowSummary(
        start=float(row["start"]), end=float(row["end"]), app=row["app"] or None,
        app_switches=int(float(row["app_switches"])), key_presses=int(float(row["key_presses"])),
        key_interval_mean=number(row["key_interval_mean"]), key_interval_std=number(row["key_interval_std"]),
        mouse_events=int(float(row["mouse_events"])), idle_seconds=float(row["idle_seconds"]),
        scroll_events=int(float(row["scroll_events"])), app_category=row["app_category"] or None,
        site_category=row["site_category"] or None,
    )


def build_examples(rows: Sequence[dict]) -> list[Example]:
    """One example per minute inside each answered slot: the last 10 minutes of numbers and the slot's answer."""
    by_person: dict[str, list[dict]] = {}
    for row in rows:
        by_person.setdefault(row["participant"], []).append(row)
    examples: list[Example] = []
    for person, person_rows in by_person.items():
        windows = [to_window(r) for r in person_rows]
        ends = [w.end for w in windows]
        slots: dict[str, list[int]] = {}
        for index, row in enumerate(person_rows):
            slots.setdefault(row["slot"], []).append(index)
        for indexes in slots.values():
            first = windows[indexes[0]].start
            last = windows[indexes[-1]].end
            t = first + FIRST_SAMPLE
            while t <= last:
                # the answer of the last window that ends at or before t
                inside = [i for i in indexes if ends[i] <= t]
                if inside:
                    row = person_rows[inside[-1]]
                    numbers = features.context_features(windows, t)
                    if numbers is not None:
                        examples.append(Example(person, t, int(row["label"]), row["activity"], numbers))
                t += SAMPLE_EVERY
    return examples


def targets(kind: str):
    """Returns (names, function that turns a 1 to 5 answer into a class number)."""
    if kind == "3level":
        return ["low", "mid", "high"], lambda label: 0 if label <= 2 else (1 if label == 3 else 2)
    if kind == "binary":
        return ["not focused", "focused"], lambda label: 1 if label >= 4 else 0
    raise ValueError("target must be 3level or binary")
