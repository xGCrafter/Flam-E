"""In-memory task signatures for the current focus session.

Nothing here is persisted. Signatures hold only an app name, a normalised host, and
normalised title words; raw window titles are never stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from focus import categories

LEARN_SECONDS = 180.0
DWELL_SECONDS = 30.0
QUALIFYING_CATEGORIES = frozenset({
    categories.WORK, categories.REFERENCE, categories.LEARNING, categories.AI,
})

_WORD = re.compile(r"[a-z0-9]+")
_STOP_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is", "it",
    "of", "on", "or", "that", "the", "this", "to", "with", "your", "you",
    "how", "what", "new", "best", "guide",
    "chrome", "chromium", "firefox", "mozilla", "safari", "edge", "brave", "opera",
    "vivaldi", "google", "microsoft", "browser", "window", "tab",
})


def normalize_host(host: str | None) -> str | None:
    if not host:
        return None
    value = host.strip().lower().strip(".")
    if value.startswith("www."):
        value = value[4:]
    return value or None


def normalize_title_words(title: str | None) -> frozenset[str]:
    if not title:
        return frozenset()
    return frozenset(
        word for word in _WORD.findall(title.lower())
        if len(word) > 1 and word not in _STOP_WORDS
    )


@dataclass(frozen=True)
class Signature:
    app: str | None
    host: str | None
    title_words: frozenset[str]


def signature_of(app: str | None, host: str | None, title: str | None) -> Signature | None:
    app = app or None
    host = normalize_host(host)
    words = normalize_title_words(title)
    if categories.is_browser(app):
        if host is None and not words:
            return None
    elif app is None:
        return None
    return Signature(app=app, host=host, title_words=words)


class TaskSet:
    """Learns a session task from qualified dwell, then matches windows in memory."""

    def __init__(self) -> None:
        self._session_start: float | None = None
        self._signatures: set[Signature] = set()
        self._dwell_signature: Signature | None = None
        self._dwell_start: float | None = None
        self._current: Signature | None = None
        self._enabled = True

    def __len__(self) -> int:
        return len(self._signatures)

    def set_enabled(self, on: bool) -> None:
        self._enabled = bool(on)
        if not self._enabled:
            self._signatures.clear()
            self._current = None
            self._reset_dwell()

    def start_session(self, now: float) -> None:
        self._session_start = now
        self._signatures.clear()
        self._current = None
        self._dwell_signature = None
        self._dwell_start = None

    def end_session(self) -> None:
        self._session_start = None
        self._signatures.clear()
        self._current = None
        self._reset_dwell()

    def is_frozen(self, now: float) -> bool:
        return self._session_start is None or now - self._session_start >= LEARN_SECONDS

    def observe(
        self,
        app: str | None,
        host: str | None,
        title: str | None,
        category: str | None,
        now: float,
    ) -> None:
        signature = signature_of(app, host, title)
        self._current = signature
        if not self._enabled or self.is_frozen(now) or category not in QUALIFYING_CATEGORIES:
            self._reset_dwell()
            return
        if signature is None:
            self._reset_dwell()
            return
        if signature != self._dwell_signature:
            self._dwell_signature = signature
            self._dwell_start = now
            return
        if self._dwell_start is not None and now - self._dwell_start >= DWELL_SECONDS:
            self._signatures.add(signature)

    def allow(self, app: str | None, host: str | None, title: str | None) -> bool:
        """Add a snapshot even after the passive-learning window has closed."""
        if not self._enabled or self._session_start is None:
            return False
        signature = signature_of(app, host, title)
        if signature is None:
            return False
        self._signatures.add(signature)
        return True

    def allow_signature(self, signature: Signature | None) -> bool:
        """Allow the offered window without whitelisting its whole site.

        "Allow this" drops the host, so a browser page only matches by its title words
        and never by site name alone. A host-only browser snapshot cannot be allowed.
        """
        if not self._enabled or self._session_start is None or signature is None:
            return False
        if categories.is_browser(signature.app):
            signature = Signature(app=signature.app, host=None, title_words=signature.title_words)
            if not signature.title_words:
                return False
        self._signatures.add(signature)
        return True

    def current_signature(self) -> Signature | None:
        return self._current

    def matches(self, app: str | None, host: str | None, title: str | None) -> bool:
        if not self._enabled:
            return False
        signature = signature_of(app, host, title)
        return signature is not None and self._matches_signature(signature)

    def current_available(self) -> bool:
        return self._enabled and self._current is not None

    def current_matches(self) -> bool:
        return self._enabled and self._current is not None and self._matches_signature(self._current)

    def _matches_signature(self, signature: Signature) -> bool:
        if not self._signatures or signature.app is None:
            return False
        if categories.is_browser(signature.app):
            if signature.host is None and not signature.title_words:
                return False
            for known in self._signatures:
                if signature.host is not None and known.host == signature.host:
                    return True
                if _title_words_match(known.title_words, signature.title_words):
                    return True
            return False
        return any(known.app == signature.app for known in self._signatures)

    def _reset_dwell(self) -> None:
        self._dwell_signature = None
        self._dwell_start = None


def _title_words_match(known: frozenset[str], current: frozenset[str]) -> bool:
    """A title matches only if it shares enough specific words.

    One stray word in common is not enough for long titles; short titles can match at
    half their words, as long as at least one specific word is shared.
    """
    shared = len(known & current)
    if shared == 0:
        return False
    shorter = min(len(known), len(current))
    return shared >= 2 or shared * 2 >= shorter
