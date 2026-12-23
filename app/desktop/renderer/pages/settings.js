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

  const set = (values) => send({ cmd: "set_settings", values });
  const toggle = (key, label, hint) => {
    const s = state.settings;
    return el("div", { class: "card" }, el("div", { class: "setting" }, el("div", {},
      el("div", { class: "setting-name", text: label }), el("p", { class: "small", text: hint })),
      el("button", { class: "switch", role: "switch", "aria-label": label, "aria-checked": String(Boolean(s[key])),
        onclick: () => set({ [key]: !s[key] }) })));
  };
  const seg = (key, options, format) => el("div", { class: "seg" }, options.map((o) =>
    el("button", { class: state.settings[key] === o ? "on" : "", text: format ? format(o) : o,
      onclick: () => set({ [key]: o }) })));

  function draw() {
    const s = state.settings;
    if (!s) return;
    body.replaceChildren(
      col(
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
        toggle("open_at_login", "Open at login", "Starts in the tray when you sign in"),
        toggle("mirror_to_device", "Mirror to the ESP32", "Only matters if you connect the device"),
        toggle("os_shield", "OS Do Not Disturb / Focus Assist", "Opt-in. During a shield Flam-E can only silence its own cards and growls. Other apps' notifications stay on unless the system allows Do Not Disturb / Focus Assist. Failures are reported and fall back to in-app quiet."),
        el("div", { class: "card" }, el("div", { class: "card-title", text: "What gets recorded" }),
          el("div", { class: "recorded" },
            el("div", { class: "col" }, el("h3", { class: "saved", text: "Saved" }),
              ...["Timing of typing and mouse use", "Which app is in front", "One word per browser tab, like work or video"].map((t) => el("div", { text: t }))),
            el("div", { class: "col" }, el("h3", { text: "Never saved" }),
              ...["Which keys you press", "Anything you type", "Mouse positions", "Window titles and addresses (read in memory only, never saved)", "Screenshots"].map((t) => el("div", { text: t }))))),
        el("div", { class: "card" }, el("div", { class: "card-title", text: "Look around" }),
          el("p", { class: "small", text: "Fill every page with a sample day to see how Flam-E looks once it has data. Your own data is not touched." }),
          el("div", { class: "btn-row" },
            el("button", { class: "btn", text: state.preview ? "Exit sample day" : "Show a sample day",
              onclick: () => setPreview(!state.preview) }),
            el("button", { class: "btn", text: "Show the welcome card",
              onclick: () => showWelcome(document.getElementById("welcome")) }))),
        el("div", { class: "card" }, el("div", { class: "card-title", text: "Your data" }),
          el("div", { class: "btn-row" },
            el("button", { class: "btn", text: "Export CSV", onclick: exportCsv }),
            el("button", { class: "btn danger", text: "Delete last 30 minutes", onclick: () => confirmThen("Delete the last 30 minutes?", { cmd: "delete_recent", minutes: 30 }) }),
            el("button", { class: "btn danger", text: "Delete everything", onclick: () => confirmThen("Delete all recorded data? This cannot be undone.", { cmd: "delete_all" }) })))));
  }

  async function exportCsv() {
    const path = await pickExportPath();
    if (path) send({ cmd: "export", path, include_apps: false });
  }
  function confirmThen(question, command) {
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
