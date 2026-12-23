"""Flow shield: quiet Flam-E during sustained locked-in work.

The shield follows the locked_in state, not the whole session. It turns on after ten
continuous minutes of locked_in, tolerates leaving locked_in for one minute, and always
ends at the two hour cap, on pause/session end/task-lock off, or on a manual off. Turning
it off by cap or by hand does not re-arm until locked_in has been left once.

Flam-E's own cards and growls are quiet whenever the shield is active. The operating
system's Do Not Disturb is an extra opt-in and failures fall back to in-app quiet.
"""

from __future__ import annotations

from app.service import classifier as states
from app.service.os_quiet import SystemQuiet
from focus import store

LOCKED_SECONDS = 600
GRACE_SECONDS = 60
CAP_SECONDS = 7200
OS_ACTIVE_KEY = "shield_os_active"


class FlowShield:
    def __init__(self, conn, settings, os_quiet=None) -> None:
        self.conn = conn
        self.settings = settings
        self.os_quiet = os_quiet or SystemQuiet()
        self.active = False
        self.os_active = False
        self.error: str | None = None
        self._started_at: float | None = None
        self._locked_since: float | None = None
        self._left_since: float | None = None
        self._blocked = False
        self._events: list[dict] = []
        self._recover()

    @property
    def quiet(self) -> bool:
        return self.active

    def drain_events(self) -> list[dict]:
        events, self._events = self._events, []
        return events

    def _report(self, message: str) -> None:
        self.error = message
        self._events.append({"type": "error", "message": message})

    def _recover(self) -> None:
        if store.get_meta(self.conn, OS_ACTIVE_KEY) != "1":
            return
        self.os_active = True
        try:
            self.os_quiet.restore()
        except Exception as error:
            self._report(
                "Flam-E could not restore the OS Do Not Disturb / Focus Assist left on by a previous run ("
                + str(error) + "). Restore it manually if needed."
            )
            return
        self.os_active = False
        store.set_meta(self.conn, OS_ACTIVE_KEY, "0")

    def _enable_os(self) -> None:
        if not self.settings.all()["os_shield"] or self.os_active:
            return
        try:
            self.os_quiet.enable()
        except Exception as error:
            self._report(
                "OS Do Not Disturb / Focus Assist could not be turned on (" + str(error)
                + "). Flam-E is still keeping its own cards and growls quiet."
            )
            return
        self.os_active = True
        store.set_meta(self.conn, OS_ACTIVE_KEY, "1")

    def _restore_os(self) -> None:
        if not self.os_active:
            return
        try:
            self.os_quiet.restore()
        except Exception as error:
            self._report(
                "OS Do Not Disturb / Focus Assist could not be restored (" + str(error)
                + "). Restore it manually if needed."
            )
            return
        self.os_active = False
        store.set_meta(self.conn, OS_ACTIVE_KEY, "0")

    def _activate(self, now: float) -> None:
        if not self.settings.all()["task_lock"] or self.active:
            return
        self.active = True
        self._started_at = now
        self._left_since = None
        self.error = None
        self._enable_os()

    def _deactivate(self, now: float, block: bool = False) -> None:
        if block:
            self._blocked = True
        if not self.active:
            self._restore_os()
            return
        self.active = False
        self._started_at = None
        self._restore_os()
        if not block:
            self._locked_since = None
            self._left_since = None
            self._blocked = False

    def _reset(self, now: float) -> None:
        self._deactivate(now)
        self._locked_since = None
        self._left_since = None
        self._blocked = False

    def start_session(self, now: float) -> None:
        self._reset(now)

    def end_session(self, now: float) -> None:
        self._reset(now)

    def pause(self, now: float) -> None:
        self._reset(now)

    def manual_off(self, now: float) -> None:
        self._deactivate(now, block=True)

    def shutdown(self, now: float) -> None:
        self._deactivate(now)
        self._locked_since = None
        self._left_since = None

    def settings_changed(self, now: float) -> None:
        values = self.settings.all()
        if not values["task_lock"]:
            self._reset(now)
            return
        if self.active and values["os_shield"]:
            self._enable_os()
        elif not values["os_shield"]:
            self._restore_os()

    def observe(self, now: float, state: str) -> None:
        if not self.settings.all()["task_lock"]:
            self._reset(now)
            return
        locked = state == states.LOCKED_IN
        if not locked:
            if self._blocked:
                self._blocked = False
            self._locked_since = None
            if not self.active:
                self._left_since = None
                return
            if self._left_since is None:
                self._left_since = now
            if now - self._left_since > GRACE_SECONDS:
                self._deactivate(now)
                self._left_since = None
            return

        self._left_since = None
        if self._blocked:
            return
        if self._locked_since is None:
            self._locked_since = now
        if not self.active:
            if now - self._locked_since >= LOCKED_SECONDS:
                self._activate(now)
            return
        if self._started_at is not None and now - self._started_at >= CAP_SECONDS:
            self._deactivate(now, block=True)
