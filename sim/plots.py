"""Matplotlib figures for the simulator. All save a PNG and return its path."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import metrics
from .replay import EVENTS, MOODS, Ev

MOOD_COLORS = {
    "Content": "#ff9e33", "Happy": "#ffc644", "Curious": "#7fd4f5", "Scared": "#c8a2ff",
    "Frustrated": "#d31e15", "Sleepy": "#7d000b", "BlownOut": "#555555", "Relighting": "#ff5320",
}
BG = "#1a1a1a"
FG = "#dddddd"


def _style(ax):
    ax.set_facecolor(BG)
    ax.tick_params(colors=FG)
    for side in ax.spines.values():
        side.set_color("#555555")
    ax.xaxis.label.set_color(FG)
    ax.yaxis.label.set_color(FG)
    ax.title.set_color(FG)


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130, facecolor=BG, bbox_inches="tight")
    plt.close(fig)
    return path


def mood_timeline(timeline: pd.DataFrame, events: list[Ev], path: Path, title: str = "Mood timeline") -> Path:
    """Coloured bands for each mood, a strip for blows being held, event markers."""
    seg = metrics.segments(timeline)
    fig, ax = plt.subplots(figsize=(12, 2.8))
    _style(fig.gca())
    for _, r in seg.iterrows():
        ax.barh(1, r["duration"], left=r["start"], height=0.8, color=MOOD_COLORS[r["mood"]], edgecolor=BG)
        if r["duration"] > 2.4:
            dark = r["mood"] in ("Sleepy", "Frustrated", "BlownOut")
            ax.text(r["start"] + r["duration"] / 2, 1, r["mood"], ha="center", va="center",
                    fontsize=8, color="white" if dark else "black")
    for k, e in enumerate(events):
        if e.hold > 0:
            ax.barh(0.35, e.hold, left=e.at, height=0.25, color="#9ad1ff", edgecolor=BG)
        ax.axvline(e.at, color="white", lw=0.6, alpha=0.6)
        label = e.event if e.event in ("Pet", "Notification") else f"{e.event}\n{e.strength:.2f}"
        ax.text(e.at + 0.1, 1.5 + 0.38 * (k % 2), label, rotation=0, fontsize=6.5, color=FG, va="bottom")
    ax.set_ylim(0.15, 2.5)
    ax.set_yticks([0.35, 1])
    ax.set_yticklabels(["blow held", "mood"])
    ax.set_xlabel("seconds")
    ax.set_title(title)
    return _save(fig, path)


def strength_sweep(data: dict[str, pd.DataFrame], path: Path) -> Path:
    """Reaction length vs blow strength for each blow; dashed = the rule 0.6+0.8*s."""
    fig, ax = plt.subplots(figsize=(6.5, 4))
    _style(ax)
    colors = {"GentlePuff": "#ffc644", "HardBlow": "#d31e15", "BlowOut": "#7fd4f5"}
    for name, df in data.items():
        ax.plot(df["strength"], df["measured"], "o", color=colors[name], label=f"{name} (measured)")
        ax.plot(df["strength"], df["expected"], "--", color=colors[name], alpha=0.7)
    ax.set_xlabel("blow strength")
    ax.set_ylabel("reaction length (s)")
    ax.set_title("Reaction length vs strength (dashed = 0.6 + 0.8 x strength)")
    ax.legend(facecolor=BG, labelcolor=FG, edgecolor="#555555", fontsize=8)
    ax.grid(color="#333333")
    return _save(fig, path)


def held_sweep(df: pd.DataFrame, path: Path) -> Path:
    """Reaction length vs how long the blow is held (GentlePuff, strength 0.5)."""
    fig, ax = plt.subplots(figsize=(6.5, 4))
    _style(ax)
    ax.plot(df["hold"], df["measured"], "o", color="#ffc644", label="measured")
    ax.step(df["hold"], df["expected"], where="post", color="#ffffff", alpha=0.5, label="rule")
    ax.axhline(2.6, color="#888888", ls=":", lw=0.8)
    ax.axhline(8.6, color="#888888", ls=":", lw=0.8)
    ax.text(0.2, 2.7, "base 2.6 s", color=FG, fontsize=7)
    ax.text(0.2, 8.7, "8 s cap + 0.6 s tail", color=FG, fontsize=7)
    ax.set_xlabel("seconds the blow is held")
    ax.set_ylabel("reaction length (s)")
    ax.set_title("Holding a blow")
    ax.legend(facecolor=BG, labelcolor=FG, edgecolor="#555555", fontsize=8)
    ax.grid(color="#333333")
    return _save(fig, path)


def priority_matrix(interrupts: pd.DataFrame, expected: pd.DataFrame, path: Path) -> Path:
    """Rows: the event already playing. Columns: the event arriving 0.5 s later."""
    fig, ax = plt.subplots(figsize=(6.2, 4.6))
    _style(ax)
    grid = interrupts.to_numpy(dtype=float)
    ax.imshow(grid, cmap="RdYlGn", vmin=-0.3, vmax=1.3, aspect="auto")
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            ok = interrupts.iloc[i, j] == expected.iloc[i, j]
            word = "interrupts" if interrupts.iloc[i, j] else "ignored"
            ax.text(j, i, word + ("" if ok else "\n(!) unexpected"), ha="center", va="center", fontsize=8, color="black")
    ax.set_xticks(range(len(EVENTS)))
    ax.set_xticklabels(EVENTS, rotation=25, ha="right")
    ax.set_yticks(range(len(EVENTS)))
    ax.set_yticklabels(EVENTS)
    ax.set_xlabel("arrives second")
    ax.set_ylabel("already playing")
    ax.set_title("Does the second event interrupt the first?")
    return _save(fig, path)


def reaction_table(table: pd.DataFrame, path: Path) -> Path:
    """The engine's reaction table as measured: event x (awake, asleep)."""
    fig, ax = plt.subplots(figsize=(9, 3.6))
    fig.patch.set_facecolor(BG)
    ax.axis("off")
    cells = [[r.event, r.start, r.shows, r.settles, f"{r.seconds:.2f}"] for r in table.itertuples()]  # start = awake/asleep
    t = ax.table(cellText=cells, colLabels=["event", "while", "shows", "then", "seconds"], loc="center", cellLoc="center")
    t.auto_set_font_size(False)
    t.set_fontsize(8)
    t.scale(1, 1.25)
    for (row, col), cell in t.get_celld().items():
        cell.set_edgecolor("#555555")
        cell.set_facecolor("#2a2a2a" if row else "#444444")
        cell.get_text().set_color(FG)
        if row and col in (2, 3):
            cell.set_facecolor(MOOD_COLORS.get(cells[row - 1][col], "#2a2a2a"))
            cell.get_text().set_color("black")
    ax.set_title("Reaction table (measured on the real engine, default strength)", color=FG)
    return _save(fig, path)


def mood_share(share: pd.Series, reach: pd.Series, path: Path) -> Path:
    """Left: share of time per mood. Right: share of sessions that reach each mood."""
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 3.8))
    for ax in (a, b):
        _style(ax)
    order = [m for m in MOODS if m in share.index or m in reach.index]
    colors = [MOOD_COLORS[m] for m in order]
    a.bar(order, [100 * share.get(m, 0.0) for m in order], color=colors)
    a.set_ylabel("% of time")
    a.set_title("Where the time goes (random sessions)")
    b.bar(order, [100 * reach.get(m, 0.0) for m in order], color=colors)
    b.set_ylabel("% of sessions")
    b.set_ylim(0, 105)
    b.set_title("How many sessions reach each mood")
    for ax in (a, b):
        ax.tick_params(axis="x", rotation=35)
        ax.grid(axis="y", color="#333333")
    return _save(fig, path)


def stretch_hist(durations: np.ndarray, path: Path) -> Path:
    """How long Flam-E stays in a reaction before returning to rest."""
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    _style(ax)
    ax.hist(durations, bins=np.arange(0, max(durations.max(), 12) + 1, 0.5), color="#ffc644", edgecolor=BG)
    ax.axvline(8.6 + 1.5, color="#ffffff", ls=":", lw=0.8)
    ax.text(8.6 + 1.6, ax.get_ylim()[1] * 0.9, "longest single\nreaction", color=FG, fontsize=7)
    ax.set_xlabel("seconds away from Content / Sleepy")
    ax.set_ylabel("count")
    ax.set_title("How long reactions last (back-to-back reactions merge)")
    ax.grid(axis="y", color="#333333")
    return _save(fig, path)
