"""Writes the shipped model as plain JSON, so the app can run it without scikit-learn."""

from __future__ import annotations

import json
from pathlib import Path

from focus import features


def export_logistic(model, class_names: list[str], path: str | Path, trained_on: dict) -> None:
    scaler = model.named_steps["standardscaler"]
    logistic = model.named_steps["logisticregression"]
    data = {
        "version": 1,
        "classes": class_names,
        "features": features.FEATURE_NAMES,
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
        "coef": logistic.coef_.tolist(),
        "intercept": logistic.intercept_.tolist(),
        "trained_on": trained_on,
    }
    Path(path).write_text(json.dumps(data, indent=1), encoding="utf-8")
