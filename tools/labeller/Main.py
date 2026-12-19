"""Start the Flam-E labeller. Works on macOS and Windows."""

import os
import sys
from pathlib import Path

if not getattr(sys, "frozen", False) and "RESOURCEPATH" not in os.environ:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def selftest():
    from pynput import keyboard, mouse

    from focus import sources_macos
    from tools.labeller import assets_dir
    from tools.labeller.Controller import Controller

    if sys.platform == "darwin":
        import AppKit
        import Quartz
        import rumps
        from tools.labeller import MacCards, MacScreen
    else:
        import pystray
        import tkinter
        from focus import sources_windows
        from tools.labeller import WindowsCards, WindowsScreen

    keyboard.Listener(on_press=lambda key: None)
    mouse.Listener(on_move=lambda x, y: None)
    assert (assets_dir() / "focused.gif").exists(), "sprites are missing"
    print("selftest OK")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    if sys.platform == "darwin":
        from tools.labeller.MacScreen import main as run
    elif sys.platform == "win32":
        from tools.labeller.WindowsScreen import main as run
    else:
        print("Flam-E only works on macOS and Windows.")
        sys.exit(1)
    run()


if __name__ == "__main__":
    main()
