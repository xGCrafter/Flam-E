const { app, BrowserWindow, Tray, Menu, Notification, dialog, ipcMain, nativeImage, shell } = require("electron");
const { spawn } = require("child_process");
const path = require("path");
const readline = require("readline");
const fs = require("fs");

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

function trayImage(sprite) {
  const file = path.join(__dirname, "renderer", "assets", "tray-" + (sprite || "content") + ".png");
  const image = nativeImage.createFromPath(file);
  return image.resize({ width: 18, height: 18 });
}

function startEngine() {
  if (!fs.existsSync(path.join(repoRoot, "focus"))) {
    sendToWindow({ type: "error", fatal: true, message: "The focus/ folder is missing. Start Flam-E from the repo folder that contains both app/ and focus/." });
    return;
  }
  const dbPath = path.join(app.getPath("userData"), "focus.sqlite");
  const args = ["-m", "app.service.main", "--db", dbPath];
  if (demo) args.push("--demo");
  const model = path.join(repoRoot, "models", "model.json");
  if (fs.existsSync(model)) args.push("--model", model);
  engine = spawn(process.env.FLAME_PYTHON || pythonName, args, { cwd: repoRoot });
  readline.createInterface({ input: engine.stdout }).on("line", handleLine);
  let stderrText = "";
  engine.stderr.on("data", (chunk) => {
    stderrText = (stderrText + chunk.toString()).slice(-4000);
    console.error("[engine]", chunk.toString().trim());
  });
  engine.on("exit", (code) => {
    engine = null;
    if (quitting) return;
    const now = Date.now();
    restarts = restarts.filter((t) => now - t < 60000);
    const hint = explain(stderrText);
    if (hint || restarts.length >= 3) {
      sendToWindow({ type: "error", fatal: true, message: hint || "The engine keeps stopping (code " + code + "). Quit and start Flam-E again." });
      return;
    }
    restarts.push(now);
    sendToWindow({ type: "error", message: "The engine stopped (code " + code + "). Restarting." });
    setTimeout(() => {
      startEngine();
      sendCommand({ cmd: "get_settings" });
    }, 1000);
  });
  engine.on("error", (error) => {
    sendToWindow({ type: "error", fatal: true, message: "Could not start Python (" + error.message + "). Install Python 3 from python.org, or set FLAME_PYTHON to its path." });
  });
}

function sendCommand(command) {
  if (engine && engine.stdin.writable) engine.stdin.write(JSON.stringify(command) + "\n");
}

function sendToWindow(message) {
  if (message.type === "error") {
    lastError = message;
    console.error("[flam-e]", message.message);
  }
  if (win && !win.isDestroyed() && windowReady) win.webContents.send("engine-event", message);
  else if (message.type === "error" || message.type === "state") waiting.push(message);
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

function handleLine(line) {
  let message;
  try {
    message = JSON.parse(line);
  } catch (error) {
    return;
  }
  if (message.type === "state") {
    lastState = message;
    updateTray();
  }
  if (message.type === "settings") {
    settings = message.values;
    app.setLoginItemSettings({ openAtLogin: Boolean(settings.open_at_login) });
  }
  if (message.type === "nudge" && Notification.isSupported()) {
    const note = new Notification({ title: "Flam-E", body: message.message, silent: false });
    note.on("click", showWindow);
    note.show();
  }
  sendToWindow(message);
}

function updateTray() {
  if (!tray || !lastState) return;
  tray.setImage(trayImage(lastState.sprite));
  const parts = ["Flam-E: " + lastState.word];
  if (lastState.shield) parts.push("Flow shield on");
  if (lastState.quiet) parts.push("Quiet");
  else if (lastState.rescue === "dismissed") parts.push("Rescue quiet");
  tray.setToolTip(parts.join(" · "));
  tray.setContextMenu(buildMenu());
}

function buildMenu() {
  const state = lastState;
  const inSession = Boolean(state && state.session_start);
  const paused = Boolean(state && state.paused_until);
  return Menu.buildFromTemplate([
    { label: state ? state.word : "Starting", enabled: false },
    { type: "separator" },
    inSession
      ? { label: "End session", click: () => sendCommand({ cmd: "end_session" }) }
      : { label: "Start session", click: () => sendCommand({ cmd: "start_session" }) },
    paused
      ? { label: "Resume", click: () => sendCommand({ cmd: "resume" }) }
      : { label: "Pause for 1 hour", click: () => sendCommand({ cmd: "pause", minutes: 60 }) },
    {
      label: "I'm in a meeting",
      type: "checkbox",
      checked: Boolean(state && state.meeting),
      click: (item) => sendCommand({ cmd: "meeting", on: item.checked }),
    },
    {
      label: "Turn flow shield off",
      enabled: Boolean(state && state.shield),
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
    sendCommand({ cmd: "get_state" });
    sendCommand({ cmd: "get_settings" });
  });
}

ipcMain.on("open-privacy-settings", (_event, which) => {
  const pane = which === "input" ? "Privacy_ListenEvent" : "Privacy_Accessibility";
  if (process.platform === "darwin") shell.openExternal("x-apple.systempreferences:com.apple.preference.security?" + pane);
});

ipcMain.on("engine-command", (_event, command) => sendCommand(command));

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
