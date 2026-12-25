"""Tests for the in-memory task set."""

from __future__ import annotations

import dataclasses

from app.service.task_set import (
    DWELL_SECONDS,
    LEARN_SECONDS,
    Signature,
    TaskSet,
    normalize_title_words,
)
from focus import categories


def test_qualifying_dwell_adds_a_signature_only_after_threshold() -> None:
    task = TaskSet()
    task.start_session(0.0)
    task.observe("Code", None, None, categories.WORK, 0.0)
    task.observe("Code", None, None, categories.WORK, DWELL_SECONDS - 1)
    assert len(task) == 0
    task.observe("Code", None, None, categories.WORK, DWELL_SECONDS)
    assert len(task) == 1
    assert task.matches("Code", None, None)


def test_only_work_reference_learning_and_ai_qualify() -> None:
    for category in (categories.WORK, categories.REFERENCE, categories.LEARNING, categories.AI):
        task = TaskSet()
        task.start_session(0.0)
        task.observe("Code", None, None, category, 0.0)
        task.observe("Code", None, None, category, DWELL_SECONDS)
        assert len(task) == 1
    for category in (categories.SOCIAL, categories.VIDEO, categories.GAMES, categories.CHAT, categories.OTHER, None):
        task = TaskSet()
        task.start_session(0.0)
        task.observe("Safari", "youtube.com", None, category, 0.0)
        task.observe("Safari", "youtube.com", None, category, DWELL_SECONDS)
        assert len(task) == 0


def test_passive_learning_freezes_but_allow_still_adds() -> None:
    task = TaskSet()
    task.start_session(0.0)
    task.observe("Code", None, None, categories.WORK, LEARN_SECONDS)
    task.observe("Code", None, None, categories.WORK, LEARN_SECONDS + DWELL_SECONDS)
    assert len(task) == 0
    assert task.allow("Code", None, None)
    assert task.matches("Code", None, None)


def test_session_end_and_new_session_clear_the_set() -> None:
    task = TaskSet()
    task.start_session(0.0)
    task.allow("Code", None, None)
    assert task.matches("Code", None, None)
    task.end_session()
    assert len(task) == 0 and not task.matches("Code", None, None)
    task.start_session(100.0)
    assert len(task) == 0


def test_browser_host_matching_is_never_by_browser_name_alone() -> None:
    task = TaskSet()
    task.start_session(0.0)
    task.observe("Google Chrome", "docs.google.com", "Project notes - Google Chrome", categories.WORK, 0.0)
    task.observe("Google Chrome", "docs.google.com", "Project notes - Google Chrome", categories.WORK, DWELL_SECONDS)
    assert len(task) == 1
    assert task.matches("Safari", "docs.google.com", None)
    assert task.matches("Google Chrome", "DOCS.GOOGLE.COM", None)
    assert not task.matches("Google Chrome", None, None)
    assert not task.matches("Google Chrome", "youtube.com", "Fun video")
    assert not task.matches("Zed", None, None)


def test_firefox_title_words_match_without_a_host() -> None:
    task = TaskSet()
    task.start_session(0.0)
    task.observe("Firefox", None, "Linear Algebra Notes - Mozilla Firefox", categories.LEARNING, 0.0)
    task.observe("Firefox", None, "Linear Algebra Notes - Mozilla Firefox", categories.LEARNING, DWELL_SECONDS)
    assert task.matches("Firefox", None, "Algebra Notes - Mozilla Firefox")
    assert not task.matches("Firefox", None, None)
    assert not task.matches("Firefox", None, "Unrelated news - Mozilla Firefox")


def test_single_shared_title_word_does_not_match_unrelated_titles() -> None:
    task = TaskSet()
    task.start_session(0.0)
    task.observe("Firefox", None, "How to integrate by parts - Khan Academy", categories.LEARNING, 0.0)
    task.observe("Firefox", None, "How to integrate by parts - Khan Academy", categories.LEARNING, DWELL_SECONDS)
    assert not task.matches("Firefox", None, "How to cook pasta - YouTube")
    assert not task.matches("Firefox", None, "Parts of a car - Wikipedia")
    assert task.matches("Firefox", None, "Integrate by parts - Khan Academy")


def test_short_title_can_match_at_half_its_words() -> None:
    task = TaskSet()
    task.start_session(0.0)
    task.observe("Firefox", None, "Fractions Basics - Mozilla Firefox", categories.LEARNING, 0.0)
    task.observe("Firefox", None, "Fractions Basics - Mozilla Firefox", categories.LEARNING, DWELL_SECONDS)
    assert task.matches("Firefox", None, "Fractions Review - Mozilla Firefox")
    assert not task.matches("Firefox", None, "Decimals Review - Mozilla Firefox")


def test_allow_signature_does_not_whitelist_a_browser_site_by_host_alone() -> None:
    task = TaskSet()
    task.start_session(0.0)
    host_only = Signature(app="Safari", host="youtube.com", title_words=frozenset())
    assert not task.allow_signature(host_only)
    assert not task.matches("Safari", "youtube.com", None)

    titled = Signature(app="Firefox", host="docs.google.com", title_words=frozenset({"project", "notes"}))
    assert task.allow_signature(titled)
    assert task.matches("Firefox", "docs.google.com", "Project notes - Mozilla Firefox")
    assert not task.matches("Firefox", "docs.google.com", "Other page - Mozilla Firefox")
    assert not task.matches("Firefox", "docs.google.com", None)


def test_normalisation_drops_stop_words_and_browser_names() -> None:
    assert normalize_title_words("Study Notes - Google Chrome") == {"study", "notes"}
    assert normalize_title_words("How What New Best Guide to Study - Google Chrome") == {"study"}
    assert normalize_title_words(None) == frozenset()
    names = {field.name for field in dataclasses.fields(Signature)}
    assert names == {"app", "host", "title_words"}
