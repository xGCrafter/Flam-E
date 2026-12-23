// The first-launch card: what is recorded, how to allow it, and a way to look around first.
import { el, state } from "./store.js";
import { setPreview } from "./bridge.js";

const KEY = "flame-welcomed";

function seen() {
  try {
    return localStorage.getItem(KEY) === "yes";
  } catch (error) {
    return false;
  }
}

function remember() {
  try {
    localStorage.setItem(KEY, "yes");
  } catch (error) {
    // private window: it will ask again next time, which is fine
  }
}

export function maybeShowWelcome(root) {
  if (seen() || new URLSearchParams(location.search).has("skipwelcome")) return;
  showWelcome(root);
}

export function showWelcome(root) {
  const mac = (window.flame ? window.flame.platform : navigator.platform).toLowerCase().includes("darwin")
    || navigator.platform.toLowerCase().includes("mac");
  const close = () => {
    remember();
    root.hidden = true;
    root.replaceChildren();
  };
  const open = (which) => window.flame && window.flame.openPrivacySettings(which);
  const steps = mac
    ? el("ol", { class: "steps" },
        el("li", {}, el("span", { text: "Allow Accessibility" }),
          el("button", { class: "btn", text: "Open settings", onclick: () => open("accessibility") })),
        el("li", {}, el("span", { text: "Allow Input Monitoring" }),
          el("button", { class: "btn", text: "Open settings", onclick: () => open("input") })),
        el("li", {}, el("span", { text: "Allow Automation separately for each browser when macOS asks to read the current site (Firefox does not provide a site host)" })),
        el("li", {}, el("span", { text: "Quit and open Flam-E again" })))
    : el("p", { class: "small", text: "Nothing to allow on Windows. Press Start session when you sit down to work." });
  const card = el("div", { class: "welcome-card", role: "dialog", "aria-label": "Welcome to Flam-E" },
    el("h2", { class: "page-title", text: "Welcome to Flam-E" }),
    el("p", { class: "state-detail", text: "Flam-E watches how you work and shows it as a small flame. It starts empty, so the pages fill in as you use your computer." }),
    el("div", { class: "recorded" },
      el("div", { class: "col" }, el("h3", { class: "saved", text: "Saved" }),
        el("div", { text: "Timing of typing and mouse use" }), el("div", { text: "Which app is in front" }),
        el("div", { text: "One word per browser tab, like work or video" })),
      el("div", { class: "col" }, el("h3", { text: "Never saved" }),
        el("div", { text: "Which keys you press" }), el("div", { text: "Anything you type" }),
        el("div", { text: "Mouse positions" }), el("div", { text: "Window titles and addresses (read in memory only, never saved)" }),
        el("div", { text: "Screenshots" }))),
    mac ? el("div", { class: "card-title", text: "Before it can see anything" }) : null,
    steps,
    el("div", { class: "btn-row" },
      el("button", { class: "btn primary", text: "Got it", onclick: close }),
      el("button", { class: "btn", text: "Preview with a sample day", onclick: () => { setPreview(true); close(); } })));
  root.replaceChildren(card);
  root.hidden = false;
  void state;
}
