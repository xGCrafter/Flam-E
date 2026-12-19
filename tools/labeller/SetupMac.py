"""Builds Flam-E.app with py2app. BuildMac.sh runs this from the repo root."""

import glob
import sys
from pathlib import Path

from setuptools import setup

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

OPTIONS = {
    "argv_emulation": False,
    "iconfile": "build/Flam-E.icns",
    "packages": ["focus", "tools", "rumps", "pynput", "objc", "AppKit", "Foundation", "Quartz"],
    "includes": ["pynput.keyboard._darwin", "pynput.mouse._darwin", "pynput._util.darwin"],
    "excludes": ["pystray", "tkinter"],
    "plist": {
        "CFBundleName": "Flam-E",
        "CFBundleDisplayName": "Flam-E",
        "CFBundleIdentifier": "com.flame.focus",
        "CFBundleVersion": "0.1.0",
        "CFBundleShortVersionString": "0.1.0",
        "LSUIElement": True,
        "NSAppleEventsUsageDescription":
            "Flam-E reads which website category is open in your browser (never the address).",
    },
}

setup(
    app=["tools/labeller/Main.py"],
    name="Flam-E",
    data_files=[("assets", glob.glob("tools/labeller/assets/*"))],
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
