import { state, subscribe, el } from "../store.js";
import { send, pickExportPath, on, setPreview } from "../bridge.js";
import { showWelcome } from "../welcome.js";

export function mount(root) {
  const status = el("p", { class: "small", role: "status" });
  const col = (...kids) => el("div", { class: "col" }, kids);
  const body = el("div", { class: "grid-2" });
  root.append(el("div", { class: "page-head" }, el("div", {},
    el("h1", { class: "page-title", text: "Settings" }),
    el("p", { class: "page-sub", text: "Everything stays on this computer" }))), body, status);

  const online = () => state.engineStatus === "online" || state.preview;
  const set = (values) => {
    if (!online()) return;
    send({ cmd: "set_settings", values });
  };
  const toggle = (key, label, hint) => {
    const s = state.settings || {};
    const disabled = !online();
    return el("div", { class: "card" }, el("div", { class: "setting" }, el("div", {},
      el("div", { class: "setting-name", text: label }), el("p", { class: "small", text: hint })),
      el("button", { class: "switch", role: "switch", "aria-label": label, "aria-checked": String(Boolean(s[key])),
        disabled, onclick: () => { if (!disabled) set({ [key]: !s[key] }); } })));
  };
  const seg = (key, options, format) => el("div", { class: "seg" }, options.map((o) =>
    el("button", { class: state.settings[key] === o ? "on" : "", disabled: !online(),
      text: format ? format(o) : o, onclick: () => { if (online()) set({ [key]: o }); } })));

  function loginToggle() {
    const info = state.loginItem || { available: false, reason: "development", enabled: false, requiresApproval: false, failed: false };
    let hint = "Starts in the tray when you sign in";
    if (!online()) {
      hint = "Unavailable while the engine is offline.";
    } else if (info.failed) {
      hint = "Couldn't change this. The system did not allow it.";
    } else if (!info.available) {
      if (info.reason === "move-to-applications") hint = "Move Flam-E to Applications and open it from there to change this.";
      else if (info.reason === "unsupported") hint = "Not available on this system.";
      else hint = "Only available in the installed app. Development runs cannot change this.";
    } else if (info.requiresApproval) {
      hint = "Approve Flam-E in System Settings → General → Login Items.";
    }
    const checked = info.available ? (Boolean(info.enabled) || Boolean(info.requiresApproval)) : false;
    const disabled = !online() || !info.available;
    return el("div", { class: "card" }, el("div", { class: "setting" }, el("div", {},
      el("div", { class: "setting-name", text: "Open at login" }), el("p", { class: "small", text: hint })),
      el("button", { class: "switch", role: "switch", "aria-label": "Open at login",
        "aria-checked": String(checked), disabled,
        onclick: () => { if (!disabled) set({ open_at_login: !checked }); } })));
  }

  function lookAroundCard() {
    return el("div", { class: "card" }, el("div", { class: "card-title", text: "Look around" }),
      el("p", { class: "small", text: "Fill every page with a sample day to see how Flam-E looks once it has data. Your own data is not touched." }),
      el("div", { class: "btn-row" },
        el("button", { class: "btn", text: state.preview ? "Exit sample day" : "Show a sample day",
          onclick: () => setPreview(!state.preview) }),
        el("button", { class: "btn", text: "Show the welcome card",
          onclick: () => showWelcome(document.getElementById("welcome")) })));
  }

  function offlineCard() {
    if (state.engineStatus === "offline") {
      return el("div", { class: "card" }, el("div", { class: "card-title", text: "Engine offline" }),
        el("p", { class: "small", text: state.engineMessage || "Flam-E's engine is not running. The message at the top says what to do." }));
    }
    if (state.engineStatus === "restarting") {
      return el("div", { class: "card" }, el("div", { class: "card-title", text: "Engine restarting" }),
        el("p", { class: "small", text: "Flam-E is starting its engine again. Settings will come back in a moment." }));
    }
    return null;
  }

  function draw() {
    const s = state.settings;
    const notice = offlineCard();
    if (!s) {
      body.replaceChildren(
        col(notice || el("div", { class: "card" }, el("div", { class: "card-title", text: "Loading settings" }),
          el("p", { class: "small", text: "Waiting for Flam-E's engine to answer." }))),
        col(lookAroundCard()));
      return;
    }
    const dataDisabled = !online();
    body.replaceChildren(
      col(
        notice,
        toggle("warnings", "Growls", "Flam-E growls when you drift for a while during a session"),
        el("div", { class: "card" }, el("div", { class: "setting" }, el("div", { class: "setting-name", text: "How soon" }),
          seg("sensitivity", ["gentle", "normal", "strict"])),
          el("p", { class: "small", text: "Gentle waits 20 minutes between growls, normal 10, strict 5" })),
        toggle("pause_in_meetings", "Pause in meetings", "No growls while you mark a meeting"),
        toggle("task_lock", "Task lock", "Master switch for task matching, off-task flags, rescue cards and the flow shield"),
        toggle("shadow_mode", "Shadow mode", "Log what rescue would do without showing a card"),
        el("div", { class: "card" }, el("div", { class: "setting" }, el("div", { class: "setting-name plain", text: "Count me as away after" }),
          seg("away_after_minutes", [2, 5, 10, 15], (m) => m + " min")))),
      col(
        loginToggle(),
        toggle("mirror_to_device", "Mirror to the ESP32", "Only matters if you connect the device"),
        toggle("os_shield", "OS Do Not Disturb / Focus Assist", "Opt-in. During a shield Flam-E can only silence its own cards and growls. Other apps' notifications stay on unless the system allows Do Not Disturb / Focus Assist. Failures are reported and fall back to in-app quiet."),
        el("div", { class: "card" }, el("div", { class: "card-title", text: "What gets recorded" }),
          el("div", { class: "recorded" },
            el("div", { class: "col" }, el("h3", { class: "saved", text: "Saved" }),
              ...["Timing of typing and mouse use", "Which app is in front", "One word per browser tab, like work or video"].map((t) => el("div", { text: t }))),
            el("div", { class: "col" }, el("h3", { text: "Never saved" }),
              ...["Which keys you press", "Anything you type", "Mouse positions", "Window titles and addresses (read in memory only, never saved)", "Screenshots"].map((t) => el("div", { text: t }))))),
        lookAroundCard(),
        el("div", { class: "card" }, el("div", { class: "card-title", text: "Your data" }),
          el("div", { class: "btn-row" },
            el("button", { class: "btn", text: "Export CSV", disabled: dataDisabled, onclick: exportCsv }),
            el("button", { class: "btn danger", text: "Delete last 30 minutes", disabled: dataDisabled, onclick: () => confirmThen("Delete the last 30 minutes?", { cmd: "delete_recent", minutes: 30 }) }),
            el("button", { class: "btn danger", text: "Delete everything", disabled: dataDisabled, onclick: () => confirmThen("Delete all recorded data? This cannot be undone.", { cmd: "delete_all" }) })))));
  }

  async function exportCsv() {
    if (!online()) return;
    const path = await pickExportPath();
    if (path) send({ cmd: "export", path, include_apps: false });
  }
  function confirmThen(question, command) {
    if (!online()) return;
    if (confirm(question)) send(command);
  }
  const stopEvents = on((m) => {
    if (m.type === "exported") status.textContent = "Saved " + m.rows + " rows to " + m.path + ". App names are left blank";
    if (m.type === "deleted") {
      status.textContent = "Deleted " + m.rows + " rows";
      send({ cmd: "get_day" });
      send({ cmd: "get_week" });
    }
  });
  const stop = subscribe(draw);
  draw();
  return { destroy() { stop(); stopEvents(); } };
}
