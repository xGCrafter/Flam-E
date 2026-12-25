const { app, BrowserWindow, Tray, Menu, Notification, dialog, ipcMain, nativeImage, shell } = require("electron");
const { spawn } = require("child_process");
const path = require("path");
const readline = require("readline");
const fs = require("fs");
const os = require("os");

if (process.env.FLAME_USER_DATA) {
  fs.mkdirSync(process.env.FLAME_USER_DATA, { recursive: true });
  app.setPath("userData", process.env.FLAME_USER_DATA);
}

const demo = process.argv.includes("--demo");
const repoRoot = path.join(__dirname, "..", "..");
const pythonName = process.platform === "win32" ? "python" : "python3";

let win = null;
let tray = null;
let engine = null;
let quitting = false;
let lastState = null;
let settings = {};
let restarts = [];
let windowReady = false;
let waiting = []; // events that came before the window finished loading
let lastError = null;
let engineStatus = { status: "starting", message: null };
let loginItem = null;
let loginWanted = null;

function databasePath(userData, isDemo) {
  return path.join(userData, isDemo ? "focus-demo.sqlite" : "focus.sqlite");
}

function clearDemoDatabase() {
  const dbPath = databasePath(app.getPath("userData"), true);
  for (const suffix of ["", "-wal", "-shm"]) {
    try {
      fs.rmSync(dbPath + suffix, { force: true });
    } catch (error) {
      console.error("[flam-e] Could not clear the demo database:", error.message);
    }
  }
}

function trayImage(sprite) {
  const file = path.join(__dirname, "renderer", "assets", "tray-" + (sprite || "content") + ".png");
  const image = nativeImage.createFromPath(file);
  return image.resize({ width: 18, height: 18 });
}

function setEngineStatus(status, message = null) {
  const next = { status, message: message || null };
  const changed = engineStatus.status !== next.status || (engineStatus.message || null) !== next.message;
  engineStatus = next;
  if (!changed) return;
  updateTray();
  sendToWindow({ type: "engine_status", ...next });
}

function startEngine() {
  if (!fs.existsSync(path.join(repoRoot, "focus"))) {
    setEngineStatus("offline", "The focus/ folder is missing. Start Flam-E from the repo folder that contains both app/ and focus/.");
    return;
  }
  const dbPath = databasePath(app.getPath("userData"), demo);
  const args = ["-m", "app.service.main", "--db", dbPath];
  if (demo) args.push("--demo");
  const model = path.join(repoRoot, "models", "model.json");
  if (fs.existsSync(model)) args.push("--model", model);
  const child = spawn(process.env.FLAME_PYTHON || pythonName, args, { cwd: repoRoot });
  engine = child;
  let spawnFailed = false;
  readline.createInterface({ input: child.stdout }).on("line", handleLine);
  let stderrText = "";
  child.stderr.on("data", (chunk) => {
    stderrText = (stderrText + chunk.toString()).slice(-4000);
    console.error("[engine]", chunk.toString().trim());
  });
  child.on("exit", (code) => {
    if (engine === child) engine = null;
    if (spawnFailed || quitting) return;
    const now = Date.now();
    restarts = restarts.filter((t) => now - t < 60000);
    const hint = explain(stderrText);
    if (hint || restarts.length >= 3) {
      setEngineStatus("offline", hint || "The engine keeps stopping (code " + code + "). Quit and start Flam-E again.");
      return;
    }
    restarts.push(now);
    setEngineStatus("restarting", "The engine stopped (code " + code + "). Restarting.");
    setTimeout(() => {
      if (!quitting) startEngine();
    }, 1000);
  });
  child.on("error", (error) => {
    spawnFailed = true;
    if (engine === child) engine = null;
    setEngineStatus("offline", "Could not start Python (" + error.message + "). Install Python 3 from python.org, or set FLAME_PYTHON to its path.");
  });
}

const REFRESH_COMMANDS = new Set(["get_state", "get_day", "get_week", "get_settings"]);

function sendCommand(command) {
  if (engine && engine.stdin.writable) {
    engine.stdin.write(JSON.stringify(command) + "\n");
    return true;
  }
  console.error("[flam-e] engine is offline; command not sent:", command && command.cmd);
  return false;
}

function sendToWindow(message) {
  if (message.type === "error") {
    lastError = message;
    console.error("[flam-e]", message.message);
  }
  const queued = ["error", "state", "engine_status", "login_item", "preview"];
  if (win && !win.isDestroyed() && windowReady) win.webContents.send("engine-event", message);
  else if (queued.includes(message.type)) waiting.push(message);
}

// Turns a Python crash into a sentence a person can act on.
function explain(stderr) {
  if (/No module named '?(pynput|Quartz|AppKit|objc)/.test(stderr)) {
    return "Flam-E needs a few Python packages to read your keyboard and mouse. In Terminal, run: pip3 install -r app/service/requirements-mac.txt (on Windows: requirements-windows.txt), then start Flam-E again.";
  }
  if (/No module named '?(focus|app)/.test(stderr)) {
    return "Flam-E cannot find its sensor code. Start it from the repo folder that contains both app/ and focus/.";
  }
  return null;
}

// ---- open at login ---------------------------------------------------------

function loginItemAvailability() {
  if (!app.isPackaged) return { available: false, reason: "development" };
  if (process.platform === "darwin") {
    const exe = app.getPath("exe");
    const home = os.homedir();
    const installed = exe.startsWith("/Applications/") || exe.startsWith(path.join(home, "Applications") + path.sep);
    if (!installed) return { available: false, reason: "move-to-applications" };
    return { available: true, reason: null };
  }
  if (process.platform === "win32") return { available: true, reason: null };
  return { available: false, reason: "unsupported" };
}

function readLoginItem(wanted) {
  const base = loginItemAvailability();
  if (!base.available) {
    return { ...base, enabled: false, requiresApproval: false, failed: false, status: null };
  }
  try {
    const state = app.getLoginItemSettings();
    const status = state.status || null;
    const requiresApproval = status === "requires-approval";
    const enabled = !requiresApproval && (status === "enabled" || Boolean(state.openAtLogin));
    const failed = Boolean(wanted) && !enabled && !requiresApproval;
    return { ...base, enabled, requiresApproval, failed, status };
  } catch (error) {
    return { ...base, enabled: false, requiresApproval: false, failed: true, status: null };
  }
}

function refreshLoginItem(wanted) {
  const base = loginItemAvailability();
  if (!base.available) {
    loginItem = { ...base, enabled: false, requiresApproval: false, failed: false, status: null };
    sendToWindow({ type: "login_item", ...loginItem });
    return;
  }
  if (wanted !== loginWanted || (loginItem && loginItem.failed)) {
    try {
      app.setLoginItemSettings({ openAtLogin: Boolean(wanted) });
      loginWanted = wanted;
    } catch (error) {
      loginItem = { ...base, enabled: false, requiresApproval: false, failed: true, status: null };
      sendToWindow({ type: "login_item", ...loginItem });
      return;
    }
  }
  loginItem = readLoginItem(wanted);
  sendToWindow({ type: "login_item", ...loginItem });
}

function handleLine(line) {
  let message;
  try {
    message = JSON.parse(line);
  } catch (error) {
    return;
  }
  if (engineStatus.status !== "online") {
    setEngineStatus("online", null);
    sendCommand({ cmd: "get_settings" });
  }
  if (message.type === "state") {
    lastState = message;
    updateTray();
  }
  if (message.type === "settings") {
    settings = message.values;
    refreshLoginItem(Boolean(settings.open_at_login));
  }
  if (message.type === "nudge" && Notification.isSupported()) {
    const note = new Notification({ title: "Flam-E", body: message.message, silent: false });
    note.on("click", showWindow);
    note.show();
  }
  sendToWindow(message);
}

function trayStatusWord() {
  if (engineStatus.status === "offline") return "Engine offline";
  if (engineStatus.status === "restarting") return "Engine restarting";
  if (lastState) return lastState.word;
  return "Starting";
}

function updateTray() {
  if (!tray) return;
  const online = engineStatus.status === "online";
  const sprite = engineStatus.status === "offline" ? "sleepy" : (lastState ? lastState.sprite : "content");
  tray.setImage(trayImage(sprite));
  const parts = ["Flam-E: " + trayStatusWord()];
  if (online && lastState) {
    if (lastState.shield) parts.push("Flow shield on");
    if (lastState.quiet) parts.push("Quiet");
    else if (lastState.rescue === "dismissed") parts.push("Rescue quiet");
  }
  tray.setToolTip(parts.join(" · "));
  tray.setContextMenu(buildMenu());
}

function buildMenu() {
  const state = lastState;
  const online = engineStatus.status === "online";
  const inSession = Boolean(state && state.session_start);
  const paused = Boolean(state && state.paused_until);
  return Menu.buildFromTemplate([
    { label: trayStatusWord(), enabled: false },
    { type: "separator" },
    inSession
      ? { label: "End session", enabled: online, click: () => sendCommand({ cmd: "end_session" }) }
      : { label: "Start session", enabled: online, click: () => sendCommand({ cmd: "start_session" }) },
    paused
      ? { label: "Resume", enabled: online, click: () => sendCommand({ cmd: "resume" }) }
      : { label: "Pause for 1 hour", enabled: online, click: () => sendCommand({ cmd: "pause", minutes: 60 }) },
    {
      label: "I'm in a meeting",
      type: "checkbox",
      enabled: online,
      checked: Boolean(state && state.meeting),
      click: (item) => sendCommand({ cmd: "meeting", on: item.checked }),
    },
    {
      label: "Turn flow shield off",
      enabled: online && Boolean(state && state.shield),
      click: () => sendCommand({ cmd: "shield_off" }),
    },
    { type: "separator" },
    { label: "Open Flam-E", click: showWindow },
    { label: "Quit", click: () => app.quit() },
  ]);
}

function showWindow() {
  if (!win) return;
  win.show();
  win.focus();
}

function makeWindow() {
  win = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 1000,
    minHeight: 640,
    backgroundColor: "#161618",
    title: "Flam-E",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      additionalArguments: demo ? ["--demo"] : [],
    },
  });
  win.loadFile(path.join(__dirname, "renderer", "index.html"));
  win.on("close", (event) => {
    if (quitting) return;
    event.preventDefault();
    win.hide();
  });
  win.webContents.on("did-finish-load", () => {
    windowReady = true;
    for (const message of waiting) win.webContents.send("engine-event", message);
    waiting = [];
    win.webContents.send("engine-event", { type: "engine_status", ...engineStatus });
    if (loginItem) win.webContents.send("engine-event", { type: "login_item", ...loginItem });
    sendCommand({ cmd: "get_state" });
    sendCommand({ cmd: "get_settings" });
  });
}

ipcMain.on("open-privacy-settings", (_event, which) => {
  const pane = which === "input" ? "Privacy_ListenEvent" : "Privacy_Accessibility";
  if (process.platform === "darwin") shell.openExternal("x-apple.systempreferences:com.apple.preference.security?" + pane);
});

ipcMain.on("engine-command", (_event, command) => {
  if (sendCommand(command)) return;
  if (command && !REFRESH_COMMANDS.has(command.cmd)) {
    sendToWindow({ type: "error", message: "Flam-E's engine is not running, so that did not happen." });
  }
});

ipcMain.handle("pick-export-path", async () => {
  const stamp = new Date().toISOString().slice(0, 10);
  const result = await dialog.showSaveDialog(win, {
    title: "Export my data",
    defaultPath: "FlamE-" + stamp + ".csv",
    filters: [{ name: "CSV", extensions: ["csv"] }],
  });
  return result.canceled ? null : result.filePath;
});

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on("second-instance", showWindow);
  app.whenReady().then(() => {
    if (demo) clearDemoDatabase();
    makeWindow();
    startEngine();
    tray = new Tray(trayImage("content"));
    tray.on("click", showWindow);
    updateTray();
  });
  app.on("activate", showWindow);
  app.on("before-quit", () => {
    quitting = true;
    if (engine) {
      try {
        engine.stdin.write(JSON.stringify({ cmd: "shutdown" }) + "\n");
      } catch (error) {
        // engine is already gone; the next launch restores any OS quiet state
      }
      engine.stdin.end();
    }
  });
  app.on("window-all-closed", () => {});
}
