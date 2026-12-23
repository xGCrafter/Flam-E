"""The trained model, loaded from the model.json that train/run.py writes.

LearnedClassifier has the same classify() method as RuleClassifier, so the app can use either.
The model is a plain logistic regression, so this file needs no numpy or scikit-learn.
"""

from __future__ import annotations

import json
import math

from app.service import classifier
from focus import features

# what each class means for the flame; "high" is the best the model can say
STATE_FOR = {
    "low": classifier.DRIFTING, "mid": classifier.FOCUSED, "high": classifier.LOCKED_IN,
    "not focused": classifier.DRIFTING, "focused": classifier.FOCUSED,
}


class LinearModel:
    def __init__(self, data: dict) -> None:
        if data.get("version") != 1:
            raise ValueError("unknown model version")
        self.names = data["classes"]
        self.features = data["features"]
        if self.features != features.FEATURE_NAMES:
            raise ValueError("this model was trained with different features than this app computes")
        self.mean = data["mean"]
        self.scale = data["scale"]
        self.coef = data["coef"]
        self.intercept = data["intercept"]

    def probabilities(self, numbers: dict) -> list[float]:
        x = [(numbers[name] - m) / s for name, m, s in zip(self.features, self.mean, self.scale)]
        scores = [sum(w * v for w, v in zip(row, x)) + b for row, b in zip(self.coef, self.intercept)]
        if len(self.names) == 2:  # one row: the chance of the second class
            p = 1.0 / (1.0 + math.exp(-scores[0]))
            return [1.0 - p, p]
        top = max(scores)
        exps = [math.exp(s - top) for s in scores]
        total = sum(exps)
        return [e / total for e in exps]

    def predict(self, numbers: dict) -> str:
        p = self.probabilities(numbers)
        return self.names[p.index(max(p))]


def load(path: str) -> LinearModel:
    with open(path, encoding="utf-8") as handle:
        return LinearModel(json.load(handle))


class LearnedClassifier:
    """Rules still decide grumpy and away. The model decides between drifting, focused and locked in."""

    def __init__(self, model: LinearModel, rules: classifier.RuleClassifier | None = None) -> None:
        self.model = model
        self.rules = rules or classifier.RuleClassifier()

    def classify(self, windows, now: float, grumpy_until: float = 0.0) -> str:
        by_rules = self.rules.classify(windows, now, grumpy_until)
        if by_rules in (classifier.GRUMPY, classifier.AWAY):
            return by_rules
        numbers = features.context_features(windows, now)
        if numbers is None:  # too little data for the model
            return by_rules
        return STATE_FOR[self.model.predict(numbers)]

    @property
    def away_after_seconds(self) -> float:
        return self.rules.away_after_seconds

    @away_after_seconds.setter
    def away_after_seconds(self, value: float) -> None:
        self.rules.away_after_seconds = value  # the "count me as away after" setting

    def is_away(self, windows, now: float) -> bool:
        return self.rules.is_away(windows, now)
