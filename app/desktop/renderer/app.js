import { state, subscribe, change, el, duration, NAMES } from "./store.js";
import { send, on, start, isMock, setPreview } from "./bridge.js";
import { makeFlame } from "./flame.js";
import * as today from "./pages/today.js";
import * as timeline from "./pages/timeline.js";
import * as week from "./pages/week.js";
import * as device from "./pages/device.js";
import * as settings from "./pages/settings.js";
import { maybeShowWelcome } from "./welcome.js";

const PAGES = [
  { id: "today", label: "Today", module: today, icon: "M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-5 1-9z" },
  { id: "timeline", label: "Timeline", module: timeline, icon: "M4 6h16M4 12h10M4 18h13" },
  { id: "week", label: "Week", module: week, icon: "M4 5h16v14H4zM4 10h16M9 5v14M15 5v14" },
  { id: "device", label: "Device", module: device, icon: "M7 4h10v16H7zM10 8h4M10 12h4" },
  { id: "settings", label: "Settings", module: settings, icon: "M4 7h10M18 7h2M4 17h2M10 17h10M14 5v4M6 15v4" },
];

const sidebar = document.getElementById("sidebar");
const pageRoot = document.getElementById("page");
const banner = document.getElementById("banner");
const toast = document.getElementById("toast");
const rescueRoot = document.getElementById("rescue");
const ribbon = document.getElementById("ribbon");
const welcomeRoot = document.getElementById("welcome");
let bannerTimer = null;

let current = null;
let currentId = null;
let sideFlame = null;
let sideRefs = {};

function icon(path) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  p.setAttribute("d", path);
  svg.append(p);
  return svg;
}

function buildSidebar() {
  sideFlame = makeFlame(32, "content");
  const brand = el("div", { class: "brand" },
    el("div", { class: "matrix mini" }, sideFlame.canvas),
    el("div", {},
      el("div", { class: "brand-name", text: "Flam-E" }),
      (sideRefs.status = el("div", { class: "brand-status", text: "Starting" }))));
  const nav = el("nav", { class: "nav" }, PAGES.map((p) =>
    el("a", { href: "#" + p.id, "data-page": p.id }, icon(p.icon), p.label)));
  sideRefs.dot = el("span", { class: "dot" });
  sideRefs.chipSub = el("div", { class: "chip-sub", text: "Not connected" });
  const chip = el("div", { class: "chip" }, sideRefs.dot,
    el("div", {}, el("div", { class: "chip-title", text: "Flame on screen" }), sideRefs.chipSub));
  sideRefs.clock = el("div", { class: "session-clock", text: "00:00" });
  sideRefs.sessionLabel = el("div", { class: "label", text: "No session" });
  sideRefs.sessionButton = el("button", { class: "btn primary", text: "Start session", onclick: toggleSession });
  const session = el("div", { class: "session-box" }, sideRefs.sessionLabel, sideRefs.clock, sideRefs.sessionButton);
  sidebar.replaceChildren(brand, nav, el("div", { class: "side-bottom" }, chip, session));
}

function toggleSession() {
  send({ cmd: state.live && state.live.session_start ? "end_session" : "start_session" });
}

function updateSidebar() {
  const live = state.live;
  const online = state.engineStatus === "online" || state.preview;
  const statusWord = state.engineStatus === "offline"
    ? "Offline"
    : state.engineStatus === "restarting" ? "Restarting" : "Starting";
  sideRefs.sessionButton.disabled = !online;
  if (!live) {
    sideRefs.status.textContent = statusWord;
    sideRefs.sessionLabel.textContent = "No session";
    sideRefs.sessionButton.textContent = "Start session";
    sideRefs.sessionButton.className = "btn primary";
    sideRefs.clock.textContent = "00:00";
    sideRefs.dot.className = "dot";
    sideRefs.chipSub.textContent = "Not connected";
    return;
  }
  sideFlame.setMood(live.sprite);
  sideRefs.status.textContent = online ? (live.paused_until ? "Paused" : live.word) : statusWord;
  const open = Boolean(live.session_start);
  sideRefs.sessionLabel.textContent = open ? "Session running" : "No session";
  sideRefs.sessionButton.textContent = open ? "End session" : "Start session";
  sideRefs.sessionButton.className = open ? "btn" : "btn primary";
  sideRefs.clock.textContent = open ? duration(live.now - live.session_start) : "00:00";
  sideRefs.dot.className = online ? "dot on" : "dot";
  sideRefs.chipSub.textContent = online ? "Always on" : "Not connected";
}

function route() {
  const id = (location.hash || "#today").slice(1);
  const page = PAGES.find((p) => p.id === id) || PAGES[0];
  if (page.id === currentId) return;
  if (current && current.destroy) current.destroy();
  currentId = page.id;
  document.querySelectorAll(".nav a").forEach((a) => {
    a.classList.toggle("on", a.dataset.page === page.id);
    if (a.dataset.page === page.id) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  pageRoot.replaceChildren();
  current = page.module.mount(pageRoot);
  pageRoot.scrollTop = 0;
}

function showToast(message) {
  const buttons = el("div", { class: "btn-row" },
    el("button", { class: "btn", text: "Fair", onclick: () => answer(message.id, true) }),
    el("button", { class: "btn", text: "I was working", onclick: () => answer(message.id, false) }));
  toast.replaceChildren(el("div", { class: "card-title", text: "Flam-E growled" }),
    el("div", { class: "small", text: message.message }), buttons);
  toast.hidden = false;
}

function answer(id, fair) {
  send({ cmd: "nudge_feedback", id, fair });
  toast.hidden = true;
}

function hideRescue() {
  rescueRoot.hidden = true;
  rescueRoot.replaceChildren();
}

function answerRescue(response) {
  send({ cmd: "rescue_response", response });
  hideRescue();
}

function showRescue(message) {
  if (state.settings && state.settings.shadow_mode) return;
  const actions = message.actions || ["Take me back", "I'm fine", "Allow this"];
  const buttons = el("div", { class: "btn-row" }, actions.map((label) =>
    el("button", { class: "btn" + (label === "Take me back" ? " primary" : ""), text: label,
      onclick: () => answerRescue(label) })));
  rescueRoot.replaceChildren(
    el("div", { class: "card-title", text: message.prompt || "Still on task?" }),
    el("div", { class: "small", text: message.window_label || "" }),
    buttons);
  rescueRoot.hidden = false;
}

function showBanner(text, fatal) {
  const parts = [el("span", { text })];
  if (!fatal) parts.push(el("button", { class: "btn", text: "Dismiss", onclick: () => { banner.hidden = true; } }));
  banner.replaceChildren(...parts);
  banner.hidden = false;
  clearTimeout(bannerTimer);
}

function showRibbon(on) {
  ribbon.replaceChildren(el("span", { text: "Sample day, not your data. Flam-E is still recording as usual." }),
    el("button", { class: "btn", text: "Exit preview", onclick: () => setPreview(false) }));
  ribbon.hidden = !on;
}

on((message) => {
  if (message.type === "nudge") showToast(message);
  if (message.type === "rescue") showRescue(message);
  if (message.type === "blind") showBanner(message.message, false);
  if (message.type === "error") {
    if (message.fatal) change({ engineError: true });
    showBanner(message.message, Boolean(message.fatal));
  }
  if (message.type === "engine_status") {
    if (message.status === "offline" || message.status === "restarting") {
      const offline = message.status === "offline";
      change({ engineError: offline });
      const fallback = offline ? "Flam-E's engine is offline." : "Flam-E's engine stopped. Restarting.";
      showBanner(message.message || fallback, offline);
      toast.hidden = true;
      hideRescue();
    } else if (message.status === "online") {
      change({ engineError: false });
      banner.hidden = true;
      send({ cmd: "get_state" });
      send({ cmd: "get_day" });
      send({ cmd: "get_week" });
      send({ cmd: "get_settings" });
    }
  }
  if (message.type === "state" && message.rescue !== "offered") hideRescue();
  if (message.type === "state" && message.quiet) {
    toast.hidden = true;
    hideRescue();
  }
  if (message.type === "state" && state.engineError && state.engineStatus === "online") {
    change({ engineError: false });
    banner.hidden = true;
  }
  if (message.type === "preview") showRibbon(message.on);
});

subscribe(updateSidebar);
buildSidebar();
window.addEventListener("hashchange", route);
route();
maybeShowWelcome(welcomeRoot);
start().then(() => {
  send({ cmd: "get_day" });
  send({ cmd: "get_week" });
});
if (isMock) document.title = "Flam-E (preview)";
export { NAMES };
