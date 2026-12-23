"""Makes pretend labeller CSVs so the harness can be tested before real data arrives.

The people and their habits are invented. A model that scores well on this only proves the
code works, not that Flam-E can tell focus from drifting. Real CSVs are what tell us that.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

from train.data import COLUMNS

SLOT_SECONDS = 900
WINDOW = 5
START = 1_766_000_000.0  # a Monday morning, the exact date does not matter

# state: (typing chance, scroll chance, mouse chance, switch chance, idle chance, site word, app word, answers)
STATES = {
    "deep": (0.75, 0.05, 0.35, 0.02, 0.03, None, "work", (4, 5)),
    "steady": (0.5, 0.15, 0.45, 0.05, 0.1, None, "work", (3, 4)),
    "reading": (0.04, 0.35, 0.3, 0.02, 0.5, "reference", "web", (4, 5)),
    "paper": (0.0, 0.0, 0.01, 0.0, 0.97, None, "work", (4, 5)),  # reading a book: AFK
    "scrolling": (0.05, 0.85, 0.5, 0.05, 0.05, "social", "web", (1, 2)),
    "video": (0.02, 0.03, 0.08, 0.01, 0.6, "video", "web", (1, 2)),
    "chatting": (0.35, 0.05, 0.3, 0.25, 0.1, None, "chat", (2, 3)),
    "hopping": (0.2, 0.2, 0.5, 0.6, 0.05, "web", "web", (2, 3)),
}
ACTIVITY_FOR = {
    "deep": "coding", "steady": "writing", "reading": "reading", "paper": "afk",
    "scrolling": "browsing", "video": "watching", "chatting": "chatting", "hopping": "browsing",
}
WEIGHTS = {"deep": 3, "steady": 3, "reading": 1.5, "paper": 0.8, "scrolling": 2, "video": 1.5,
           "chatting": 1.5, "hopping": 1.2}
APPS = {"work": ["Code", "Terminal", "Notes"], "web": ["Chrome"], "chat": ["Slack", "WhatsApp"]}


def make_person(rng: random.Random) -> dict:
    return {
        "typing": rng.uniform(0.7, 1.3),  # how much this person types
        "scroll": rng.uniform(0.7, 1.3),
        "idle": rng.uniform(0.8, 1.3),
        "bias": rng.choice([-1, 0, 0, 0, 1]),  # some people answer a point lower or higher
        "mood_noise": rng.uniform(0.05, 0.2),  # how often an answer is just off
    }


def make_window(rng: random.Random, person: dict, state: str, t: float, app: str, last_input: float):
    typing, scroll, mouse, switch, idle, site, app_word, _ = STATES[state]
    gap_idle = rng.random() < min(0.98, idle * person["idle"])
    keys = 0
    if not gap_idle and rng.random() < min(0.95, typing * person["typing"]):
        keys = max(1, int(rng.gauss(14, 6) * (person["typing"] if state in ("deep", "steady") else 0.5)))
    scrolls = int(rng.gauss(12, 5)) if (not gap_idle and rng.random() < min(0.95, scroll * person["scroll"])) else 0
    mouse_events = int(rng.gauss(40, 15)) if (not gap_idle and rng.random() < mouse) else 0
    switches = 1 if rng.random() < switch else 0
    if keys or scrolls or mouse_events:
        last_input = t + WINDOW - rng.random() * 2
    idle_seconds = round(max(0.0, t + WINDOW - last_input), 2)
    gap = round(rng.uniform(0.12, 0.45), 3) if keys > 1 else ""
    return {
        "start": t, "end": t + WINDOW, "app": app, "app_switches": switches, "key_presses": keys,
        "key_interval_mean": gap, "key_interval_std": round(rng.uniform(0.05, 0.3), 3) if keys > 1 else "",
        "mouse_events": mouse_events, "idle_seconds": idle_seconds, "scroll_events": max(0, scrolls),
        "app_category": app_word, "site_category": site or "",
    }, last_input


def make_person_rows(name: str, rng: random.Random, slots: int) -> list[dict]:
    person = make_person(rng)
    rows = []
    t = START + rng.randint(0, 5) * 86400
    last_input = t
    states = list(WEIGHTS)
    weights = [WEIGHTS[s] for s in states]
    for slot_number in range(slots):
        if slot_number % 8 == 0:
            t += 3 * 3600 + rng.randint(0, 3600)  # a new sitting
        slot_start = t
        parts = rng.choices(states, weights, k=rng.choice([1, 1, 2]))  # most slots are one thing
        answer = rng.choice(STATES[parts[0]][7])
        if rng.random() < person["mood_noise"]:
            answer = rng.randint(1, 5)
        answer = min(5, max(1, answer + person["bias"]))
        activity = ACTIVITY_FOR[parts[0]]
        app = rng.choice(APPS[STATES[parts[0]][6]])
        for index in range(SLOT_SECONDS // WINDOW):
            state = parts[min(len(parts) - 1, index * len(parts) // (SLOT_SECONDS // WINDOW))]
            window, last_input = make_window(rng, person, state, t, app, last_input)
            window.update({"participant": name, "slot": f"{slot_start:.0f}", "nudge_recent": 0,
                           "nudge_feedback": "", "session_start": f"{slot_start - 900:.0f}",
                           "session_end": "", "phone": 0, "activity": activity, "label": answer})
            rows.append(window)
            t += WINDOW
    return rows


def write_people(folder: str | Path, people: int = 8, slots: int = 40, seed: int = 1) -> list[Path]:
    """Writes one CSV per person into the folder and returns their paths."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    paths = []
    for number in range(people):
        name = f"P{number + 1:02d}"
        rows = make_person_rows(name, rng, slots)
        path = folder / f"FlamE-{name}-week.csv"
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        paths.append(path)
    return paths
