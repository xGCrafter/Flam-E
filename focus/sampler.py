"""Collects input events and the frontmost app, then emits one summary per window.

The sampler does not read the OS itself. Input events are pushed in by a
listener (see sources_macos.py), and the app name comes from a callable. That
keeps this file testable on any machine with fake sources.
"""

from __future__ import annotations

import threading
from typing import Callable

from focus import categories
from focus.summary import WindowSummary, summarize_window

KEY = "key"
MOUSE = "mouse"
SCROLL = "scroll"


class InputRecorder:
    """Thread-safe buffer of (timestamp, kind) pairs from a listener thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keys: list[float] = []
        self._mouse: list[float] = []
        self._scroll: list[float] = []

    def record(self, kind: str, ts: float) -> None:
        with self._lock:
            if kind == KEY:
                self._keys.append(ts)
            elif kind == MOUSE:
                self._mouse.append(ts)
            elif kind == SCROLL:
                self._scroll.append(ts)
            else:
                raise ValueError(f"unknown kind: {kind}")

    def drain(self) -> tuple[list[float], list[float]]:
        """Return and clear everything recorded so far."""
        with self._lock:
            keys, mouse = self._keys, self._mouse
            self._keys, self._mouse = [], []
        return keys, mouse

    def drain_scrolls(self) -> list[float]:
        """Return and clear the scroll timestamps (kept apart so drain() stays the same)."""
        with self._lock:
            scrolls = self._scroll
            self._scroll = []
        return scrolls


class FocusSampler:
    """Builds one WindowSummary per call to tick().

    poll_app() should be called about once a second so app switches are seen.
    tick() is called once per window (default 5 s) and returns the summary.
    """

    def __init__(
        self,
        recorder: InputRecorder,
        app_source: Callable[[], str | None],
        clock: Callable[[], float],
        site_source: Callable[[str], str | None] | None = None,
        context_source: Callable[[str | None, Callable[[str | None, str | None, str | None, str | None], None] | None], str | None] | None = None,
        context_hook: Callable[[str | None, str | None, str | None, str | None, float], None] | None = None,
    ) -> None:
        """site_source(app_name) returns a category word for the current browser tab (or None).

        context_source(app_name, on_context) reads an ephemeral host/title and hands it to
        on_context in memory while returning only the category word. context_hook receives the
        in-memory context for matching and never gets a place to persist it.
        """
        self._site_source = site_source
        self._context_source = context_source
        self._context_hook = context_hook
        self._last_site: str | None = None
        self._recorder = recorder
        self._app_source = app_source
        self._clock = clock
        self._window_start = clock()
        self._last_app: str | None = app_source()
        self._switches = 0
        self._last_input: float | None = None

    def poll_app(self) -> None:
        app = self._app_source()
        if app is not None and self._last_app is not None and app != self._last_app:
            self._switches += 1
        if app is not None:
            self._last_app = app
        app = self._last_app
        now = self._clock()
        if categories.is_browser(app):
            if self._context_source is not None:
                if self._context_hook is not None:
                    def relay(name, host, title, category, _now=now):
                        self._context_hook(name, host, title, category, _now)
                    self._last_site = self._context_source(app, relay)
                else:
                    self._last_site = self._context_source(app, None)
            else:
                self._last_site = self._site_source(app) if self._site_source is not None else None
                if self._context_hook is not None:
                    self._context_hook(app, None, None, self._last_site, now)
        else:
            self._last_site = None
            if self._context_hook is not None:
                self._context_hook(app, None, None, categories.app_category(app), now)

    def tick(self) -> WindowSummary:
        now = self._clock()
        keys, mouse = self._recorder.drain()
        scrolls = self._recorder.drain_scrolls()
        # A listener can stamp an event just before this tick but record it after the
        # previous drain, leaving a timestamp older than window_start. Clamp into the
        # window so that event is counted once instead of dropped.
        latest = now - 1e-9
        keys = [min(max(t, self._window_start), latest) for t in keys]
        mouse = [min(max(t, self._window_start), latest) for t in mouse]
        scrolls = [min(max(t, self._window_start), latest) for t in scrolls]
        summary = summarize_window(
            start=self._window_start,
            end=now,
            key_times=keys,
            mouse_times=mouse,
            app=self._last_app,
            app_switches=self._switches,
            last_input_before_start=self._last_input,
            scroll_times=scrolls,
            app_category=categories.app_category(self._last_app),
            site_category=self._last_site,
        )
        all_inputs = keys + mouse + scrolls
        if all_inputs:
            self._last_input = max(all_inputs)
        self._window_start = now
        self._switches = 0
        return summary


class NoInputWatchdog:
    """Says once when many windows in a row have no key or mouse events.

    That pattern usually means the OS permissions are missing (everything then
    looks idle), not that the person really did nothing.
    """

    def __init__(self, windows: int = 6) -> None:
        self._windows = windows
        self._streak = 0
        self._warned = False

    def observe(self, summary: WindowSummary) -> bool:
        """Returns True exactly once per quiet streak, when the streak reaches the limit."""
        if summary.key_presses + summary.mouse_events + summary.scroll_events > 0:
            self._streak = 0
            self._warned = False
            return False
        self._streak += 1
        if self._streak >= self._windows and not self._warned:
            self._warned = True
            return True
        return False
