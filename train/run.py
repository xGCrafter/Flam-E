"""Train and test on the labeller's CSV files.

    python -m train.run --csv data/exports --out models          # real files (a folder or file names)
    python -m train.run --synthetic --out /tmp/models            # made-up people, to check the code

Writes report.md (the model card), results.json and model.json into --out.
"""

from __future__ import annotations

import argparse
import collections
import glob
import json
import sys
import tempfile
from pathlib import Path

from train import card, data, evaluate, export, synthetic


def find_csvs(items: list[str]) -> list[str]:
    paths: list[str] = []
    for item in items:
        if Path(item).is_dir():
            paths += sorted(glob.glob(str(Path(item) / "*.csv")))
        else:
            paths.append(item)
    if not paths:
        raise SystemExit("no CSV files found")
    return paths


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Train and test the Flam-E focus model")
    parser.add_argument("--csv", nargs="*", default=[], help="CSV files or folders of them")
    parser.add_argument("--synthetic", action="store_true", help="use made-up people instead")
    parser.add_argument("--target", choices=["3level", "binary"], default="3level")
    parser.add_argument("--out", default="models")
    parser.add_argument("--people", type=int, default=8, help="made-up people")
    args = parser.parse_args(argv)

    if args.synthetic:
        paths = [str(p) for p in synthetic.write_people(tempfile.mkdtemp(), people=args.people)]
    elif args.csv:
        paths = find_csvs(args.csv)
    else:
        parser.error("give --csv files or --synthetic")

    rows = data.read_rows(paths)
    examples = data.build_examples(rows)
    if not examples:
        raise SystemExit("no usable examples: each answered slot needs at least 5 minutes of rows")
    try:
        report = evaluate.leave_one_person_out(examples, args.target)
    except ValueError as error:
        raise SystemExit(str(error))
    names = report["names"]
    same_people = evaluate.same_people_accuracy(examples, args.target)
    shipped_predictions = report["results"][card.SHIPPED]["predictions"]
    activity = evaluate.by_activity(examples, shipped_predictions, report["y"])
    model, names = evaluate.fit_final(examples, args.target)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    counts = collections.Counter(e.label for e in examples)
    class_counts = {f"{label}": counts[label] for label in sorted(counts)}
    card.write_card(out / "report.md", report, same_people, activity, model, args.target,
                    args.synthetic, class_counts)
    export.export_logistic(model, names, out / "model.json",
                           {"people": len(report["people"]), "examples": report["examples"],
                            "target": args.target, "synthetic": args.synthetic})
    summary = {name: {k: v for k, v in r.items() if k not in ("predictions",)}
               for name, r in report["results"].items()}
    (out / "results.json").write_text(json.dumps({"target": args.target, "results": summary,
                                                   "same_people": same_people, "by_activity": activity}, indent=1))
    print(card.headline(report))
    print("wrote", out / "report.md", out / "model.json", out / "results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
