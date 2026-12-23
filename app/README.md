# Flam-E app

A window plus a tray / menu bar icon. It reads how you work (timing only, see `focus/README.md`), shows a 16x16 flame that reacts, and can mirror it to an ESP32 later. The ESP32 is optional.

```
app/service/   Python engine: sensor, classifier, history, settings, task set, off-task, rescue, shield, JSON line bridge
app/desktop/   Electron: main.js (tray, engine process), renderer/ (the five pages)
```

## What it does

- **Task set:** during the first three minutes of a session, work/reference/learning/AI windows that stay for 30 seconds join an in-memory task set. It is cleared when the session ends and never written to disk. Browser matching uses the host, not the browser name; Firefox falls back to normalized title words.
- **Off-task flag:** a contiguous two-minute social/video/games/shopping/news window outside the task set sets the database-only `off_task` column. CSV export and training features are unchanged and do not include it.
- **Quiet rescue:** after the sensitivity cooldown, an off-task episode can show “Still on task?” with `Take me back`, `I'm fine`, and `Allow this`. Shadow mode logs `would_offer` events without a card. Dismissing doubles the quiet time, and two dismissals silence rescue for the session.
- **Flow shield:** after ten continuous minutes of `locked in`, Flam-E keeps its own cards and growls quiet and tolerates one minute outside `locked in`. It ends at the two-hour cap, on pause/session end/task-lock off, or from the tray’s one-click off. Cap or manual off requires leaving `locked in` before re-arming.
- **OS quiet is opt-in:** `os_shield` defaults to off. When enabled, macOS Focus uses Shortcuts named `Flam-E Shield On` / `Flam-E Shield Off` (override with `FLAME_SHIELD_SHORTCUT_ON` / `FLAME_SHIELD_SHORTCUT_OFF`); Windows tries Focus Assist through PowerShell. Failures are reported and Flam-E still silences only its own cards and growls. OS quiet is restored on quit and on the next launch after a crash.

Privacy: browser titles and hosts are read in memory only, never stored in SQLite, events, logs, or CSV. Rescue cards display only `window_label` (browser host or app name). No screenshots are taken. Category words are `work`, `chat`, `social`, `video`, `music`, `email`, `meeting`, `learning`, `reference`, `ai`, `news`, `shopping`, `finance`, `games`, `web`, `other`.

## Run it

```
pip install -r app/service/requirements-mac.txt        # or requirements-windows.txt
cd app/desktop && npm install
npm run start:demo                      # fake activity, no permissions needed
npm start                               # real sensor (macOS needs Accessibility + Input Monitoring)
```

On macOS, macOS may also ask for Automation permission separately for each browser to read the current site host; Firefox does not provide a host. Set `FLAME_PYTHON` to pick another Python.

Run everything from the repo root, next to `focus/`: the engine imports it.
The screenshot script needs a browser once: `cd app/desktop && npx playwright install chromium`.

## Test

```
python -m pytest -q app
python app/desktop/tools/make_fixture.py && node app/desktop/tools/shots.mjs   # screenshots in app/desktop/tools/shots/
```

`app/service/demo.py` also has `run_scripted_sequence()` for the offline story: drift → shadow log → card → “I'm fine” → quiet period → flow shield on.

## Bridge commands

`start_session, end_session, pause{minutes}, resume, meeting{on}, get_state, get_settings, set_settings{values}, get_day{day}, get_week{day}, nudge_feedback{id,fair}, rescue_response{response}, shield_off, shutdown, delete_recent{minutes}, delete_all, export{path,include_apps}`

Events: `ready, state, settings, day, week, nudge, rescue, blind, deleted, exported, error`.

Settings include `warnings, sensitivity, pause_in_meetings, away_after_minutes, open_at_login, mirror_to_device, device_brightness, shadow_mode (default true), task_lock (default true), os_shield (default false)`.
