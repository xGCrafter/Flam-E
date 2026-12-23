# Flam-E app

A window plus a tray / menu bar icon. It reads how you work (timing only, see `docs/AGENTS.md`), shows a 16x16 flame that reacts, and can mirror it to an ESP32 later. The ESP32 is optional.

```
app/service/   Python engine: sensor, classifier, history, settings, JSON line bridge
app/desktop/   Electron: main.js (tray, engine process), renderer/ (the five pages)
```

## Run it

```
pip install -r app/service/requirements-mac.txt        # or requirements-windows.txt
cd app/desktop && npm install
npm run start:demo                      # fake activity, no permissions needed
npm start                               # real sensor (macOS needs Accessibility + Input Monitoring)
```

Set `FLAME_PYTHON` to pick another Python.

Run everything from the repo root, next to `focus/`: the engine imports it.
The screenshot script needs a browser once: `cd app/desktop && npx playwright install chromium`.

## Test

```
python -m pytest app
python app/desktop/tools/make_fixture.py && node app/desktop/tools/shots.mjs   # screenshots in app/desktop/tools/shots/
```

## Bridge commands

`start_session, end_session, pause{minutes}, resume, meeting{on}, get_state, get_settings, set_settings{values}, get_day{day}, get_week{day}, nudge_feedback{id,fair}, delete_recent{minutes}, delete_all, export{path,include_apps}`

Events: `ready, state, settings, day, week, nudge, blind, deleted, exported, error`.
