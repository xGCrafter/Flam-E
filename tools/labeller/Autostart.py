"""Start Flam-E when the person logs in, so a restart does not silently stop the recording."""

from __future__ import annotations

import plistlib
import sys
from pathlib import Path, PurePosixPath

LABEL = "com.flame.focus"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Flam-E"


APP_NAME = "Flam-E.app"
PYTHON_NAMES = ("python", "python3", "pythonw", "python.exe", "pythonw.exe")


def mac_app_path(executable: str | None = None, frozen: bool | None = None) -> str | None:
    """The Flam-E.app folder the program runs from, or None (running from source, or another .app like Python.app)."""
    parts = PurePosixPath(executable or sys.executable).parts
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    for number, part in enumerate(parts):
        if part == APP_NAME:
            return str(PurePosixPath(*parts[: number + 1]))
    if frozen:
        for number, part in enumerate(parts):
            if part.endswith(".app") and part != "Python.app":
                return str(PurePosixPath(*parts[: number + 1]))
    return None


class MacAutostart:
    def __init__(self, app_path: str | None = None, home: Path | None = None) -> None:
        self.app_path = app_path if app_path is not None else mac_app_path()
        self.plist = (home or Path.home()) / "Library" / "LaunchAgents" / (LABEL + ".plist")

    def available(self) -> bool:
        return self.app_path is not None

    def enabled(self) -> bool:
        return self.plist.exists()

    def set(self, on: bool) -> None:
        if not on:
            self.plist.unlink(missing_ok=True)
            return
        if not self.available():
            raise OSError("open at login only works for the packaged app")
        self.plist.parent.mkdir(parents=True, exist_ok=True)
        data = {"Label": LABEL, "ProgramArguments": ["/usr/bin/open", "-a", self.app_path],
                "RunAtLoad": True}
        self.plist.write_bytes(plistlib.dumps(data))


class WindowsAutostart:
    def __init__(self, exe: str | None = None, registry=None) -> None:
        frozen = getattr(sys, "frozen", False)
        self.exe = exe if exe is not None else (sys.executable if frozen else None)
        if self.exe is not None and self.exe.replace("\\", "/").split("/")[-1].lower() in PYTHON_NAMES:
            self.exe = None
        self.registry = registry

    def winreg(self):
        if self.registry is None:
            import winreg
            self.registry = winreg
        return self.registry

    def available(self) -> bool:
        return self.exe is not None

    def enabled(self) -> bool:
        reg = self.winreg()
        try:
            with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY) as key:
                reg.QueryValueEx(key, RUN_NAME)
            return True
        except OSError:
            return False

    def set(self, on: bool) -> None:
        reg = self.winreg()
        if on and not self.available():
            raise OSError("open at login only works for the packaged program")
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
            if on:
                reg.SetValueEx(key, RUN_NAME, 0, reg.REG_SZ, '"' + self.exe + '"')
            else:
                try:
                    reg.DeleteValue(key, RUN_NAME)
                except OSError:
                    pass
