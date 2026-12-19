import os
import sys
from pathlib import Path


def assets_dir():
    packaged = os.environ.get("RESOURCEPATH")
    if packaged:
        return Path(packaged) / "assets"
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "assets"
    return Path(__file__).parent / "assets"
