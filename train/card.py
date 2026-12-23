"""Writes the model card: plain results, including where the model is weak."""

from __future__ import annotations

import numpy as np

from focus import features

SHIPPED = "logistic regression"
HAND = "hand rules"


def percent(x: float) -> str:
    return f"{100 * x:.0f}%"


def top_features(model, count: int = 8) -> list[tuple[str, float]]:
    coef = model.named_steps["logisticregression"].coef_
    weight = np.abs(coef).mean(axis=0)
    order = np.argsort(weight)[::-1][:count]
    return [(features.FEATURE_NAMES[i], float(weight[i])) for i in order]


def write_card(path, report: dict, same_people: dict, activity: dict, model, target: str,
               synthetic: bool, class_counts: dict) -> str:
    names = report["names"]
    results = report["results"]
    people = report["people"]
    shipped = results[SHIPPED]
    hand = results[HAND]
    wins = sum(1 for p in people if shipped["per_person"][p] > hand["per_person"][p])
    gain = shipped["accuracy"] - hand["accuracy"]
    lines = ["# Flam-E focus model card", ""]
    if synthetic:
        lines += ["> **These numbers come from made-up people.** They only show the code works. "
                  "Real CSVs are needed to learn anything about real focus.", ""]
    lines += [
        f"Target: **{target}** ({', '.join(names)}). {len(people)} people, {report['examples']} examples "
        f"(one per minute of answered time, each looking at the previous 10 minutes).",
        "",
        "Answers in the data: " + ", ".join(f"{k} {v}" for k, v in class_counts.items()) + ".",
        "",
        "## Tested on people the model has never seen",
        "",
        "Each person is predicted by a model trained on everyone else.",
        "",
        "| Model | Accuracy | Balanced accuracy | Macro F1 |",
        "|---|---|---|---|",
    ]
    for name, r in results.items():
        lines.append(f"| {name} | {percent(r['accuracy'])} | {percent(r['balanced_accuracy'])} | {r['macro_f1']:.2f} |")
    lines += [
        "",
        f"The shipped model ({SHIPPED}) is {gain * 100:+.0f} points against hand rules, "
        f"and better for {wins} of {len(people)} people.",
        "",
        "## Why testing on strangers matters",
        "",
        "If the same person is on both sides of the split, the numbers look better than they are:",
        "",
        "| Model | Same people in train and test | Strangers |",
        "|---|---|---|",
    ]
    for name, value in same_people.items():
        lines.append(f"| {name} | {percent(value)} | {percent(results[name]['accuracy'])} |")
    spread = sorted(shipped["per_person"].values())
    lines += [
        "",
        f"## How much it varies by person ({SHIPPED})",
        "",
        f"Lowest {percent(spread[0])}, middle {percent(spread[len(spread) // 2])}, highest {percent(spread[-1])}. "
        "A big gap here means people are different enough that a small per-person adjustment would help.",
        "",
        "## Confusion matrix (rows are what people said, columns are what the model guessed)",
        "",
        "| | " + " | ".join(names) + " |",
        "|---|" + "---|" * len(names),
    ]
    for name, row in zip(names, shipped["confusion"]):
        lines.append(f"| {name} | " + " | ".join(str(v) for v in row) + " |")
    lines += ["", "## By activity tag", "", "| Activity | Examples | Accuracy |", "|---|---|---|"]
    for name, r in activity.items():
        lines.append(f"| {name} | {r['examples']} | {percent(r['accuracy'])} |")
    lines += ["", "## What the model looks at most", ""]
    for name, weight in top_features(model):
        lines.append(f"- {name} ({weight:.2f})")
    lines += [
        "",
        "## Limits",
        "",
        f"- Only {len(people)} people. With few people, the numbers move a lot when one person is added or removed.",
        "- Answers are the person's own feeling, given for a 15 to 20 minute block, so some are simply off.",
        "- Time away from the computer (paper reading, handwriting) shows no input. See the AFK and reading rows above.",
        "- Hour of day is not used, because the CSV has no time zone.",
        "",
    ]
    text = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return text


def headline(report: dict) -> str:
    r = report["results"]
    return (f"strangers: {SHIPPED} {percent(r[SHIPPED]['accuracy'])}, hand rules {percent(r[HAND]['accuracy'])}, "
            f"most common answer {percent(r['always the most common answer']['accuracy'])}")
