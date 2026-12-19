"""Run the focus sensor: python -m focus.run --db data/focus.sqlite

Stops on Ctrl+C. Writes one row per window (default 5 s) to a local SQLite file.
"""

from __future__ import annotations

import argparse
import sys
import time

from focus import store
from focus.sampler import FocusSampler, InputRecorder, NoInputWatchdog


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Flam-E focus sensor (Phase 5)")
    parser.add_argument("--db", default="data/focus.sqlite", help="SQLite file to write")
    parser.add_argument("--window", type=float, default=5.0, help="seconds per row (> 0)")
    args = parser.parse_args(argv)
    if args.window <= 0:
        parser.error("--window must be greater than 0")
    return args


def main() -> None:
    args = parse_args()

    from focus import sources_macos  # macOS only; see sources_macos.py

    recorder = InputRecorder()
    listeners = sources_macos.start_input_listeners(recorder)
    sampler = FocusSampler(recorder, sources_macos.frontmost_app, time.time)
    conn = store.connect(args.db)
    print(f"Logging to {args.db} every {args.window:g} s. Ctrl+C to stop.")

    watchdog = NoInputWatchdog()
    next_tick = time.time() + args.window
    try:
        while True:
            sampler.poll_app()
            now = time.time()
            if now >= next_tick:
                row = sampler.tick()
                store.insert(conn, row)
                if watchdog.observe(row):
                    print(
                        "focus: no key or mouse events for a while. If you have been using the "
                        "computer, grant Accessibility and Input Monitoring to this terminal "
                        "(System Settings > Privacy & Security), then restart the terminal.",
                        file=sys.stderr,
                    )
                # Keep the 5 s grid when on time. After Mac sleep or a long pause (a full
                # window or more behind), restart from now so we do not emit a burst of
                # tiny catch-up windows.
                next_tick = next_tick + args.window if now - next_tick < args.window else now + args.window
            # Sleep only until the next poll or tick, so windows are not late by up to 1 s.
            time.sleep(min(1.0, max(0.01, next_tick - time.time())))
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        for listener in listeners:
            listener.stop()  # type: ignore[attr-defined]
        conn.close()


if __name__ == "__main__":
    main()
