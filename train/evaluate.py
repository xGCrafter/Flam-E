"""Compares models the honest way: each person is tested by a model that never saw them."""

from __future__ import annotations

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import KFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from focus import features as feature_code
from train.data import Example, targets

NEEDS_PEOPLE = 3


class HandRules:
    """A hand-written baseline: distracting sites mean low, steady typing means high, otherwise mid."""

    def __init__(self, classes: int):
        self.classes = classes

    def fit(self, X, y):
        return self

    def predict(self, X):
        names = feature_code.FEATURE_NAMES
        social = X[:, names.index("cat_social")] + X[:, names.index("cat_video")]
        typing = X[:, names.index("typing_share")]
        out = []
        for s, t in zip(social, typing):
            if s >= 0.5:
                out.append(0)
            elif t >= 0.4:
                out.append(self.classes - 1)
            else:
                out.append(1 if self.classes == 3 else 0)
        return np.array(out)


def make_models(classes: int) -> dict:
    return {
        "always the most common answer": DummyClassifier(strategy="most_frequent"),
        "hand rules": HandRules(classes),
        "logistic regression": make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced")),
        "gradient boosted trees": HistGradientBoostingClassifier(
            max_depth=3, max_iter=150, learning_rate=0.1, class_weight="balanced", random_state=0),
    }


def to_arrays(examples: list[Example], target: str):
    names, convert = targets(target)
    X = np.array([feature_code.as_vector(e.numbers) for e in examples], dtype=float)
    y = np.array([convert(e.label) for e in examples])
    people = np.array([e.person for e in examples])
    return X, y, people, names


def scores(y_true, y_pred, class_count: int) -> dict:
    return {
        "accuracy": float(np.mean(y_true == y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "confusion": confusion_matrix(y_true, y_pred, labels=list(range(class_count))).tolist(),
    }


def leave_one_person_out(examples: list[Example], target: str) -> dict:
    X, y, people, names = to_arrays(examples, target)
    who = sorted(set(people))
    if len(who) < NEEDS_PEOPLE:
        raise ValueError(f"need at least {NEEDS_PEOPLE} people to test on strangers, found {len(who)}")
    results = {}
    for model_name in make_models(len(names)):
        predictions = np.zeros(len(y), dtype=int)
        per_person = {}
        for person in who:
            test = people == person
            model = make_models(len(names))[model_name]
            model.fit(X[~test], y[~test])
            predictions[test] = model.predict(X[test])
            per_person[person] = float(np.mean(y[test] == predictions[test]))
        results[model_name] = {
            **scores(y, predictions, len(names)),
            "per_person": per_person,
            "predictions": predictions,
        }
    return {"names": names, "people": who, "examples": len(y), "results": results,
            "y": y, "X": X, "people_of_each": people}


def same_people_accuracy(examples: list[Example], target: str, folds: int = 5) -> dict:
    """Shuffled folds: the same person is on both sides. Looks better than it is, shown for contrast."""
    X, y, _, names = to_arrays(examples, target)
    out = {}
    for model_name in ("logistic regression", "gradient boosted trees"):
        predictions = np.zeros(len(y), dtype=int)
        for train, test in KFold(folds, shuffle=True, random_state=0).split(X):
            model = make_models(len(names))[model_name]
            model.fit(X[train], y[train])
            predictions[test] = model.predict(X[test])
        out[model_name] = float(np.mean(y == predictions))
    return out


def by_activity(examples: list[Example], predictions, y) -> dict:
    """Accuracy for each activity tag, so a weak spot like AFK reading shows up."""
    out = {}
    for activity in sorted({e.activity for e in examples}):
        mask = np.array([e.activity == activity for e in examples])
        out[activity or "(none)"] = {"examples": int(mask.sum()), "accuracy": float(np.mean(y[mask] == predictions[mask]))}
    return out


def fit_final(examples: list[Example], target: str):
    """The model that ships: logistic regression trained on everyone."""
    X, y, _, names = to_arrays(examples, target)
    model = make_models(len(names))["logistic regression"]
    model.fit(X, y)
    return model, names
