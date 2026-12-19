#!/bin/bash
# Builds dist/Flam-E.app and dist/Flam-E.zip. Run on a Mac, from the repo root:
#     bash tools/labeller/BuildMac.sh
# It makes its own fresh virtual environment in build_venv/, so nothing else on your Mac changes.
# It needs Python 3.11, 3.12 or 3.13 (pynput and py2app do not work on newer ones yet).
set -e

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
    for candidate in python3.11 python3.12 python3.13; do
        if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
    done
fi
if [ -z "$PY" ] || ! "$PY" --version >/dev/null 2>&1; then
    echo "Need Python 3.11, 3.12 or 3.13. Install one (for example: brew install python@3.11) and run this again."
    exit 1
fi
if ! "$PY" -c 'import sysconfig; raise SystemExit(0 if sysconfig.get_config_var("PYTHONFRAMEWORK") else 1)'; then
    echo "Need a framework build of Python (python.org or Homebrew python@3.11)."
    exit 1
fi
echo "Using $("$PY" --version) on $(uname -m). The app only runs on Macs with this same chip (arm64 = Apple, x86_64 = Intel)."

rm -rf build_venv build dist
"$PY" -m venv --clear build_venv
source build_venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r tools/labeller/requirements-mac.txt py2app

# app icon: the "locked in" flame, in the sizes iconutil accepts (names must be exactly these)
mkdir -p build/Flam-E.iconset
for size in 16 32 128 256 512; do
    sips -z $size $size tools/labeller/assets/app_icon.png --out build/Flam-E.iconset/icon_${size}x${size}.png >/dev/null
    double=$((size * 2))
    sips -z $double $double tools/labeller/assets/app_icon.png --out build/Flam-E.iconset/icon_${size}x${size}@2x.png >/dev/null
done
iconutil -c icns build/Flam-E.iconset -o build/Flam-E.icns

python tools/labeller/SetupMac.py py2app

# a free "ad hoc" signature: Apple Silicon Macs will not start an app with no signature at all
codesign --force --deep --sign - dist/Flam-E.app

# smoke test: the built app starts, imports everything (including pynput's Mac parts) and quits
echo "Testing the built app..."
dist/Flam-E.app/Contents/MacOS/Flam-E --selftest

ditto -c -k --keepParent dist/Flam-E.app dist/Flam-E.zip
echo "Done: dist/Flam-E.zip"
echo "Send that zip. On the other Mac: unzip, drag Flam-E to Applications, then right-click it > Open the first time."
