"""Build and run the C++ replay tool (the REAL engine) and load its output.

The simulator never re-implements the engine in Python. It writes an event
script, runs engine/tools/replay.cpp, and reads back the mood timeline.
"""
from __future__ import annotations

import io
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SOURCES = [ROOT / "engine" / "src" / "engine.cpp", ROOT / "engine" / "tools" / "replay.cpp"]
BUILD_DIR = Path(__file__).resolve().parent / ".build"
BINARY = BUILD_DIR / "replay"

EVENTS = ["GentlePuff", "HardBlow", "BlowOut", "Pet", "Notification"]
MOODS = ["Content", "Happy", "Curious", "Scared", "Frustrated", "Sleepy", "BlownOut", "Relighting"]


@dataclass(frozen=True)
class Ev:
    """One scripted input: an event at a time, with blow strength and hold."""
    at: float
    event: str
    strength: float = 0.5
    hold: float = 0.0       # seconds the blow is held (breath on) from 'at'


def build(force: bool = False) -> Path:
    """Compile the replay tool if it is missing or older than its sources."""
    newest = max(p.stat().st_mtime for p in SOURCES + list((ROOT / "engine" / "include").rglob("*.h")))
    if not force and BINARY.exists() and BINARY.stat().st_mtime >= newest:
        return BINARY
    compiler = next((c for c in ("c++", "g++", "clang++") if shutil.which(c)), None)
    if compiler is None:
        raise RuntimeError("no C++ compiler found (c++, g++ or clang++)")
    BUILD_DIR.mkdir(exist_ok=True)
    cmd = [compiler, "-std=c++17", "-O2", "-I", str(ROOT / "engine" / "include"),
           *map(str, SOURCES), "-o", str(BINARY)]
    subprocess.run(cmd, check=True)
    return BINARY


def to_script(events: list[Ev]) -> str:
    lines = ["# at\tevent\tstrength\thold"]
    lines += [f"{e.at}\t{e.event}\t{e.strength}\t{e.hold}" for e in events]
    return "\n".join(lines) + "\n"


def run(events: list[Ev], end: float | None = None, dt: float = 0.01) -> pd.DataFrame:
    """Replay the events through the real engine. Returns columns: t, mood.

    One row at the start, one at every mood change, one at the end.
    """
    cmd = [str(build()), "--dt", str(dt)]
    if end is not None:
        cmd += ["--end", str(end)]
    done = subprocess.run(cmd, input=to_script(events), capture_output=True, text=True, check=True)
    return pd.read_csv(io.StringIO(done.stdout))
