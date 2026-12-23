import { state, subscribe, el, hoursMinutes, clock, COLORS, NAMES } from "../store.js";
import { send } from "../bridge.js";
import { makeFlame } from "../flame.js";

const SAYS = {
  locked_in: "Quiet in here. I'll leave you alone.",
  focused: "Good rhythm. Keep going.",
  drifting: "I've noticed the drift. No growl yet.",
  grumpy: "That was a growl. Tell me if it was fair.",
  away: "Gone for a bit? I'll keep the fire warm.",
};

export function mount(root) {
  const flame = makeFlame(256, "content");
  const eyebrow = el("div", { class: "eyebrow" });
  const word = el("div", { class: "state-word" });
  const detail = el("p", { class: "state-detail" });
  const says = el("div", { class: "says" });
  const values = {};
  const stat = (key, label) => el("div", { class: "card" },
    (values[key] = el("div", { class: "stat-value", text: "0" })), el("div", { class: "stat-label", text: label }));
  const hero = el("div", { class: "hero" },
    el("div", { class: "matrix" }, flame.canvas),
    el("div", { class: "hero-text" }, el("div", {}, eyebrow, word, detail), says));
  const stats = el("div", { class: "stats" },
    stat("keys", "keys per minute"), stat("switches", "app switches, last 10 min"), stat("idle", "idle, last 10 min"));
  const strip = el("div", { class: "strip" });
  const axis = el("div", { class: "axis" });
  const legend = el("div", { class: "legend" }, Object.keys(NAMES).map((k) =>
    el("span", {}, el("i", { style: "background:" + COLORS[k] }), NAMES[k])));
  const emptyNote = el("div", { class: "empty-note", hidden: true,
    text: "Nothing recorded yet. Press Start session and use your computer for a few minutes. Each square is five minutes, and it fills in with the colour of how that block went." });
  const day = el("section", {},
    el("div", { class: "section-head" }, el("h2", { text: "Today so far" }), legend), strip, axis, emptyNote);
  const controls = el("div", { class: "btn-row" },
    el("button", { class: "btn", text: "Pause for 1 hour", onclick: () => send({ cmd: "pause", minutes: 60 }) }),
    el("button", { class: "btn", text: "Resume", onclick: () => send({ cmd: "resume" }) }),
    el("button", { class: "btn", id: "meeting", text: "I'm in a meeting", onclick: () => send({ cmd: "meeting", on: !state.live.meeting }) }));
  root.append(el("div", { class: "page-head" }, el("div", {},
    el("h1", { class: "page-title", text: "Today" }), el("p", { class: "page-sub", id: "sub" })), controls),
    hero, stats, day);

  function draw() {
    const live = state.live;
    if (!live) {
      word.textContent = state.engineError ? "Not running" : "Starting";
      detail.textContent = state.engineError
        ? "Flam-E cannot read your activity yet. The message at the top says what to do."
        : "Waiting for the engine.";
      return;
    }
    flame.setMood(live.sprite);
    eyebrow.textContent = live.session_start ? "Session since " + clock(live.session_start) : "No session running";
    word.textContent = live.paused_until ? "Paused" : live.word;
    detail.textContent = live.detail;
    says.textContent = live.shield
      ? "Flow shield on. Flam-E is keeping its own cards and growls quiet."
      : (SAYS[live.state] || "");
    values.keys.textContent = live.stats.keys_per_min;
    values.switches.textContent = live.stats.switches;
    values.idle.textContent = live.stats.idle_percent + "%";
    document.getElementById("meeting").classList.toggle("on", live.meeting);
    const cells = state.day ? state.day.cells : [];
    const minutes = Math.round(cells.filter((c) => c.state === "focused" || c.state === "locked_in")
      .reduce((sum, c) => sum + c.minutes, 0));
    document.getElementById("sub").textContent = hoursMinutes(minutes) + " in focus today";
    const filled = cells.some((c) => c.state);
    emptyNote.hidden = filled;
    if (cells.length) {
      strip.style.gridTemplateColumns = "repeat(" + cells.length + ", 1fr)";
      strip.replaceChildren(...cells.map((c) => c.state
        ? el("div", { style: "background:" + COLORS[c.state] })
        : el("div", { class: "ghost" })));
      axis.replaceChildren(...["08", "11", "14", "17", "20"].map((h) => el("span", { text: h })));
    }
  }
  const stop = subscribe(draw);
  draw();
  return { destroy() { stop(); flame.destroy(); } };
}
