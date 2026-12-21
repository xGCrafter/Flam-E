![Flam-E pixel flame reacting to typing](assets/demo.gif?v=2)

# Flam-E

I'm building Flam-E, a focus companion: a little pixel flame that reacts to how I use my computer in real time.

The flame is rendered on a 16x16 grid in C++, with warm fire colors and light blue eyes. On the PC side, a small app counts typing and mouse activity, asks a quick check-in question every 15 to 20 minutes, and changes the flame's mood when I drift. The GIF above uses the real flame sprites; I added the labels and activity bars around them.

## How it works

```
typing / mouse / app category
            |
            v
focus sensor (5 s windows, local SQLite) ---> check-ins (1-5) ---> labelled CSV ---> classifier (next)
            |
            v
focus state (focused, locked in, drifting, grumpy)
            |
            v
16x16 flame ---> menu bar (macOS) / tray (Windows)
             \-> ESP32 + LED matrix (later, over WiFi)
```

For now the PC app uses simple rules to decide the state. The check-ins turn those periods into labelled data, so I can train a classifier later and measure it against the rules. The ESP32 and LED matrix are not built yet; the flame engine and renderer are already written for them.

## What works now

- `engine/` and `render/` contain the C++17 mood engine and fire renderer. They run on the laptop and have native tests.
- `sim/` replays the real C++ engine over random sessions. In the current report, 1,000 sessions (167 simulated hours) reach all 8 moods with no stuck reactions and no sleep-rule failures.
- `focus/` is the local sensor. It stores 5 second windows with counts and timings, app names, one category word for a website, and check-in answers.
- `tools/labeller/` is the one week pilot app for macOS (menu bar) and Windows (tray). It has sessions, check-ins, drift warnings, meeting mode, pause, a 25 second self test, and a CSV export after 7 days.
- GitHub Actions runs the tests and builds unsigned packages for macOS (Apple silicon and Intel) and Windows.

The Mac app still needs a real permissions test, and the Windows build needs a smoke test on a separate PC. The pilot builds are unsigned, so the first launch needs "Open Anyway" on macOS or "More info" then "Run anyway" on Windows.

## Privacy

Flam-E saves when you type and click, not what you type. The full list is:

Saved: keystroke count and timing, click/move/scroll counts, the front app name, one category word for a browser tab (work, chat, social, video, email, meeting, web), and your check-in answers.

Read for a moment and then thrown away: the browser address or tab title, only to pick that category word.

Never saved: key identities, text, screenshots, page titles, URLs, messages, or mouse positions. Everything stays on the computer until the person sends the CSV themselves.

## Run it

You need Python 3.11, 3.12 or 3.13. Run these from the repo root.

macOS:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r tools/labeller/requirements-mac.txt
python -m tools.labeller.Main
```

Windows:

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r tools\labeller\requirements-windows.txt
python -m tools.labeller.Main
```

On macOS, allow Flam-E under Privacy & Security in both Accessibility and Input Monitoring, then quit and open it again. Use "Check that it works" in the menu once before starting.

## Build the app

macOS (build on the same chip type as the target Mac):

```bash
bash tools/labeller/BuildMac.sh
```

This makes `dist/Flam-E.app` and `dist/Flam-E.zip`.

Windows:

```bat
tools\labeller\BuildWindows.bat
```

This makes `dist\Flam-E\Flam-E.exe` and `dist\Flam-E-windows.zip`.

Both scripts use a clean virtual environment and run a `--selftest` on the built app.

## Tests

Install the Python test dependencies once:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r focus/requirements-dev.txt -r sim/requirements.txt
```

Then run:

```bash
python -m pytest -q
```

There are 245 Python tests. The C++ side has 43 engine tests and 23 renderer/animator tests, run with PlatformIO:

```bash
cd engine && pio test -e native
cd ../render && pio test -e native
```

## Layout

- `engine/`: event and mood rules, priorities, sleep and blow hold logic
- `render/`: 16x16 fire renderer and animator
- `sim/`: simulator and metrics around the real C++ engine
- `focus/`: PC focus sensor, storage, categories, warnings
- `tools/labeller/`: macOS/Windows pilot app, builds and tests
- `demo/`: native preview of the engine and renderer
- `assets/`: demo GIF
- `data/`: local logs only; no real data is committed

## What's next

1. Build the ESP32 and 16x16 LED matrix, and send the focus state over WiFi.
2. Collect labels from a few people for a week.
3. Train the focus classifier and compare it with the simple rules baseline.
4. Sign the macOS and Windows builds.

## Similar things

There are desk pets, focus timers, and LED notification displays already. I'm more interested in linking PC focus signals to a reactive pixel flame, with a privacy-first sensor and a measured classifier that has to beat a simple baseline.
