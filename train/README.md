# Training harness (Phase B)

Turns the labeller's CSV files into a model, and tells you honestly how good it is.

```
pip install -r train/requirements.txt
python -m train.run --csv data/exports --out models          # a folder of CSVs, or file names
python -m train.run --synthetic --out /tmp/models            # made-up people, to check the code works
```

It writes three files into `--out`:
- `report.md`: the model card. Read this first.
- `model.json`: the model the app can load. It is a plain logistic regression, so the app needs no scikit-learn.
- `results.json`: the same numbers for code.

To use a model, put its `model.json` at `models/model.json` in the repo and start the app. Without it the app uses its hand-written rules. `models/` is not committed.

## What it does

1. **Reads the CSVs.** It stops with the file name if the columns are not the labeller's, or a label is not 1 to 5. The same row in two files counts once. The app-only `off_task` flag is never exported or used as a training label.
2. **Makes examples.** For each answered slot, one example per minute: the numbers for the previous 10 minutes (`focus/features.py`, shared with the app so training and use match) and the slot's answer.
3. **Tests on strangers.** Each person is predicted by a model trained on everyone else, against four models: always the most common answer, hand rules, logistic regression, gradient boosted trees. Needs at least 3 people.
4. **Shows the cost of cheating.** It also reports the same test with the same person on both sides, which looks much better than it is.
5. **Slices.** Accuracy per person and per activity tag (so a weak spot such as AFK reading is visible).

`--target 3level` (low 1-2, mid 3, high 4-5) or `--target binary` (focused is 4-5).

## Reading the result

- The number that matters is the one for strangers, compared with *hand rules* and *always the most common answer*.
- A model that wins by a point or two, or for only half of the people, is not better. With a handful of people the numbers are noisy.
- If accuracy varies a lot between people, a small per-person adjustment is worth building.
- The synthetic people only prove the code runs.

Tests: `python -m pytest train`.
