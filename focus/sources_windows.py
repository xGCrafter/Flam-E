"""Windows input and app sources. Not covered by tests here: it needs a real Windows PC.

Same four functions as sources_macos.py, so the logger can use either one:
    start_input_listeners, frontmost_app, site_category_for

Privacy: keys are never identified (only the time of each press is kept), mouse positions
are ignored, and the front app is the program's file name only (for example "chrome.exe").
For a browser, the window title is read for a moment, turned into ONE category word by
categories.category_from_title(), and thrown away. The title is never returned or saved.

No special permissions are needed on Windows. (Some work laptops block keyboard listeners
or flag them as suspicious. Use a personal PC.)
"""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

from focus import categories

# The pynput code is the same on every system, so reuse it.
from focus.sources_macos import start_input_listeners  # noqa: F401

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_ready = False


def _setup():
    """Tell ctypes the argument and result types once (needed for 64 bit Windows)."""
    global _ready
    if _ready:
        return
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _ready = True


def frontmost_app() -> str | None:
    """File name of the program in front, lower case (like "chrome.exe"), or None."""
    if sys.platform != "win32":
        return None
    try:
        _setup()
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not handle:
            return None
        try:
            buffer = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return None
            return os.path.basename(buffer.value).lower()
        finally:
            kernel32.CloseHandle(handle)
    except OSError:
        return None


def _front_window_title() -> str | None:
    """Title of the front window. Stays inside this file: only site_category_for() uses it."""
    try:
        _setup()
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return None
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value
    except OSError:
        return None


def window_context_for(app_name: str | None, on_context=None) -> str | None:
    """Read the browser window title, hand it to an in-memory callback, and return only a category.

    The title never leaves this call except through the in-memory callback; it is not logged,
    returned or stored.
    """
    if sys.platform != "win32" or not categories.is_browser(app_name):
        return None
    title = _front_window_title()
    value = categories.category_from_title(title)
    if on_context is not None:
        on_context(app_name, None, title, value)
    return value


def site_category_for(app_name: str | None) -> str | None:
    """Category word for the front browser tab (guessed from the window title), or None."""
    return window_context_for(app_name)
