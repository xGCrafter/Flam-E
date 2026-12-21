"""macOS input and app sources. Not covered by tests here: it needs a real Mac.

Privacy: the key listener ignores which key was pressed and only records the
time. The app source returns the app name only, never window titles. The browser
source reads the address of the front tab, turns it into ONE category word
("social", "chat", ...) in categories.py and throws the address away. It never
returns, prints or stores the address.

Permissions, all for the terminal (or Python) that runs this:
- Accessibility and Input Monitoring: without them pynput receives no events.
- Automation (allow it to control "System Events"): without it osascript fails and
  frontmost_app() returns None, so app and app_switches stay empty. A warning is
  printed once when that happens.
- Automation for each browser (Safari, Chrome...): macOS asks the first time. If you say
  no, site_category_for() returns None and only the app category is used.
"""

from __future__ import annotations

import subprocess
import sys
import time

from focus import categories
from focus.sampler import KEY, MOUSE, SCROLL, InputRecorder


def warm_up_accessibility() -> None:
    """Load the macOS permission-check function once, on this thread.

    pynput's keyboard and mouse listeners both call AXIsProcessTrusted() when they start. With
    pyobjc's lazy loader, two threads doing that first call at the same moment can crash with
    KeyError: 'AXIsProcessTrusted'. Importing it here first means the threads only find it ready.
    """
    try:
        from HIServices import AXIsProcessTrusted  # noqa: F401
    except ImportError:
        pass  # not a Mac (or pyobjc is missing): nothing to warm up


def start_listener(make_listener, tries: int = 3, wait: float = 0.3):
    """Start one pynput listener and check that its thread stayed alive; retry if it did not."""
    last_problem = "it did not start"
    for _ in range(tries):
        listener = make_listener()
        listener.start()
        time.sleep(wait)
        if listener.is_alive():
            return listener
        last_problem = "its thread stopped right after starting"
        time.sleep(wait)
    raise RuntimeError("could not start the keyboard or mouse listener: " + last_problem)


def missing_permissions() -> tuple[bool, bool] | None:
    """(Accessibility missing, Input Monitoring missing), or None if a Mac cannot tell."""
    if sys.platform != "darwin":
        return None
    try:
        from HIServices import AXIsProcessTrusted
        from Quartz import CGPreflightListenEventAccess

        return (not bool(AXIsProcessTrusted()), not bool(CGPreflightListenEventAccess()))
    except Exception:
        return None


def start_input_listeners(recorder: InputRecorder) -> list[object]:
    """Start key and mouse listeners in background threads. Returns them so the caller can stop them."""
    from pynput import keyboard, mouse  # imported here so tests never need pynput

    def on_press(_key: object) -> None:  # the key itself is deliberately ignored
        recorder.record(KEY, time.time())

    def on_move(_x: float, _y: float) -> None:  # positions are deliberately ignored
        recorder.record(MOUSE, time.time())

    def on_click(_x: float, _y: float, _button: object, _pressed: bool) -> None:
        recorder.record(MOUSE, time.time())

    def on_scroll(_x: float, _y: float, _dx: float, _dy: float) -> None:
        recorder.record(SCROLL, time.time())

    warm_up_accessibility()
    # one after the other (not at the same moment), so they never race for that function
    kb = start_listener(lambda: keyboard.Listener(on_press=on_press))
    try:
        ms = start_listener(lambda: mouse.Listener(
            on_move=on_move, on_click=on_click, on_scroll=on_scroll))
    except Exception:
        kb.stop()  # type: ignore[attr-defined]
        raise
    return [kb, ms]


_APP_SCRIPT = (
    'tell application "System Events" to get name of first application process '
    "whose frontmost is true"
)


def frontmost_app() -> str | None:
    """Name of the frontmost app, or None if it cannot be read."""
    try:
        result = subprocess.run(
            ["osascript", "-e", _APP_SCRIPT],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    global _warned
    if result.returncode != 0 and not _warned:
        _warned = True
        print(
            "focus: could not read the frontmost app (" + result.stderr.strip() + "). "
            "Grant Automation permission for System Events to this terminal.",
            file=sys.stderr,
        )
    name = result.stdout.strip()
    return name or None


_warned = False

# ---- browser tab category ---------------------------------------------------

_SAFARI = 'tell application "Safari" to get URL of front document'
# Firefox cannot be asked for its address, so its window title is used (needs the Accessibility
# permission Flam-E already has). Like the address, the title is turned into one word and dropped.
_FIREFOX = ('tell application "System Events" to get name of front window of '
            '(first application process whose frontmost is true)')
_CHROMIUM = 'tell application "{}" to get URL of active tab of front window'

_site_cache: dict[str, object] = {"time": 0.0, "app": None, "value": None}
_site_warned = False


def site_category_for(app_name: str | None) -> str | None:
    """Category word for the front tab of the given browser, or None if it cannot be read.

    Asks the browser at most once every 2 seconds. The web address stays inside this
    function: only the category word leaves it.
    """
    global _site_warned
    if app_name is None or not categories.is_browser(app_name):
        return None
    now = time.time()
    if _site_cache["app"] == app_name and now - float(_site_cache["time"]) < 2.0:
        return _site_cache["value"]  # type: ignore[return-value]

    if app_name == "Safari":
        script = _SAFARI
    elif app_name == "Firefox":
        script = _FIREFOX
    else:
        script = _CHROMIUM.format(app_name)
    value = None
    try:
        result = subprocess.run(
            ["osascript", "-e", script], capture_output=True, text=True, timeout=2, check=False
        )
        if result.returncode == 0:
            text = result.stdout.strip()
            if app_name == "Firefox":
                value = categories.category_from_title(text)
            else:
                value = categories.site_category(text)
        elif not _site_warned:
            _site_warned = True
            print("focus: could not read the browser tab. Allow Flam-E to control "
                  + app_name + " in Privacy & Security > Automation.", file=sys.stderr)
    except (OSError, subprocess.TimeoutExpired):
        pass
    _site_cache["time"] = now
    _site_cache["app"] = app_name
    _site_cache["value"] = value
    return value
