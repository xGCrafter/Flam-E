"""Best-effort opt-in control of macOS Focus / Windows Focus Assist.

Flam-E always keeps its own cards and growls quiet during a flow shield. Toggling the
operating system's Do Not Disturb is extra and is off by default. When the platform
cannot do it, the caller reports the failure and keeps the in-app quiet behavior.
"""

from __future__ import annotations

import os
import subprocess
import sys


class SystemQuiet:
    """Turns the platform's focus mode on and off when the platform supports it."""

    def __init__(self, platform: str | None = None, run=subprocess.run) -> None:
        self.platform = platform or sys.platform
        self.run = run

    def enable(self) -> None:
        self._switch(True)

    def restore(self) -> None:
        self._switch(False)

    def _switch(self, on: bool) -> None:
        if self.platform == "darwin":
            self._mac(os.environ.get("FLAME_SHIELD_SHORTCUT_ON", "Flam-E Shield On") if on
                      else os.environ.get("FLAME_SHIELD_SHORTCUT_OFF", "Flam-E Shield Off"))
        elif self.platform == "win32":
            self._windows(on)
        else:
            raise RuntimeError("OS Do Not Disturb / Focus Assist is only available on macOS and Windows.")

    def _mac(self, shortcut: str) -> None:
        try:
            result = self.run(["shortcuts", "run", shortcut], capture_output=True, text=True, timeout=10)
        except FileNotFoundError as error:
            raise RuntimeError("the macOS shortcuts command was not found") from error
        except Exception as error:
            raise RuntimeError(str(error)) from error
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise RuntimeError(
                "the Shortcuts action '"
                + shortcut
                + "' failed"
                + (": " + detail if detail else "")
                + ". Create Shortcuts named 'Flam-E Shield On' and 'Flam-E Shield Off', "
                "or set FLAME_SHIELD_SHORTCUT_ON / FLAME_SHIELD_SHORTCUT_OFF."
            )

    def _windows(self, on: bool) -> None:
        action = "StartFocusSession" if on else "EndFocusSession"
        script = (
            "$ErrorActionPreference = 'Stop'; "
            "[Windows.UI.Shell.FocusSessionManager, Windows.UI.Shell, ContentType=WindowsRuntime] | Out-Null; "
            "$m = [Windows.UI.Shell.FocusSessionManager]::GetDefault(); "
            "$m." + action + "()"
        )
        try:
            result = self.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, text=True, timeout=10,
            )
        except FileNotFoundError as error:
            raise RuntimeError("Windows PowerShell was not found") from error
        except Exception as error:
            raise RuntimeError(str(error)) from error
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise RuntimeError(
                "Windows Focus Assist could not be changed"
                + (": " + detail if detail else "")
            )
