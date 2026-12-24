"""Quiet rescue state machine for the current focus session.

The service only ever sees a safe label and an in-memory context signature. Raw titles
never enter this module.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.service.settings import Settings
from app.service.task_set import Signature, TaskSet
from focus import categories

WATCHING = "watching"
OFFERED = "offered"
ACCEPTED = "accepted"
DISMISSED = "dismissed"
FALSE_POSITIVE = "false_positive"

MAX_OFFERS = 2

RESPONSES = {
    "take_back": "take_back",
    "Take me back": "take_back",
    "accepted": "take_back",
    "im_fine": "im_fine",
    "I'm fine": "im_fine",
    "I’m fine": "im_fine",
    "dismissed": "im_fine",
    "allow_this": "allow_this",
    "Allow this": "allow_this",
    "false_positive": "allow_this",
}


@dataclass(frozen=True)
class Offer:
    label: str
    shadow: bool


@dataclass(frozen=True)
class Outcome:
    event: str
    snapshot: Signature | None = None


def safe_label(signature: Signature | None) -> str:
    if signature is None:
        return "Current window"
    if categories.is_browser(signature.app) and signature.host:
        return signature.host
    return signature.app or "Current window"


class RescueService:
    def __init__(self, task_set: TaskSet, settings: Settings) -> None:
        self.task_set = task_set
        self.settings = settings
        self.state = WATCHING
        self._offers = 0
        self._dismissals = 0
        self._silent = False
        self._quiet_seconds = float(settings.cooldown_seconds())
        self._quiet_until = 0.0
        self._pending: Signature | None = None
        self._pending_label: str | None = None

    @property
    def quiet_seconds(self) -> float:
        return self._quiet_seconds

    @property
    def is_silent(self) -> bool:
        return self._silent

    def start_session(self, now: float) -> None:
        self.state = WATCHING
        self._offers = 0
        self._dismissals = 0
        self._silent = False
        self._pending = None
        self._pending_label = None
        self._quiet_seconds = float(self.settings.cooldown_seconds())
        self._quiet_until = now + self._quiet_seconds

    def end_session(self) -> None:
        self.state = WATCHING
        self._pending = None
        self._pending_label = None

    def cancel_open(self) -> None:
        if self.state == OFFERED:
            self.state = WATCHING
            self._pending = None
            self._pending_label = None

    def consider(self, now: float, eligible: bool) -> Offer | None:
        values = self.settings.all()
        if not values["task_lock"] or not eligible:
            return None
        if self.state == OFFERED or self._silent or self._offers >= MAX_OFFERS:
            return None
        if now < self._quiet_until:
            return None
        signature = self.task_set.current_signature()
        if signature is None or not self.task_set.current_available():
            return None
        shadow = bool(values["shadow_mode"])
        self._offers += 1
        label = safe_label(signature)
        if shadow:
            self._quiet_until = now + self._quiet_seconds
            return Offer(label=label, shadow=True)
        self.state = OFFERED
        self._pending = signature
        self._pending_label = label
        return Offer(label=label, shadow=False)

    def respond(self, now: float, response: str) -> Outcome:
        action = RESPONSES.get(response)
        if action is None:
            raise ValueError("invalid rescue response")
        if self.state != OFFERED or self._pending is None:
            raise ValueError("no rescue card is open")
        snapshot = self._pending
        self._pending = None
        self._pending_label = None
        if action == "take_back":
            self.state = ACCEPTED
            self._quiet_until = now + self._quiet_seconds
            return Outcome(event=ACCEPTED)
        if action == "im_fine":
            self.state = DISMISSED
            self._dismissals += 1
            self._quiet_seconds *= 2
            self._quiet_until = now + self._quiet_seconds
            if self._dismissals >= 2:
                self._silent = True
            return Outcome(event=DISMISSED)
        self.state = FALSE_POSITIVE
        self._quiet_until = now + self._quiet_seconds
        return Outcome(event=FALSE_POSITIVE, snapshot=snapshot)
