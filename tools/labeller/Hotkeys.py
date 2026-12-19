"""Answer a check-in card from the keyboard: hold Ctrl+Option (Ctrl+Alt on Windows), press 1 to 5.

Only runs while a check-in card is open. It ignores every other key and stores nothing."""

from __future__ import annotations

import queue
import sys

MAC_DIGITS = {29: 0, 18: 1, 19: 2, 20: 3, 21: 4, 23: 5}
WIN_DIGITS = {0x30: 0, 0x31: 1, 0x32: 2, 0x33: 3, 0x34: 4, 0x35: 5}


class HotkeyWatcher:
    def __init__(self, platform: str | None = None) -> None:
        self.digits = MAC_DIGITS if (platform or sys.platform) == "darwin" else WIN_DIGITS
        self.found: queue.Queue = queue.Queue()
        self.ctrl = False
        self.alt = False
        self.listener = None

    def press(self, key) -> None:
        name = getattr(key, "name", None) or ""
        if name.startswith("ctrl"):
            self.ctrl = True
        elif name.startswith("alt"):
            self.alt = True
        elif self.ctrl and self.alt:
            choice = self.digits.get(getattr(key, "vk", None))
            if choice is not None:
                self.found.put(choice)

    def release(self, key) -> None:
        name = getattr(key, "name", None) or ""
        if name.startswith("ctrl"):
            self.ctrl = False
        elif name.startswith("alt"):
            self.alt = False

    def take(self):
        """0 (skip) or 1 to 5, or None if nothing was pressed."""
        try:
            return self.found.get_nowait()
        except queue.Empty:
            return None

    def start(self) -> None:
        if self.listener is not None:
            return
        self.ctrl = self.alt = False
        while self.take() is not None:
            pass
        from focus import sources_macos
        from pynput import keyboard

        sources_macos.warm_up_accessibility()
        self.listener = sources_macos.start_listener(
            lambda: keyboard.Listener(on_press=self.press, on_release=self.release))

    def stop(self) -> None:
        listener, self.listener = self.listener, None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass
