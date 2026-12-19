"""Labeling tool. Run it in its own terminal next to the logger."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import datetime
from typing import Callable, TextIO

from focus import store

from tools.labeller import Labeling
from tools.labeller.Labeling import Slot

RUBRIC = (
    "1 = barely working, constantly distracted   3 = on and off   "
    "5 = locked in, no urge to switch"
)


def fmt_slot(slot: Slot) -> str:
    a = datetime.fromtimestamp(slot.start)
    b = datetime.fromtimestamp(slot.end)
    return f"{a:%a %H:%M}-{b:%H:%M}"


def ask(
    conn,
    slots: list[Slot],
    input_fn: Callable[[str], str],
    clock: Callable[[], float],
    out: TextIO,
) -> str:
    """Interactive loop over pending slots, newest first. Returns 'done' or 'quit'."""
    shown = clock()
    idx = 0
    result = "done"
    while idx < len(slots):
        slot = slots[idx]
        print(f"\nHow focused were you {fmt_slot(slot)}?  ({RUBRIC})", file=out)
        try:
            raw = input_fn("[1-5, s skip, u undo, l older, q quit] > ").strip().lower()
        except EOFError:
            result = "quit"
            break
        if raw in {"1", "2", "3", "4", "5"}:
            n = Labeling.apply_label(conn, slot, int(raw), clock())
            print(f"Saved {raw} for {n} windows.", file=out)
            break
        if raw == "s":
            Labeling.apply_label(conn, slot, None, clock())
            print("Skipped.", file=out)
            break
        if raw == "u":
            undone = Labeling.undo_last(conn)
            print(f"Undid {fmt_slot(undone)}." if undone else "Nothing to undo.", file=out)
            if undone:
                slots.insert(idx, undone)
            continue
        if raw == "l":
            if idx + 1 < len(slots):
                idx += 1
            else:
                print("No older unlabeled periods.", file=out)
            continue
        if raw == "q":
            result = "quit"
            break
        print("Please type 1-5, s, u, l or q.", file=out)
    Labeling.record_prompt(conn, shown, max(shown, clock()))
    return result


def notify(slot: Slot) -> None:
    """macOS notification. Silent failure on other systems."""
    msg = f"How focused were you {fmt_slot(slot)}? Answer in the label terminal."
    script = f'display notification "{msg}" with title "Flam-E"'
    try:
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass


def print_status(conn, every: float, out: TextIO = sys.stdout) -> None:
    s = Labeling.status(conn, time.time(), every)
    print(f"Labeled periods: {s['slots_labeled']}  skipped: {s['slots_skipped']}  "
          f"waiting: {s['slots_pending']}", file=out)
    print(f"Labeled time: {s['labeled_hours']:.1f} h  "
          f"({s['labeled_windows']} of {s['total_windows']} windows)", file=out)
    print("Score counts (periods): " +
          "  ".join(f"{k}:{v}" for k, v in s["by_score"].items()), file=out)
    if s["slots_labeled"] and max(s["by_score"].values()) > 0.6 * s["slots_labeled"]:
        print("Note: one score is over 60% of your labels. A classifier can then look "
              "good by always guessing it. Use the full 1-5 range honestly.", file=out)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Flam-E labeling (Phase 5b)")
    p.add_argument("--db", default="data/focus.sqlite")
    p.add_argument("--every", type=float, default=15.0, help="minutes per label period")
    p.add_argument("--check", type=float, default=30.0, help="seconds between checks")
    p.add_argument("--no-notify", action="store_true", help="no macOS notification")
    p.add_argument("--status", action="store_true", help="show progress and exit")
    p.add_argument("--export", metavar="CSV", help="write labeled windows to a CSV and exit")
    p.add_argument("--participant", help="short id for --export, e.g. sam (letters, digits, _ -)")
    p.add_argument("--keep-apps", action="store_true", help="include app names in the export")
    p.add_argument("--merge", nargs="+", metavar="CSV", help="merge exports into one CSV")
    p.add_argument("-o", "--out", help="output file for --merge")
    args = p.parse_args(argv)
    if args.every <= 0 or args.check <= 0:
        p.error("--every and --check must be greater than 0")
    if args.export and not args.participant:
        p.error("--export needs --participant")
    if args.merge and not args.out:
        p.error("--merge needs -o OUT.csv")
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    every = args.every * 60.0

    if args.merge:
        n = Labeling.merge_csvs(args.merge, args.out)
        print(f"Merged {len(args.merge)} files into {args.out} ({n} rows).")
        return

    conn = store.connect(args.db)
    try:
        if args.status:
            print_status(conn, every)
            return
        if args.export:
            rows = Labeling.export_rows(conn, args.participant, every, args.keep_apps)
            Labeling.write_csv(args.export, rows)
            print(f"Wrote {len(rows)} labeled windows to {args.export}. "
                  f"Open it and check it before you send it.")
            return

        print(f"Labeling every {args.every:g} min from {args.db}. Ctrl+C to stop.")
        print("Keep the logger running (python -m focus.run) in another terminal.")
        seen: set[float] = set()
        try:
            while True:
                pending = Labeling.pending_slots(conn, time.time(), every)
                if pending and pending[0].start not in seen:
                    seen.update(s.start for s in pending)
                    if not args.no_notify:
                        notify(pending[0])
                    if ask(conn, pending, input, time.time, sys.stdout) == "quit":
                        break
                time.sleep(args.check)
        except KeyboardInterrupt:
            print("\nStopped.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
