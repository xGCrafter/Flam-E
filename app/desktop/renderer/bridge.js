// Talks to the engine. In Electron that goes through preload.js. In a plain browser
// (for screenshots) a small pretend engine answers from mock-data.json.
// Preview mode shows the sample day on every page and ignores the real engine's
// view and settings events until it is switched off. The engine keeps recording as
// usual, and preview commands only ever change the sample data in this window.
import { change, state } from "./store.js";

const listeners = [];
let mock = null;
let preview = false;
let tickTimer = null;
const params = new URLSearchParams(location.search);
const VIEW_EVENTS = ["state", "day", "week", "settings"];
const cache = { state: null, day: null, week: null, settings: null };

export function on(fn) {
  listeners.push(fn);
  return () => {
    const i = listeners.indexOf(fn);
    if (i >= 0) listeners.splice(i, 1);
  };
}

function emit(message) {
  for (const fn of listeners) fn(message);
}

function fromEngine(message) {
  if (VIEW_EVENTS.includes(message.type)) cache[message.type] = message;
  if (preview && VIEW_EVENTS.includes(message.type)) return;
  emit(message);
}

export const isMock = !window.flame;
export function inPreview() {
  return preview;
}

// Commands that only change what the window shows. In preview the sample day answers them.
const VIEW_COMMANDS = new Set(["get_state", "get_day", "get_week", "start_session", "end_session",
  "pause", "resume", "meeting", "rescue_response", "shield_off", "set_settings", "delete_recent",
  "delete_all", "export"]);

export function send(command) {
  if (!window.flame || (preview && VIEW_COMMANDS.has(command.cmd))) answerMock(command);
  else window.flame.send(command);
}

export async function pickExportPath() {
  if (window.flame) return window.flame.pickExportPath();
  return "/mock/FlamE.csv";
}

async function loadMock() {
  if (mock) return;
  mock = await fetch("mock-data.json").then((r) => r.json());
  mock.live = { ...mock.live };
  if (params.get("scenario") === "empty") {
    mock.day.cells = mock.day.cells.map((c) => ({ ...c, state: null, minutes: 0 }));
    mock.week.days = mock.week.days.map((d) => ({ ...d, focus_minutes: 0,
      cells: d.cells.map((c) => ({ ...c, state: null, minutes: 0 })) }));
    mock.week.growls = 0;
    mock.week.fair = 0;
    mock.live = { ...mock.live, state: "away", word: "Away", sprite: "sleepy", session_start: null,
      detail: "Waiting for the first minute of data.", stats: { keys_per_min: 0, switches: 0, idle_percent: 0 } };
  }
}

function startMockClock() {
  if (tickTimer || params.get("tick") === "off") return;
  tickTimer = setInterval(() => {
    if (!mock) return;
    mock.live.now += 1;
    if (!window.flame || preview) emit({ ...mock.live });
  }, 1000);
}

export async function start() {
  if (window.flame) {
    window.flame.on(fromEngine);
    return;
  }
  await loadMock();
  setTimeout(() => {
    emit({ type: "ready" });
    emit({ type: "engine_status", status: "online", message: null });
    emit(mock.live);
    emit({ type: "settings", values: mock.settings });
    emit({ type: "login_item", available: false, reason: "development", enabled: false, requiresApproval: false, failed: false });
    if (params.get("scenario") === "error") {
      emit({ type: "error", fatal: true, message: "Flam-E needs a few Python packages to read your keyboard and mouse. In Terminal, run: pip3 install -r app/service/requirements-mac.txt, then start Flam-E again." });
    }
  }, 50);
  startMockClock();
}

export async function setPreview(on) {
  if (on === preview) return;
  if (on) {
    await loadMock();
    preview = true;
    startMockClock();
    emit({ ...mock.live });
    emit({ type: "day", day: mock.day.day, cells: mock.day.cells });
    emit(mock.week);
    emit({ type: "preview", on: true });
  } else {
    preview = false;
    emit(cache.state || { type: "state", reset: true });
    emit(cache.day || { type: "day", reset: true });
    emit(cache.week || { type: "week", reset: true });
    emit(cache.settings || { type: "settings", reset: true });
    send({ cmd: "get_state" });
    send({ cmd: "get_day" });
    send({ cmd: "get_week" });
    send({ cmd: "get_settings" });
    emit({ type: "preview", on: false });
  }
}

function answerMock(command) {
  if (!mock) return;
  const live = mock.live;
  const name = command.cmd;
  if (name === "start_session") live.session_start = live.now;
  if (name === "end_session") live.session_start = null;
  if (name === "pause") live.paused_until = live.now + command.minutes * 60;
  if (name === "resume") live.paused_until = null;
  if (name === "meeting") live.meeting = command.on;
  if (name === "rescue_response") {
    const answers = {
      "Take me back": "accepted", take_back: "accepted",
      "I'm fine": "dismissed", im_fine: "dismissed",
      "Allow this": "false_positive", allow_this: "false_positive",
    };
    if (answers[command.response]) live.rescue = answers[command.response];
  }
  if (name === "shield_off") {
    live.shield = false;
    live.quiet = false;
  }
  if (["start_session", "end_session", "pause", "resume", "meeting", "rescue_response", "shield_off", "get_state"].includes(name)) emit({ ...live });
  if (name === "get_day") emit({ type: "day", day: mock.day.day, cells: mock.day.cells });
  if (name === "get_week") emit(mock.week);
  if (name === "get_settings") emit({ type: "settings", values: mock.settings });
  if (name === "set_settings") {
    Object.assign(mock.settings, command.values);
    emit({ type: "settings", values: mock.settings });
  }
  if (name === "export") emit({ type: "exported", path: command.path, rows: 5040 });
  if (name === "delete_recent") emit({ type: "deleted", rows: 360 });
  if (name === "delete_all") emit({ type: "deleted", rows: 5040, all: true });
}

on((message) => {
  if (message.type === "state") change({ live: message.reset ? null : message, ready: !message.reset });
  if (message.type === "settings") change({ settings: message.reset ? null : message.values });
  if (message.type === "day") change({ day: message.reset ? null : message });
  if (message.type === "week") change({ week: message.reset ? null : message });
  if (message.type === "engine_status") change({ engineStatus: message.status, engineMessage: message.message || null });
  if (message.type === "login_item") change({ loginItem: message });
  if (message.type === "preview") change({ preview: message.on });
});
