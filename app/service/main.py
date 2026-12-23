"""Start the engine: python -m app.service.main --db path/to/focus.sqlite [--demo]

The Electron window runs this as a child process and talks to it over stdin and stdout.
"""

from __future__ import annotations

import argparse
import sys
import time

from app.service import bridge, demo
from app.service.engine import Engine
from app.service.task_set import TaskSet
from focus import store
from focus.sampler import FocusSampler, InputRecorder


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Flam-E engine")
    parser.add_argument("--db", default="data/focus.sqlite", help="SQLite file")
    parser.add_argument("--demo", action="store_true", help="fake activity, no permissions needed")
    parser.add_argument("--model", default=None, help="model.json from train/run.py; without it the rules decide")
    parser.add_argument("--window", type=float, default=5.0, help="seconds per row")
    return parser.parse_args(argv)


def load_sources():
    if sys.platform == "darwin":
        from focus import sources_macos
        return sources_macos
    if sys.platform == "win32":
        from focus import sources_windows
        return sources_windows
    return None


def main() -> None:
    args = parse_args()
    conn = store.connect(args.db)
    listeners = []
    task_set = TaskSet()
    if args.demo:
        sampler = demo.DemoSampler(time.time)
    else:
        sources = load_sources()
        if sources is None:
            print("Flam-E can read the keyboard on macOS and Windows only. Use --demo to try it.", file=sys.stderr)
            sys.exit(2)
        recorder = InputRecorder()
        listeners = sources.start_input_listeners(recorder)
        sampler = FocusSampler(
            recorder,
            sources.frontmost_app,
            time.time,
            context_source=sources.window_context_for,
            context_hook=task_set.observe,
        )
    brain = None
    if args.model:
        from app.service import learned
        brain = learned.LearnedClassifier(learned.load(args.model))
    engine = Engine(conn, sampler, time.time, classifier=brain, window_seconds=args.window,
                    task_set=task_set)
    try:
        bridge.run_forever(engine)
    finally:
        try:
            engine.shutdown()
        except Exception:
            pass
        for listener in listeners:
            try:
                listener.stop()
            except Exception:
                pass
        conn.close()


if __name__ == "__main__":
    main()
