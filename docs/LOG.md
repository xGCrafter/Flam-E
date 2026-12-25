# Flam-E project log (newest first)

Flam-E is a 16x16 color pixel-flame desk companion on one ESP32. It reacts to
breath (mic) and touch, and mirrors PC events over WiFi with a DUM-E-style
earnest helper personality. As of Dec 16 it is a **focus companion**: a PC
sensor measures focus signals, a classifier estimates focus, and the creature
shows the state. CS portfolio project.

**Current state (Dec 25, 2026):** Python suite 173 passing, 0 skipped; engine 43/43,
render 23/23, simulator 45/45. The focus companion app now has sessions, an
in-memory task set, a database-only off-task flag, quiet rescue in shadow mode,
and a locked-in flow shield with opt-in OS quiet. The one-week labeller lives in
[Flam-E-labeller](https://github.com/xGCrafter/Flam-E-labeller). `/demo` still runs
the real engine + animator + renderer. Hardware (Phase 4) can be bought in parallel.

---

## 2026-12-25 — Final review fixes before shadow dogfood

**Fixed**
- `app.service.main` now refuses `--demo` when `--db` resolves to the real
  `focus.sqlite`, so demo activity can never touch real history. Demo runs use
  `focus-demo.sqlite`.
- “Allow this” no longer whitelists a whole browser site by host name: the allowed
  snapshot drops the host and matches only by title words. Host-only browser
  snapshots cannot be allowed.
- The privacy test now scans raw database files (including WAL/SHM) and every
  exported file on disk for the unique title and host, not just SQL rows.
- Replaced stale `tools/labeller/` references in `focus/README.md`,
  `focus/nudges.py`, and `train/data.py` with the separate `Flam-E-labeller`
  repository.
- Replaced the skipped `tools.labeller` import test with a real `train/`
  column-contract test, plus a check that `off_task` is refused.

**Verified**
- Full suite: 173 passed, 0 skipped.
- Electron smoke checks: all 5 passed.

---

## 2026-12-24 — Title matching and shadow quiet fixes

**Fixed**
- Firefox/Windows title matching no longer treats one shared word as enough:
  it needs 2 shared words or at least half of the shorter title's words. Please
  note that two-word titles can still match on one shared word under the half
  rule. Added `how`, `what`, `new`, `best`, `guide` to the ignored words.
- A shadow-mode would-be offer now starts the same quiet period as a live offer,
  so it no longer fires on the next tick and burns the two-offer cap immediately.
  The scripted demo now waits through that quiet period before showing the card.

**Verified**
- Full suite: 157 passed, 1 skipped.

---

## 2026-12-23 — Focus companion: task set, off-task flag, rescue and flow shield

Design walkthrough: [Claude share](https://claude.ai/share/a3662847-ba3a-433c-a76a-faec67eafa85).

**Decided**
- Keep `xGCrafter/Flam-E` as the main repo; the pilot labeller moved to a fresh
  `xGCrafter/Flam-E-labeller` repository, with no force-push or history rewrite.
- Task matching uses an in-memory task set: windows in `work`, `reference`,
  `learning`, or `ai` that stay for 30 seconds during the first three minutes of a
  session join as app + host + normalized title words. It clears when the session
  ends. Browser matching never whitelists a site merely because the browser app is
  in the set; Firefox matches normalized title words because it has no host.
- Off-task is a database-only flag after two contiguous minutes in `social`,
  `video`, `games`, `shopping`, or `news` outside the task set. It never enters
  CSV export or training features.
- Rescue is quiet by default in practice: shadow mode logs `would_offer` without a
  card; cards use exactly “Still on task?”, “Take me back”, “I'm fine”, and “Allow
  this”. Two offers per session max; dismissing doubles quiet time and two
  dismissals silence rescue for the session. Rescue only offers, never forces a
  switch. Cards show only the safe label (browser host or app name), never titles.
- Flow shield follows `locked_in`, not the whole session: on after 10 continuous
  minutes, off after leaving `locked_in` for more than one minute, hard cap two
  hours, and off on pause/session end/task-lock off/manual off. Cap or manual off
  requires leaving `locked_in` once before re-arming. In-app quiet silences only
  Flam-E's own cards and growls; OS DND / Focus Assist is opt-in (`os_shield`
  default false), reports failures, falls back to in-app quiet, and is restored on
  quit or the next launch after a crash.
- Privacy: browser titles/hosts are read in memory only and never stored in
  SQLite, events, logs, or CSV; no screenshots. Category words are `work`, `chat`,
  `social`, `video`, `music`, `email`, `meeting`, `learning`, `reference`, `ai`,
  `news`, `shopping`, `finance`, `games`, `web`, `other`.

**Built**
- Repo split: main keeps the app, `focus/`, `train/`, engine/render/sim/demo;
  labeller moved to `Flam-E-labeller`; CI and release workflow adjusted.
- `app/service/task_set.py`, ephemeral context plumbing in `focus/sources_*.py` and
  `focus/sampler.py`, `app/service/off_task.py`, `app/service/rescue.py`, and
  `app/service/shield.py` / `os_quiet.py`.
- `focus/store.py`: additive `off_task` migration and `rescue_events` table, both
  cleared by delete operations; CSV schema unchanged.
- Settings: `shadow_mode` (true), `task_lock` (true), `os_shield` (false), plus
  desktop toggles, privacy/Automation copy, safe rescue card, tray quiet/shield
  state and one-click shield off.
- `app/service/demo.py`: `run_scripted_sequence()` walks drift → shadow log → real
  card → “I'm fine” → quiet period → flow shield on.
- Tests added for task set/context, off-task flag/CSV invariance, rescue/bridge,
  desktop static contracts, shield timing/cap/recovery/OS failures, end-to-end
  privacy, and the scripted demo sequence.

**Verified**
- Full suite: `155 passed, 1 skipped in ~28s` with Python 3.11.
- Step commits: `2c1f052` split, `6818838` task set, `5314c15` cleanup,
  `71144e9` off-task, `053df1b` rescue, `5d561c1` desktop, `2d8cce8` shield;
  `feat/task-set-rescue` pushed to main repo and `Flam-E-labeller` pushed.

**Next**
- Run the real macOS sensor with Accessibility + Input Monitoring + browser
  Automation permissions over a real day; smoke-test Windows Focus Assist.
- Collect pilot labels in `Flam-E-labeller` and train/evaluate with `train/`.

---

## 2026-12-19 — Menu bar app built (code; .app not built yet)
**Built**
- `focus/app/`: menu bar app (rumps + AppKit). Mood icon from the real sprites in
  `docs/preview`; only the grumpy sprite is new (made from the content sprite by
  `make_sprites.py`). Charcoal check-in card (1-5 + phone question) and grumpy
  warning card with Fair / I was working. Non-activating panels, so pop-ups are not
  app switches. Onboarding with consent and nickname.
- New signals: `scroll_events`, `app_category`, `site_category` (browser tab turned
  into a category word on the Mac, address thrown away). `categories.py`.
- `nudges.py`: baseline warning rules and mood. `settings.py`: 7 day week, check-in
  interval 15 to 20 min, meeting and pause switches. After 7 days the app stops by
  itself and saves `FlamE-<name>-week.csv` to the Desktop.
- Export has phone, scroll, categories and `nudge_recent`; app names blank by default.
- `focus/setup_app.py` + `focus/build_app.sh` (py2app), `focus/app/FOR_FRIENDS.md`.
- Tests: 102 passing (focus). Found and fixed: scrolling was not counted as input.

**Decided**
- Website detection stores a category word only. `docs/AGENTS.md` privacy line still
  says "never store URLs": it needs the one-line change described in focus/README.md.
- Warnings on all week (owner's call). `nudge_recent` and the nudge table keep the
  labels analysable.

**Next**
- Run `bash focus/build_app.sh` on a Mac; run the app yourself for a day; fix what the
  Mac parts do wrong (none of panels.py, main.py or the .app build has run yet).
- Then send the zip and FOR_FRIENDS.md to the cousins.

---

## 2026-12-18 — Phase 5b labeling built
**Built**
- `focus/labeling.py`: 15 min slots, one 1-5 score written to every window in
  the slot, skip, undo, pending slots (skips idle slots and slots where the
  logger was off), status, CSV export with `participant` and `slot`, merge.
- `focus/label.py`: separate terminal tool (keys 1-5, s, u, l, q), macOS
  notification, `--status`, `--export`, `--merge`.
- `store.py`: new `label_log` and `prompts` tables (created automatically).
- 25 new tests (`focus/tests/test_labeling.py`); focus total 49 passing.
- `.gitignore`: added `data/*.sqlite` and `data/exports/` (the log said it was
  done, but it was missing).

**Decided**
- Friends label on their own Macs and send an export CSV (no server). App names
  are blanked in exports unless `--keep-apps`. Evaluation splits by person.

**Next**
- Run logger + labeler on a Mac for a real day; fix issues in the macOS parts.

---

## 2026-12-16 (latest 6) — ESP32 listing found on Amazon.in

- Amazon.in ESP32 NodeMCU 30-pin (CP2102) is Rs 559; Robocraze's own site was Rs 440 earlier today. Prefer Robocraze if shipping is low. Total about Rs 1,600 to 1,900.

---

## 2026-12-16 (latest 8) — Display decision reversed: ready 16x16 panel

**Decided**
- Owner accepts going over the Rs 300 rule for the display. Buy the Probots flexible 16x16 panel, Rs 1,699, in stock (pickup shown at Nagarbhavi). This replaces the tiled 8x8 plan, which stays as the backup.
- No tile-aware `ledIndex` needed; verify the single panel's wiring order on arrival.
- Total kit about Rs 2,800 to 3,100. `docs/SHOPPING.md` rewritten as one final list.

---

## 2026-12-16 (latest 7) — Matrix decided (superseded by the entry above)

- Checked the CLUB BOLLYWOOD 16x16 panel from the owner's screenshot: Rs 1,804, 1 in stock, delivery 1 Jan. Rejected. Display stays four Robocraze 8x8 tiles (Rs 532 on sale).

---

## 2026-12-16 (latest 6) — Amazon.in links recorded

- Added the owner's six Amazon.in links (cleaned to /dp/ASIN) to `docs/SHOPPING.md`. Pages could not be opened (site blocks automated reads); details come from screenshots.
- ESP32 is Rs 559 on Amazon.in versus Rs 440 on robocraze.com. The CLUB BOLLYWOOD matrix link has no price or size on record; still open.

---

## 2026-12-16 (latest 5) — Mic picked; expansion board rejected

- Mic: ROBODUINO GY MAX4466, Rs 199. Power from 3V3. Header needs soldering. Total now about Rs 1,600 to 1,800.
- The 30-pin expansion board (Rs 229) is not an ESP32; skipped. ESP32 still to buy.

---

## 2026-12-16 (latest 4) — Small parts picked on Amazon.in

- Resistor: Shekki 330 ohm, pack of 20, Rs 39. Capacitor: Mifra 1000 uF 25 V, pack of 5, Rs 145. Jumper wires + breadboard: Lalitha 120-piece set (price unreadable in the screenshot; check). Recorded in `docs/SHOPPING.md`; total now about Rs 1,500 to 1,800.
- Rejected the Rs 378 Lalitha starter kit (over the Rs 300 rule, component values not stated).

---

## 2026-12-16 (latest 3) — First Mac run of the focus logger

**Found**
- Frontmost-app logging works on the Mac (Finder, Terminal, switches counted), so Automation permission is fine.
- Key and mouse counts were 0: pynput printed "This process is not trusted", meaning Terminal lacks Accessibility / Input Monitoring. Every window then looks idle.
- Windows were 6 s apart, not 5: the loop slept a full second between checks.

**Built**
- `NoInputWatchdog`: warns once on stderr after 6 windows (30 s) with no key or mouse events.
- `run.py` sleeps only until the next tick and keeps the 5 s grid; it still restarts from now after a long pause.
- 24 focus tests.

**Next**
- Grant Accessibility and Input Monitoring to Terminal (System Settings > Privacy & Security), restart Terminal, rerun, check key and mouse counts are non-zero while typing.

---

## 2026-12-16 (latest 2) — Budget rule; tiled 8x8 display

**Decided**
- Budget rule: each part about Rs 300 or less (ESP32 is the exception at Rs 440).
- Display: tile four Robocraze 8x8 WS2812B panels (Rs 133 each on sale) into 16x16 instead of the Rs 1,700 ready panel. Total kit about Rs 1,200 to 1,500.

**Built**
- `docs/SHOPPING.md` rewritten; HANDOFF section 5 updated.

**Next**
- When the tiles arrive: confirm DIN/DOUT chaining, trace the wiring order, then write a tile-aware `ledIndex` (needs owner approval; it touches `/render`).
- Amazon.in prices could not be read (site blocks automated access). Check them by hand.

---

## 2026-12-16 (later 2) — Blowing stays; hardware shopping list

**Decided**
- Blowing stays in as a core fun interaction. Only the breath ML classifier is optional (Phase 8).
- Owner will run the focus logger on a Mac.

**Built**
- `docs/SHOPPING.md`: checked India prices and stock. Matrix about Rs 1,699, ESP32 Rs 440, MAX4466 out of stock at two sellers. Kit about Rs 2,400 to 2,700.
- Found the panels are 160 mm / 10 mm pitch, not 80 mm / 5 mm. Updated HANDOFF 5 and 5.1.

---

## 2026-12-16 (later) — Review fixes for the focus sensor

**Built**
- `store.connect` creates missing parent folders (a fresh checkout crashed with "unable to open database file").
- `key_interval_std` is empty with fewer than 3 presses, not 0.0.
- Sampler no longer drops an event stamped just before a window boundary.
- `run.py` resets the next tick from the clock (no burst of tiny windows after Mac sleep); `--window` must be > 0.
- macOS Automation permission documented; `frontmost_app()` warns once when it fails.
- `focus/requirements-dev.txt` adds pytest; `data/.gitkeep` added; 22 focus tests pass.
- Docs: fixed locked-in contradictions, AGENTS.md path, missing README noted, sim venv notes, PC-event wording.

**Not changed:** HANDOFF lines 20 and 272 ("I write the engine") are the owner's own statements and are left as written.

---

## 2026-12-16 — Redefined Flam-E as a focus companion; Phase 5 started

**Decided**
- Flam-E is now a focus companion. The creature is the display; the main ML
  project is the focus classifier, measured against a rule baseline.
- Focus is scored per session only. No streaks or multi-day stats (the old
  Tamagotchi-style idea stays banned).
- Privacy: the focus sensor stores timing and app names only. No key
  identities, text, mouse positions, window titles or screenshots. Raw logs are
  gitignored.
- Breath recognition (old Phase 6) becomes optional (Phase 8). Breath stays as a
  label input and a "puff to wake" gesture.
- "Locked in" / focus mode comes back as part of the focus plan (Phase 7).
- Phase 5 PC link is now the focus sensor. The notification agent idea is
  deferred.

**Built**
- `focus/summary.py`: turns timestamps into one `WindowSummary` per window
  (key count, key interval mean and std, mouse count, app switches, idle time).
  Fixed a falsy-zero bug in the idle calculation during review (a timestamp of
  0.0 was treated as missing).
- `focus/store.py`: SQLite table with a nullable `label` column for Phase 5b.
- `focus/sampler.py`: thread-safe `InputRecorder` and an injectable
  `FocusSampler` (fake clock and app source in tests).
- `focus/sources_macos.py` and `focus/run.py`: pynput listeners (key presses
  are timed, never read) and frontmost-app polling via osascript. **Not run on a
  Mac yet.**
- `focus/tests/test_focus.py`: 22 tests. Includes a test that the
  summary has no field that could hold content.
- `focus/README.md`: what is stored, what is never stored, how to run, limits.
- Docs updated: HANDOFF (purpose, build plan, next steps, backburner), AGENTS
  (project description, core areas, repo layout), .gitignore (`data/*.sqlite`).

**Next**
- Run `python -m focus.run --db data/focus.sqlite` on a Mac with Accessibility
  and Input Monitoring granted. Check one hour of rows makes sense.
- Phase 5b: a labeling prompt every 15 minutes (terminal for now).
- Owner to confirm: breath classifier is optional, not core.

---

## 2026-12-16 — Review + tighter stuck metric

**Decided**
- `stuck_violations` must bound a reaction from its last *effective* trigger.
  Events that definitely cannot interrupt the mood they arrive in (anything
  during BlownOut, a GentlePuff during Relighting, a low blow during Scared)
  no longer stretch the bound, so a genuinely stuck reaction cannot hide behind
  rejected input.
- Exception: a rejected blow that is still held keeps breath on, and
  `setBlowHeld` can extend an active blow, so held events still count.
- Stay conservative where acceptance is ambiguous: a Pet can restart a
  GentlePuff Happy, so that case still counts. A legal reaction is never
  flagged; the metric just gets tighter where rejection is certain.
- Read the mood at the event's replay tick, not at `at - 1e-6`: replay emits a
  mood change at `t + dt`, which made an event arriving just after a reaction
  ended look rejected (seed 317 exposed this).

**Built**
- `sim/metrics.py`: `stuck_violations` filters events through a mood ->
  active-priority check before measuring the bound; docstring explains it.
  Removed the stale "PROPOSED" label from the module docstring.
- `sim/tests/test_sim.py`: the stuck test now also checks a synthetic stuck
  BlownOut span with a rejected Pet inside it (old metric passed it, new one
  reports 1), and that a rejected held blow still extends the bound.
- Merged the duplicated LOG: the Dec 14 entry was appended after the old log,
  so it moved above the Dec 13 entry and the extra header/footer was removed.
  Current state and test commands now match the Dec 15 code.

**Verified**
- Engine 43/43, render 23/23, simulator 45/45.
- `python -m sim.run_all` regenerates `sim/REPORT.md` with 0 stuck / 0 sleep /
  0 relight violations over 1,000 sessions (70,312 events, 167 simulated hours).

**Next**
- Phase 5 desktop agent or Phase 6 breath baseline; price the matrix.
- Cleanups still open: `.gitignore` for `sim/.build/` and `.pytest_cache/`,
  the late-hold edge, the duplicate replay row, and the stale HANDOFF line that
  still says Relighting is not wired.

---

## 2026-12-14 — Blow-out relights + 1,000-session report

**Decided**
- A blow-out now relights: BlownOut, then Relighting (1.5 s, lowest priority),
  then Content. A GentlePuff cannot interrupt Relighting; HardBlow, Pet,
  Notification and another BlowOut can.
- Phase 2 is done: the metrics are rule conformance, priority/sleep/relight
  invariants, and coverage on 1,000 random 10-minute sessions.

**Built**
- Engine: Relighting wired into the reaction table (7 new tests, 1 updated).
- Replay tool: hold tracking keeps a running `heldUntil` instead of rescanning
  every step.
- Simulator: `random_sessions.py`, `report.py`, `REPORT.md`,
  `requirements.txt`, mood-share and stretch plots (7 total), README results
  and how-to-run; 45 tests (43 engine, 23 render).

**Verified (1,000 sessions)**
- 1,000 seeded sessions (0-999), 600 s each = 166.7 h, 70,312 events, dt 0.05.
  Mean event gap 8.6 s predicts ~69.8k events, so the count is sane.
- Rule conformance, held timing, priority, sleep and relight checks: 0
  violations; all 8 moods reached.
- Time share: Content 49.0%, Sleepy 28.7%, Happy 9.5%, BlownOut 4.7%,
  Frustrated 3.4%, Curious 2.3%, Relighting 1.6%, Scared 0.8%.
- Reach: Scared 85.6%, BlownOut/Relighting 99.9%, the rest 100%.
- Reaction stretches: median 3.0 s, p99 10.1 s, longest 23.2 s. The p99 is the
  longest single reaction (8.6 s held BlowOut + 1.5 s relight); 23.2 s means
  chained reactions, not one stuck reaction.

**Review notes**
- The stuck bound used rejected events too; tightened on Dec 16.
- Caveats: the global `heldUntil` can keep a `hold=0` blow held when it
  overlaps an earlier hold; `SESSION_DT=0.05`; spans still running at session
  end are skipped; `REPORT.md` is generated, not asserted by pytest.

**Next**
- Phase 5 desktop agent or Phase 6 breath baseline.

---

## 2026-12-13 — Blow strength/holding + Phase 2 simulator

**Decided**
- Blow strength scales the three blow events only (GentlePuff, HardBlow,
  BlowOut): `scale = 0.6 + 0.8 * strength`, so 0.5 is exactly 1.0x (old
  timing) and the original tests stay valid. Pet/Notification are fixed.
- Holding a blow keeps its mood alive. Held time counts toward the base; past
  the base the mood hovers, capped at 8 s of holding, then a 0.6 s recovery
  tail. A short tap still gets its full scaled duration.
- Locked-in is dropped from Phase 1 and moved to the backburner (a PC-side
  busy/focus mode, unplanned). The engine keeps `setLockedIn` as a test hook.
- The Engine decides the discrete mood; the Animator owns smooth motion. Mood
  changes never hard-cut.

**Built**
- Engine: `handleEvent(Event, float strength = 0.5f)`, `setBlowHeld(bool)`,
  public `blowScale(float)`, private blow state. Default 0.5 preserves the old
  timings. 19 new tests in `engine/test/test_blow/test_blow.cpp` → 36 engine
  tests.
- Demo: passes strength into the Engine and calls
  `engine.setBlowHeld(breathLeft > 0)` every frame; headless logs the
  strength/hold-dependent timings. `1-9` picks strength, holding keeps blowing.
- Replay tool: `engine/tools/replay.cpp` reads `at,event,[strength],[hold]` TSV,
  steps the **real Engine**, and prints a `t,mood` CSV.
- Simulator `/sim`: `replay.py` (builds/runs the tool, loads pandas),
  `scenarios.py`, `metrics.py`, `plots.py`, `run_all.py`, `README.md`, and
  `tests/test_sim.py` (34 pytest cases). Five plots:
  mood timeline, strength sweep, hold sweep, priority matrix, reaction table.
- Docs: HANDOFF §9 Phase 1 done / §10 counts / §11 toolchain / §13 status /
  §14 backburner; LOG updated.

**Verified**
- Engine 36/36, render 23/23 (12 renderer + 11 animator), simulator 34/34.
- Priority matrix: 0 unexpected outcomes; five PNGs render.
- Demo headless: GentlePuff 0.90 → 3.43 s; GentlePuff 0.40 held 2.0 s →
  2.36 s; HardBlow 1.00 → 3.57 s; Notification → 1.3 s; BlowOut 1.00 →
  5.57 s (frame-rounded, matches the rule).

**Review notes (open)**
- Late-hold edge: `engine/src/engine.cpp:147` refunds pre-hold decay when
  `setBlowHeld(true)` starts after the reaction has run. Repro: 0.5 s idle
  then 0.5 s hold → 3.11 s vs the expected 2.60 s. Normal pipeline starts
  holding with the event, so tests don't hit it. Decide if classifier latency
  makes it matter.
- `.gitignore` should add `sim/.build/` and `.pytest_cache/`;
  `sim/.build/replay` is a compiled binary that would otherwise be committed.
- `sim/scenarios.py:36` `demo_session()` omits the demo's 31.0 s GentlePuff
  (`demo/main.cpp:244`), so its "demo session" plot is a different timeline.
- `engine/tools/replay.cpp:158` prints a duplicate final mood row (cosmetic;
  `test_single_puff_timeline` encodes it).
- `sim/.venv` was actually missing (docs claimed Python 3.11); it was recreated
  on Python 3.15 to run the suite. HANDOFF §11 / AGENTS line 47 should say
  3.11+ (and drop `pillow` or install it).
- Docs drift: HANDOFF §9 Phase 2 isn't marked built; §13 items 4/7 stale;
  AGENTS `/demo` line lacks the Animator.
- `render/#` (stray 16x16 PPM) was removed — resolved.

**Next**
- Pick which `sim/metrics.py` measurements count as the Phase 2 result.
- Price the 16x16 WS2812B color matrix in India.
- Optional cleanups above; decide the late-hold edge.

---

## 2026-12-12 (evening) — Animator + Pose renderer

**Built**
- New `render/include/flam_e/animator.h` + `render/src/animator.cpp`: smooth
  continuous motion on top of the discrete engine. `Pose` struct; eased
  height/width/heat/lean/sway/sparks/tongues/eyeY; spring lean (stiffness 70,
  damping 9.5); breath attack/release; idle blink, glance, flare; notification
  "!" mark; breath strength scaling; layer weights (awake/sleepy/cold);
  deterministic.
- Renderer refactored: `Pose`, `poseForMood`, `renderPose`; layered band levels
  blended by weights, then colored. `renderFrame` =
  `renderPose(poseForMood(mood, tick), tick, seed)`.
- New `render/test/test_animator/test_animator.cpp` (11 tests): breath
  strength/length, spring release, gradual sleep, no-cut transitions, "!",
  strength scaling, determinism, eyes stay off the bed, `renderFrame` equals
  the rest pose.
- Render suite 23 (12 renderer + 11 animator); engine 17 at the time.
- Demo upgraded: Animator integration, live breath, `1-9` strength,
  hold-to-blow, nicer terminal blocks (`▇` / `·`), `--plain`; headless logs
  peak lean and mood changes.
- `docs/preview/sheet.jpeg`: contact sheet of mood frames.

---

## 2026-12-12 (afternoon) — PC demo

**Built**
- `/demo` (`demo/main.cpp`, `demo/run.sh`): real Engine + Renderer in the
  terminal at 14 fps. Keys for events, lock-in, quit; `--script` built-in
  timeline; `--headless` fixed-step logging.
- Docs updated: AGENTS layout, HANDOFF §8/§9/§10/§11/§13. Clarified Wokwi is
  optional and `/demo` is the PC demo, not the simulator.

---

## 2026-12-12 (late morning) — Snapshots, enclosure, previews

**Built**
- `render/tools/snapshot.sh`: tick range → numbered PPM series + GIF via
  ffmpeg. Generated all 8 moods × 48 frames.
- GIFs copied to `docs/preview/`: content, happy, curious, scared, frustrated,
  sleepy, blownout, relighting. `.gitignore` ignores
  `render/snapshots/**/*.ppm`, keeps GIFs.
- Removed dead renderer code (`fireColor`, old stop palette, unused helpers).

**Decided**
- Enclosure/presentation (HANDOFF §5.1): 3D-printed 16x16 grid mask (opaque
  matte-black walls) + thin 1–1.5 mm diffuser (frosted acrylic / white-
  translucent PLA). Off-state must read as a clean black grid. Window ≈
  pitch − 1 mm, walls 1–1.2 mm, depth 1.5–2 mm, with a test coupon. Frame,
  back and stand. Measure the real panel before printing.

---

## 2026-12-12 (early) — Renderer tuned to the reference

**Built**
- Owner rewrote `render.cpp`: 12 flat bands sampled from `target.png`; squat
  wide pyramid + flickering tongues; eyes at row 8/9; solid, non-popping
  Sleepy/BlownOut coals; breathing/lean. Render tests expanded to 12.

**Decided**
- Keep the current squat/eye-row look (matches the saved target vibe) over
  exact target proportions.

---

## 2026-12-11 — Engine, renderer v1, docs

**Built**
- Engine implemented (reaction table, priorities, idle→Sleepy, lock-in).
  Native Unity tests: smoke, mood, engine → 17/17 pass.
- PlatformIO native env set up (`~/.platformio-venv`, Python 3.11).
- Renderer v1: `Frame`/`Rgb`, `ledIndex`, warm palette, hash noise,
  awake/sleepy/blownout, breathing/lean; terminal ANSI preview + optional PPM
  (`render/tools/preview.sh`, `preview.cpp`).
- Docs rewritten: `docs/HANDOFF.md` (design, phases, interfaces, open items)
  and `docs/AGENTS.md` (rules, repo layout, style). `/sim/.venv` created
  (numpy/pandas/matplotlib/pillow/pytest).

**Decided**
- `target.png` is style reference only; the owner's current look is the source
  of truth.

---

## 2026-12-10 — Repo, target, engine skeleton

**Built**
- Created repo layout (`engine/`, `render/`, `docs/`, `sim/`, later `demo/`).
- Saved `docs/preview/target.png` (19:22) as the locked awake reference.
- Engine public types (`Event`, `Mood`, `Reaction`) + `reactionFor` /
  `priorityFor`; first smoke test scaffold (19:29).

---

## Design phase (before Dec 10, 2026)

**Decided**
- Concept: real-time reactive pixel-flame desk companion, one ESP32, cheap
  parts, DUM-E-style lovable helper. No multi-day personality/stat system.
- Look: chunky warm flame, golden coal bed, pale blue hollow eyes. Tapered
  (pyramid) body. Reference saved as `docs/preview/target.png`.
- Hardware: color WS2812B 16x16 matrix (TFT fallback; a monochrome OLED cannot
  show warm fire + blue eyes), MAX4466 mic on ADC1 (ADC2 unusable with WiFi),
  brightness capped ~500 mA.
- PC link: a small desktop agent pushes events over WiFi; only "Notification"
  is in scope for now.
- Reactions: GentlePuff awake → Happy 2.6s → Content; GentlePuff asleep →
  Content (stir) 2.6s → Sleepy; HardBlow asleep → Scared 2.6s → Content;
  HardBlow awake → Frustrated 2.6s → Content; BlowOut → BlownOut 4.0s →
  Content; Pet → Happy 3.0s → Content; Notification → Curious 1.3s → Content.
  Idle 15s → Sleepy. Priority: BlowOut 3 > HardBlow 2 > Pet/Notification 1 >
  GentlePuff 0; lock-in bypasses priority.
- Sleepy = dying campfire (warm coals at the bottom). BlownOut = cold dark
  coals, gray smoke, X eyes.

**Rejected (do not re-suggest)**
- Firefighter/fan, robot hand, desk arm, rolling wheels, drone flight, rubber
  duck, generic PC dashboards, Tamagotchi stat/personality drift.
- Visuals: skull, cold/blue fire, round pixels, big blank areas, flat lit
  rectangle behind the eyes, flat dim strip for BlownOut, too-small pixels.

---

## Commands

```
# Tests
cd engine && ~/.platformio-venv/bin/pio test -e native      # 43/43
cd render && ~/.platformio-venv/bin/pio test -e native      # 23/23
cd .. && sim/.venv/bin/python -m pytest sim -q              # 45/45

# Simulator (plots; default out is docs/preview)
sim/.venv/bin/python -m sim.run_all --out /tmp/flam_e_sim

# PC demo
./demo/run.sh                # interactive, 14 fps
./demo/run.sh --script       # built-in timeline
./demo/run.sh --headless     # fixed-step + timings (fast)
./demo/run.sh --plain        # plain colored cells

# Replay the real engine by hand
printf '1.0 GentlePuff 0.0\n4.0 GentlePuff 0.5 5.0\n' > /tmp/events.tsv
clang++ -std=c++17 -Iengine/include engine/src/engine.cpp \
  engine/tools/replay.cpp -o /tmp/replay
/tmp/replay /tmp/events.tsv

# Renderer preview / snapshots
./render/tools/preview.sh content 0
./render/tools/preview.sh content 0 /tmp/f.ppm
./render/tools/snapshot.sh content 0 47

# Fresh simulator venv (only if sim/.venv is missing)
python3 -m venv sim/.venv
sim/.venv/bin/pip install pandas matplotlib pytest
```

## Repo notes
- PlatformIO lives at `~/.platformio-venv` (Python 3.11); `pio` is not on PATH.
- ffmpeg is at `/opt/homebrew/bin/ffmpeg`.
- Wokwi is optional (firmware/LED/WiFi simulation); it is not the PC demo.
- The drone battery is swollen: do not charge, use, or puncture it; take it to
  e-waste. Never connect the ESP32 to mains.


## 2026-12-19: review fixes, focus sessions, Windows version

- Review fixes: the logger thread reports every failure (database, pynput) and the app shows it and restarts it; a failed pop-up or save can no longer block later pop-ups; the weekly file is marked done only after it is written (retries every 5 minutes); scrolling counts for the no-input watchdog; a failed notification cannot stop recording; SQLite uses WAL and a 30 s busy timeout, and a locked database loses one row instead of the logger; a timed-out check-in no longer drops its data; `pending_slots` only scans the last 36 hours.
- Categories: Teams is a meeting app; Discord, Slack and WhatsApp with no typing for a minute count as a call; Firefox is a browser (category from its window title).
- Focus sessions: Start/End in the menu, auto-end after 15 idle minutes, no popups on breaks. "Start a new week" in the menu.
- Privacy wording is the same everywhere now (docs/AGENTS.md, README, welcome text): the address or tab title is read for a moment, only a category word is saved.
- Mac app is now a thin screen layer over `focus/controller.py`; the Windows tray app shares it.
- Build: `build_app.sh` needs Python 3.11 to 3.13, builds a fresh venv, uses valid iconset names, bundles pynput's Mac backends and runs a `--selftest` on the built app. Neither build has been run on real hardware yet.

### 2026-12-19, second round
- Start-session offer: if you are clearly working with no session running, Flam-E asks once an hour (90 minutes after "Not now", 30 minutes after you end a session yourself).
- Open at login: Mac LaunchAgent, Windows Run key (`focus/autostart.py`), offered on first run and in the menu.
- Phone question uses the real check-in interval. Participant ids get a random 4 character tail so equal nicknames stay separate.
- Review fixes: Windows Teams (`ms-teams.exe`, `teams.exe`) and a wrong uppercase SITES key; per-week check-in counts (`labeling.status(since=...)`); a new week ends the open session; a warning is logged and the cooldown starts only after its popup is shown (retry after 60 s); SQLite errors during export are reported and retried; `.gitignore` additions.
- Mac friends guide has the macOS 15 "Open Anyway" steps.

### 2026-12-19, third round
- Cause of "Drifting all the time, no check-ins, session ended at 15 minutes": when the recorder sees no keyboard or mouse events (permission missing) idle time grows forever. Fixed by telling the person (alert + status "Can't see your keyboard or mouse") and never ending a blind session as idle. An idle end now explains itself.
- Slots count from session start; End session asks about the last part; "Answer a missed check-in" only works inside a session.
- Custom check-in interval (5 to 60 minutes) in both menus.

### 2026-12-19, fourth round
- Fixed the pyobjc lazy-import race (pre-load `AXIsProcessTrusted`, sequential listener start, retry, clear error). Probably the real cause of the earlier "Drifting / nothing recorded".
- Added: "Check that it works" self-test (also offered after setup), "Delete my last 30 minutes", a once-a-day recap after ending a session, and Ctrl+Option+1..5 (Ctrl+Alt+1..5 on Windows) to answer a check-in. Not added yet: "what were you doing" tag, diagnostics copy, exporting nudge feedback and sessions (the feedback answers are still not in the CSV).

### 2026-12-19, fifth round
- Added the optional "What were you mostly doing?" tag on the check-in (reading, writing, coding, watching, chatting, browsing, other). The last answer is pre-selected, so it usually costs no tap. Saved per window (`windows.activity`), exported as the `activity` column, and a quick keyboard answer uses the pre-selected one.
- Build instructions: `BUILD_MAC.md` and `BUILD_WINDOWS.md`.

### 2026-12-19, repo layout
- The one-week labelling app moved out of `focus/` into `tools/labeller/`, so the sensor and classifier code stay separate from the temporary collector. One set of files for both systems: `Main.py` starts the Mac or Windows screen, with `MacScreen.py`/`MacCards.py` and `WindowsScreen.py`/`WindowsCards.py` as the only per-system files.
- Names in `tools/labeller/` are PascalCase (files and classes). `focus/` keeps its old names.
- Comments and docstrings in the labeller were cut down to one short line each. Old paths in earlier log entries (`focus/app/...`, `focus/controller.py`) now live in `tools/labeller/`.
- Tests: `python -m pytest` from the repo root (config in `pytest.ini`).

### 2026-12-19, session end and autostart fixes
- Unanswered slots now survive the end of a session (stored in `meta.leftover_slots`, kept 24 h, shown by "Answer a missed check-in"). Covers manual end, idle end, an end exactly on a slot boundary, a timed-out card and a restart. Tails under 5 min are dropped.
- The end-of-session recap is tied to the final card, and cleared if that card fails to open or gets stuck.
- Blind-recorder check needs 30 recorded rows and is skipped while paused or in a meeting.
- Idle handling: after 15 min of silence Flam-E asks "Still working?" once per quiet stretch. "I'm still here" keeps the session open to 60 min of silence; "End session" ends it at the last input. Silence while paused or in a meeting is ignored. A blind recorder is never asked or ended.
- Open at login only works for an app named Flam-E.app (or any frozen .app except Python.app) and a frozen Windows exe, never python or pythonw.

### 2026-12-20, export columns
- The CSV now has `nudge_feedback` (1 = "Fair", 0 = "I was working", blank = none or unanswered; from the newest warning in the 10 minutes before the window), `session_start` and `session_end` (blank outside a session or while one is still open). Old exports with the previous columns will not merge with new ones.

### 2026-12-21, much bigger category lists
- `focus/categories.py` now knows about 900 sites (was about 40), 200 Mac apps, 170 Windows programs and 280 title words for Windows browsers. Sites are written as blocks of words per category and built into one lookup, which refuses to start if a site is in two lists.
- New category words: `music`, `learning`, `reference`, `ai`, `news`, `shopping`, `finance`, `games` (on top of work, chat, social, video, email, meeting, web, other). The CSV `app_category` and `site_category` columns can hold any of them.
- A host is looked up most specific first (`music.youtube.com` before `youtube.com`, `docs.google.com` before `google.com`). Still only the host name is read, and only the word is kept.
- Warnings are unchanged: only social and video count as distracting. Games, shopping and news are recorded but do not trigger a growl yet.
- The labeller is deliberately unchanged: its privacy screen still lists the old 7 words (work, chat, social, video, email, meeting, web), while the CSV can now hold the new ones.
- `docs/AGENTS.md` still lists the old words in its privacy rule. It needs the same list.

### 2026-12-23, final labeller changes and app export
- Labeller: new menu item "Change my last answer" (Mac and Windows). It clears the last answer and re-opens the card with the old activity pre-selected. Closing the card without answering puts the old answer back, so nothing is lost by opening it.
- Labeller: new activity choice `afk` (button text "AFK") for time away from the computer, such as paper reading or handwriting. Reading and writing were already choices. Eight buttons still fit in two rows on both cards.
- App export now has the `nudge_recent`, `nudge_feedback`, `session_start` and `session_end` columns like the labeller. It has no `activity` or `label`, because the app has no check-ins.

### 2026-12-20, desktop app (first build)
- New `app/`: `app/service/` is the Python engine (sensor + rule classifier + history + settings), `app/desktop/` is the Electron window and tray. They talk with JSON lines over the child process's stdin and stdout, no network port. The classifier is swappable, so the trained model drops in later.
- Pages: Today, Timeline, Week, Device, Settings. No check-in UI (that is only in the temporary labeller). The ESP32 is optional: the flame on screen always works, and the Device page says honestly that the link is not built yet.
- Engine commands include `delete_recent`, `delete_all`, `export` (app names blank by default) and growl counts in the week view. Tests: `python -m pytest app`.
- Browser preview without Electron: `python app/desktop/tools/make_fixture.py`, then `node app/desktop/tools/shots.mjs` for screenshots.
- Fixed after review: stats label says 10 min (matches the engine), blocks still in progress count only the time that has passed, the engine restarts (3 times a minute at most) and survives bad commands, timeline selection follows refreshed data, and app/service has its own requirements files.
- Not done yet: packaging (PyInstaller + electron-builder), ESP32 link, trained classifier, testing the tray and permissions on a real Mac and Windows machine.

### 2026-12-23, app: new-user fixes and the learned classifier
- App: `app/service/learned.py` (`LearnedClassifier`) runs a model.json made by the training harness (`train/`, added in a later commit). Rules still decide grumpy and away. If `models/model.json` exists the Electron app passes `--model` to the engine. `focus/features.py` (shared with the trainer) computes the numbers.
- App, new users: engine errors show in the window and terminal (with the fix for missing Python packages), early engine messages are no longer lost, empty pages explain themselves, a first-launch welcome card has the Mac permission steps, and Settings can show a sample day.

### 2026-12-23, training harness
- `train/`: reads labeller CSVs, builds 10-minute feature examples (`focus/features.py`, shared with the app), tests each model on people it never saw (leave-one-person-out), compares against hand rules and "always the most common answer", writes a model card (`report.md`), `results.json` and a `model.json` the app can load without scikit-learn. `python -m train.run --synthetic` checks it end to end with made-up people.

### 2026-12-24, desktop fixes before shadow dogfood and packaging
- Demo runs now use a separate `focus-demo.sqlite` (plus `-wal`/`-shm`) next to the real `focus.sqlite`, cleared before each demo start. Real history is no longer mixed with fake demo activity. `FLAME_USER_DATA` lets tests choose a temporary profile.
- Open at login is only touched in a packaged app (on macOS only when installed under `/Applications` or `~/Applications`). Development runs never call `setLoginItemSettings`; Settings shows the switch disabled with the reason, and reports approval needed, failure, or the real OS state when available.
- Engine offline/restarting state is tracked in the main process, sent to the window (`engine_status`), and shown in the tray menu/tooltip. When offline, the banner explains why, session/pause/meeting/shield actions are disabled, Settings shows an offline card instead of a blank page, and commands sent by mistake are reported instead of dropped.
- Preview keeps a cache of the last real state, day, week and settings. Exiting preview restores that cache immediately, asks the engine for fresh data, and clears sample DOM even when the engine is offline. Preview commands (including settings and delete/export) only touch sample data in the window.
- Added a read-only shadow rescue review script: `python -m app.service.shadow_review --days 3`. It reviews `rescue_events` per session, offer times/gaps, the two-offer cap, nearby five-minute safe context, totals per focused hour, daily breakdown, and warns if shadow mode is currently off.
- Added short Electron smoke checks (`npm run smoke` in `app/desktop`): startup/online Today, sidebar navigation, preview in/out, settings render/toggle plus disabled login item in dev, and broken `FLAME_PYTHON` offline state with clean preview exit.
- Verification: full Python suite 168 passed, 1 skipped; Electron smoke checks all 5 passed; shadow review ran read-only against the local app database.
