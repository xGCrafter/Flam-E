import csv
import json
import random

import numpy as np
import pytest

from app.service import classifier, learned
from focus import features
from focus.summary import WindowSummary
from train import data, evaluate, export, run, synthetic


def window(start, keys=0, app="Code", category="work", site=None, idle=0.0, switches=0, scroll=0, mouse=0):
    return WindowSummary(start=start, end=start + 5, app=app, app_switches=switches, key_presses=keys,
                         key_interval_mean=0.2 if keys > 1 else None, key_interval_std=0.1 if keys > 1 else None,
                         mouse_events=mouse, idle_seconds=idle, scroll_events=scroll,
                         app_category=category, site_category=site)


def minutes_of(count, **kwargs):
    return [window(1000 + 5 * i, **kwargs) for i in range(count)]


@pytest.fixture(scope="module")
def people_files(tmp_path_factory):
    folder = tmp_path_factory.mktemp("csv")
    return [str(p) for p in synthetic.write_people(folder, people=6, slots=24, seed=3)]


@pytest.fixture(scope="module")
def examples(people_files):
    return data.build_examples(data.read_rows(people_files))


# ---- features ----------------------------------------------------------------

def test_features_need_two_minutes_of_windows():
    assert features.context_features(minutes_of(10), 1000 + 50) is None


def test_features_describe_typing_scrolling_and_categories():
    windows = minutes_of(60, keys=10, mouse=3) + [window(1300 + 5 * i, scroll=9, site="social", category="web") for i in range(60)]
    f = features.context_features(windows, 1600)
    assert f["typing_share"] == pytest.approx(0.5)
    assert f["scroll_share"] == pytest.approx(0.5)
    assert f["cat_social"] == pytest.approx(0.5) and f["cat_work"] == pytest.approx(0.5)
    assert f["keys_per_min"] == pytest.approx(60.0)
    assert set(f) == set(features.FEATURE_NAMES)


def test_return_share_counts_going_back_to_an_app_seen_before():
    apps = ["Code"] * 10 + ["Chrome"] * 10 + ["Code"] * 10 + ["Slack"] * 10 + ["Code"] * 10
    windows = [window(1000 + 5 * i, app=a) for i, a in enumerate(apps)]
    f = features.context_features(windows, 1000 + 5 * 50)
    assert f["distinct_apps"] == 3
    assert f["return_share"] == pytest.approx(0.5)  # 4 changes, 2 of them back to a known app
    assert f["longest_stay_share"] == pytest.approx(0.2)


# ---- reading the csv files ---------------------------------------------------

def test_columns_match_the_labeller_export_contract():
    assert data.COLUMNS == [
        "participant", "slot", "start", "end", "app", "app_switches", "key_presses",
        "key_interval_mean", "key_interval_std", "mouse_events", "idle_seconds",
        "scroll_events", "app_category", "site_category", "nudge_recent", "nudge_feedback",
        "session_start", "session_end", "phone", "activity", "label",
    ]
    assert "off_task" not in data.COLUMNS


def test_contract_columns_are_accepted_and_off_task_is_refused(tmp_path):
    good = tmp_path / "good.csv"
    with open(good, "w", newline="") as handle:
        csv.DictWriter(handle, fieldnames=data.COLUMNS).writeheader()
    assert data.read_rows([good]) == []

    bad = tmp_path / "off_task.csv"
    with open(bad, "w", newline="") as handle:
        csv.DictWriter(handle, fieldnames=data.COLUMNS + ["off_task"]).writeheader()
    with pytest.raises(ValueError, match="off_task.csv"):
        data.read_rows([bad])


def test_wrong_columns_name_the_file(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="bad.csv"):
        data.read_rows([bad])


def test_a_label_outside_one_to_five_is_refused(people_files, tmp_path):
    rows = list(csv.DictReader(open(people_files[0])))
    rows[0]["label"] = "9"
    bad = tmp_path / "bad.csv"
    with open(bad, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=data.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="label"):
        data.read_rows([bad])


def test_the_same_file_twice_counts_once(people_files):
    once = data.read_rows(people_files[:1])
    twice = data.read_rows(people_files[:1] * 2)
    assert len(once) == len(twice)


def test_examples_carry_the_slot_answer(examples):
    assert {e.label for e in examples} <= {1, 2, 3, 4, 5}
    assert len({e.person for e in examples}) == 6
    assert all(set(e.numbers) == set(features.FEATURE_NAMES) for e in examples)


# ---- testing on strangers ----------------------------------------------------

def test_it_needs_three_people(examples):
    two = [e for e in examples if e.person in ("P01", "P02")]
    with pytest.raises(ValueError, match="at least 3 people"):
        evaluate.leave_one_person_out(two, "binary")


def test_the_model_beats_guessing_on_strangers(examples):
    report = evaluate.leave_one_person_out(examples, "binary")
    results = report["results"]
    assert results["logistic regression"]["accuracy"] > results["always the most common answer"]["accuracy"] + 0.05
    assert set(report["results"]["logistic regression"]["per_person"]) == set(report["people"])


def test_no_person_is_in_their_own_training_data(examples, monkeypatch):
    seen = []
    original = evaluate.make_models

    class Spy:
        def __init__(self, inner):
            self.inner = inner

        def fit(self, X, y):
            seen.append(len(y))
            return self.inner.fit(X, y)

        def predict(self, X):
            return self.inner.predict(X)

    monkeypatch.setattr(evaluate, "make_models", lambda n: {k: Spy(v) for k, v in original(n).items()})
    evaluate.leave_one_person_out(examples, "binary")
    assert max(seen) < len(examples)  # always something held out


# ---- the shipped model -------------------------------------------------------

@pytest.mark.parametrize("target", ["3level", "binary"])
def test_exported_json_gives_the_same_answers_as_scikit_learn(examples, tmp_path, target):
    model, names = evaluate.fit_final(examples, target)
    export.export_logistic(model, names, tmp_path / "m.json", {"people": 6})
    loaded = learned.load(str(tmp_path / "m.json"))
    X, _, _, _ = evaluate.to_arrays(examples[:200], target)
    expected = model.predict_proba(X)
    for example, row in zip(examples[:200], expected):
        got = loaded.probabilities(example.numbers)
        assert np.allclose(got, row, atol=1e-9)


def test_a_model_trained_on_other_features_is_refused(examples, tmp_path):
    model, names = evaluate.fit_final(examples, "binary")
    export.export_logistic(model, names, tmp_path / "m.json", {})
    blob = json.loads((tmp_path / "m.json").read_text())
    blob["features"] = blob["features"][:-1]
    with pytest.raises(ValueError, match="different features"):
        learned.LinearModel(blob)


def test_the_away_setting_reaches_the_rules_inside_the_learned_classifier(examples, tmp_path):
    model, names = evaluate.fit_final(examples, "binary")
    export.export_logistic(model, names, tmp_path / "m.json", {})
    brain = learned.LearnedClassifier(learned.load(str(tmp_path / "m.json")))
    brain.away_after_seconds = 120
    assert brain.rules.away_after_seconds == 120


def test_learned_classifier_uses_rules_for_away_and_too_little_data(examples, tmp_path):
    model, names = evaluate.fit_final(examples, "3level")
    export.export_logistic(model, names, tmp_path / "m.json", {})
    brain = learned.LearnedClassifier(learned.load(str(tmp_path / "m.json")))
    assert brain.classify([], 5000) == classifier.AWAY
    few = minutes_of(5, keys=5, mouse=2)
    assert brain.classify(few, 1025) == classifier.RuleClassifier().classify(few, 1025)
    assert brain.classify(minutes_of(5, keys=5), 1025, grumpy_until=2000) == classifier.GRUMPY


def pretend_windows(state, seed=5, count=120):
    rng = random.Random(seed)
    person = {"typing": 1.0, "scroll": 1.0, "idle": 1.0}
    windows, last_input = [], 1000.0
    for i in range(count):
        row, last_input = synthetic.make_window(rng, person, state, 1000.0 + 5 * i, "Code", last_input)
        windows.append(WindowSummary(
            start=row["start"], end=row["end"], app=row["app"], app_switches=row["app_switches"],
            key_presses=row["key_presses"], key_interval_mean=row["key_interval_mean"] or None,
            key_interval_std=row["key_interval_std"] or None, mouse_events=row["mouse_events"],
            idle_seconds=row["idle_seconds"], scroll_events=row["scroll_events"],
            app_category=row["app_category"], site_category=row["site_category"] or None))
    return windows


def test_learned_classifier_says_drifting_for_scrolling_social_and_focused_for_deep_work(examples, tmp_path):
    model, names = evaluate.fit_final(examples, "binary")
    export.export_logistic(model, names, tmp_path / "m.json", {})
    brain = learned.LearnedClassifier(learned.load(str(tmp_path / "m.json")))
    assert brain.classify(pretend_windows("scrolling"), 1600) == classifier.DRIFTING
    assert brain.classify(pretend_windows("deep"), 1600) in (classifier.FOCUSED, classifier.LOCKED_IN)


# ---- the one command ---------------------------------------------------------

def test_run_writes_the_card_the_model_and_the_numbers(tmp_path):
    assert run.main(["--synthetic", "--people", "5", "--target", "binary", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "model.json").exists() and (tmp_path / "results.json").exists()
    card = (tmp_path / "report.md").read_text()
    assert "made-up people" in card and "Tested on people the model has never seen" in card


def test_run_on_real_style_files(people_files, tmp_path):
    assert run.main(["--csv", *people_files, "--out", str(tmp_path)]) == 0
    assert "made-up people" not in (tmp_path / "report.md").read_text()
