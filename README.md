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

- `app/` is the focus companion: an Electron window and Python engine with focus sessions, a temporary in-memory task set learned from the first three minutes of work, a database-only off-task flag, a quiet “Still on task?” rescue card, and a flow shield for sustained `locked in` work.
- `engine/` and `render/` contain the C++17 mood engine and fire renderer. They run on the laptop and have native tests.
- `sim/` replays the real C++ engine over random sessions. In the current report, 1,000 sessions (167 simulated hours) reach all 8 moods with no stuck reactions and no sleep-rule failures.
- `focus/` is the local sensor. It stores 5 second windows with counts and timings, app names, one category word for a website, and check-in answers.
- `train/` turns labeller exports into a model card and a plain JSON classifier that the app can load; without one the hand-written rules decide.
- The one week pilot labeller lives in its own repository: [Flam-E-labeller](https://github.com/xGCrafter/Flam-E-labeller).
- GitHub Actions runs the tests on macOS and Windows and the native C++ tests on Linux.

The Mac app still needs a real permissions test, and the Windows build needs a smoke test on a separate PC. The pilot builds are unsigned, so the first launch needs "Open Anyway" on macOS or "More info" then "Run anyway" on Windows.

## Privacy

Flam-E saves when you type and click, not what you type. The full list is:

Saved: keystroke count and timing, click/move/scroll counts, the front app name, one category word for a browser tab (`work`, `chat`, `social`, `video`, `music`, `email`, `meeting`, `learning`, `reference`, `ai`, `news`, `shopping`, `finance`, `games`, `web`, `other`), and your check-in answers.

Read in memory only and then thrown away: the browser address or tab title, used to pick that category word and to match the current session’s temporary task set. Rescue cards show only the browser host or app name, never a title.

Never saved: key identities, text, screenshots, page titles, URLs, messages, or mouse positions. Everything stays on the computer until the person sends the CSV themselves. The off-task flag is stored only in the local database, never in the CSV or training features.

## Run it

You need Python 3.11, 3.12 or 3.13 and Node.js for the Electron window. Run these from the repo root.

macOS:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r app/service/requirements-mac.txt
cd app/desktop && npm install && npm run start:demo
```

Windows:

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r app\service\requirements-windows.txt
cd app\desktop
npm install
npm run start:demo
```

`start:demo` uses fake activity and needs no permissions. It writes to a separate disposable `focus-demo.sqlite` in the app's data folder (cleared before each demo start), so real history in `focus.sqlite` stays clean. Use `npm start` for the real sensor. On macOS, allow Flam-E under Privacy & Security in Accessibility and Input Monitoring; browser hosts also need Automation permission separately for each browser when macOS asks (Firefox does not provide a host for its browser address). Then quit and open Flam-E again.

The sample day in Settings is display-only and never changes real settings or data. While shadow mode is on, the rescue log can be reviewed read-only with:

```bash
python -m app.service.shadow_review --days 3
```

The one week pilot labeller (menu bar app, labels, CSV export, and unsigned builds) is in the [Flam-E-labeller](https://github.com/xGCrafter/Flam-E-labeller) repository.

## Tests

Install the Python test dependencies once:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r focus/requirements-dev.txt -r train/requirements.txt -r sim/requirements.txt
```

Then run:

```bash
python -m pytest -q
```

The full Python suite has 173 passing tests and no skipped tests. The short Electron smoke checks run with `npm run smoke` from `app/desktop` and use a temporary profile. The C++ side has 43 engine tests and 23 renderer/animator tests, run with PlatformIO:

```bash
cd engine && pio test -e native
cd ../render && pio test -e native
```

## Layout

- `app/`: Electron window and Python engine (task set, off-task flag, rescue, flow shield)
- `engine/`: event and mood rules, priorities, sleep and blow hold logic
- `render/`: 16x16 fire renderer and animator
- `sim/`: simulator and metrics around the real C++ engine
- `focus/`: PC focus sensor, storage, categories, warnings, shared features
- `train/`: CSV → model card and classifier model
- `demo/`: native preview of the engine and renderer
- `assets/`: demo GIF
- `data/`: local logs only; no real data is committed
- [Flam-E-labeller](https://github.com/xGCrafter/Flam-E-labeller): the one week pilot labeller app

Design notes and the approved demo walkthrough: [Claude share](https://claude.ai/share/a3662847-ba3a-433c-a76a-faec67eafa85).

## What's next

1. Build the ESP32 and 16x16 LED matrix, and send the focus state over WiFi.
2. Collect labels from a few people for a week.
3. Train the focus classifier and compare it with the simple rules baseline.
4. Sign the macOS and Windows builds.

## Similar things

There are desk pets, focus timers, and LED notification displays already. I'm more interested in linking PC focus signals to a reactive pixel flame, with a privacy-first sensor and a measured classifier that has to beat a simple baseline.
