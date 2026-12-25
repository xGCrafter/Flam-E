# Flam-E focus sensor (Phase 5)

Logs timing-only signals from the PC every 5 seconds into a local SQLite file.
This is the input for the focus classifier (Phase 6). Nothing is sent anywhere yet.

## What is stored (one row per window)

| field | meaning |
|---|---|
| `start`, `end` | window bounds, unix seconds |
| `app` | name of the frontmost app at the end of the window |
| `app_switches` | how many times the frontmost app changed in the window |
| `key_presses` | number of key presses (count only) |
| `key_interval_mean`, `key_interval_std` | seconds between key presses (timing only). Mean needs 2+ presses, std needs 3+; otherwise empty, not 0 |
| `mouse_events` | number of mouse moves and clicks (count only) |
| `idle_seconds` | seconds since the last key or mouse event |
| `scroll_events` | number of scroll ticks (count only) |
| `app_category` | one word for the app: work, chat, social, video, music, email, meeting, learning, reference, ai, news, shopping, finance, games, web, other |
| `site_category` | same words, for the front browser tab only (see below) |
| `label` | 1 to 5 focus score from the labeling tool; empty until you label that period |
| `activity` | what the person said they mostly did: reading, writing, coding, watching, chatting, browsing, other |
| `phone` | answer to "did you pick up your phone and get distracted?": 0 no, 1 once, 2 a few times |

## What is never stored

- which key was pressed, or any text
- mouse positions
- window titles, page titles, URLs, or file names
- screenshots

The key listener ignores the key argument and records only the time. `WindowSummary` has no field that could hold content, and a test checks that.

**The one exception to look at:** to tell "scrolling a social site" from "reading docs" in the same browser, `sources_macos.window_context_for()` reads the address of the front tab in memory. It turns it into one category word inside `categories.site_category()` (only the host name is looked at) and passes the raw host to the optional `FocusSampler` context hook (the app's in-memory task set) before dropping it. The address/title is never returned as data, printed, logged, or stored. If you do not want this, do not pass `context_source` to `FocusSampler`. `docs/AGENTS.md` says the same thing: URLs and titles are never stored, only the category word computed from them and an ephemeral task signature. On Windows and for Firefox the browser's window title is used the same way (read, turned into one word, dropped). No screenshots are taken. Rescue cards show only the browser host or app name, never a title.

New category words used by the rules: `music`, `learning`, `reference`, `ai`, `news`, `shopping`, `finance`, `games`.

## Run it (macOS)

```
python3 -m venv focus/.venv && source focus/.venv/bin/activate
pip install -r focus/requirements-dev.txt   # pynput + pytest
python -m focus.run --db data/focus.sqlite
```

macOS needs three permissions for the terminal app you run this from:

- **Accessibility** and **Input Monitoring**: without them no key or mouse events arrive, and everything looks idle.
- **Automation** (control "System Events"): without it the frontmost app cannot be read, so `app` is empty and `app_switches` stays 0. A warning prints once if this happens.

Tests (no OS access needed):

```
python -m pytest focus -q
```

## Labels and the classifier (Phase 6)

- Windows in one period share a label, so they are not independent. Split train and test by period, day or person (leave one person out), never by random row. The export's `slot` column groups them.
- Build features per period (for example 5 or 15 minute summaries: switches, mean typing rate, idle fraction, scroll rate, category shares) and predict the period's score.
- Warnings change behaviour. The export has `nudge_recent` (1 if a warning came in the 10 minutes before the window) so you can drop or model those windows. Every warning and its Fair / I was working answer is in the `nudges` table: that is the second metric (how many warnings were right).
- `phone` is a strong extra label: a slot with 2 means the distraction was off-screen, which the sensor cannot see.
- Check the score balance in `--status` before training. Predicting the most common score is the baseline to beat.
- Different people use 1 to 5 differently. Keep `participant` in the data and evaluate on people the model has not seen.

## Status and limits

- **Tested:** the summary maths, storage, and sampler logic (see the test count in `docs/LOG.md`, with fake input and fake clock).
- **Not tested yet:** `sources_macos.py`, `run.py`, the live prompt and notification in `Label.py`, and the Mac app screens (see above). They need a real Mac with permissions granted. Expect to fix small issues there.
- **macOS and Windows.** Linux app detection is not written.
- **Frontmost-app polling** runs `osascript` once a second. It's simple and slow-ish, which is fine at this rate.
- **Key timing** is a coarse proxy for typing rhythm. It does not tell apart reading, thinking, and talking.

## Labelling tool

The one-week labelling app for friends (Mac menu bar and Windows tray) lives in its own repository: [Flam-E-labeller](https://github.com/xGCrafter/Flam-E-labeller). See its README.
