"""Tests for ephemeral window-context plumbing."""

from __future__ import annotations

from focus import sources_macos, sources_windows
from focus.sampler import FocusSampler, InputRecorder


class FakeClock:
    def __init__(self, t: float) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def test_sampler_forwards_context_to_hook_and_summary_keeps_only_category() -> None:
    clock = FakeClock(10.0)
    seen = []

    def context_source(app, on_context):
        on_context(app, "docs.google.com", "Secret Title - Google Chrome", "work")
        return "work"

    sampler = FocusSampler(
        InputRecorder(),
        lambda: "Google Chrome",
        clock,
        context_source=context_source,
        context_hook=lambda *args: seen.append(args),
    )
    sampler.poll_app()
    assert seen == [("Google Chrome", "docs.google.com", "Secret Title - Google Chrome", "work", 10.0)]
    clock.t = 15.0
    row = sampler.tick()
    assert row.site_category == "work"
    assert "Secret Title" not in repr(row)


def test_sampler_calls_hook_for_non_browser_without_a_title_or_host() -> None:
    clock = FakeClock(3.0)
    seen = []
    sampler = FocusSampler(
        InputRecorder(), lambda: "Code", clock, context_hook=lambda *args: seen.append(args)
    )
    sampler.poll_app()
    sampler.poll_app()
    assert seen == [("Code", None, None, "work", 3.0), ("Code", None, None, "work", 3.0)]


def test_macos_context_reads_host_and_returns_only_category(monkeypatch) -> None:
    class Result:
        returncode = 0
        stdout = "https://www.youtube.com/watch?v=abc\n"
        stderr = ""

    monkeypatch.setattr(sources_macos.subprocess, "run", lambda *args, **kwargs: Result())
    seen = []
    value = sources_macos.window_context_for("Safari", lambda *args: seen.append(args))
    assert value == "video"
    assert seen == [("Safari", "youtube.com", None, "video")]
    assert "youtube" not in value


def test_windows_context_reads_title_and_returns_only_category(monkeypatch) -> None:
    monkeypatch.setattr(sources_windows.sys, "platform", "win32")
    monkeypatch.setattr(sources_windows, "_front_window_title", lambda: "Linear Algebra - LeetCode - Firefox")
    seen = []
    value = sources_windows.window_context_for("firefox.exe", lambda *args: seen.append(args))
    assert value == "learning"
    assert seen == [("firefox.exe", None, "Linear Algebra - LeetCode - Firefox", "learning")]
