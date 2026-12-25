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
  const sub = el("p", { class: "page-sub", id: "sub" });
  const legend = el("div", { class: "legend" }, Object.keys(NAMES).map((k) =>
    el("span", {}, el("i", { style: "background:" + COLORS[k] }), NAMES[k])));
  const emptyNote = el("div", { class: "empty-note", hidden: true,
    text: "Nothing recorded yet. Press Start session and use your computer for a few minutes. Each square is five minutes, and it fills in with the colour of how that block went." });
  const day = el("section", {},
    el("div", { class: "section-head" }, el("h2", { text: "Today so far" }), legend), strip, axis, emptyNote);
  const pauseButton = el("button", { class: "btn", text: "Pause for 1 hour", onclick: () => send({ cmd: "pause", minutes: 60 }) });
  const resumeButton = el("button", { class: "btn", text: "Resume", onclick: () => send({ cmd: "resume" }) });
  const meetingButton = el("button", { class: "btn", id: "meeting", text: "I'm in a meeting", onclick: () => send({ cmd: "meeting", on: !state.live.meeting }) });
  const controls = el("div", { class: "btn-row" }, pauseButton, resumeButton, meetingButton);
  root.append(el("div", { class: "page-head" }, el("div", {},
    el("h1", { class: "page-title", text: "Today" }), sub), controls),
    hero, stats, day);

  function draw() {
    const live = state.live;
    const online = state.engineStatus === "online" || state.preview;
    pauseButton.disabled = !online;
    resumeButton.disabled = !online;
    meetingButton.disabled = !online;
    if (!online || !live) {
      word.textContent = state.engineStatus === "offline"
        ? "Offline"
        : state.engineStatus === "restarting" ? "Restarting" : "Starting";
      detail.textContent = state.engineStatus === "offline"
        ? (state.engineMessage || "Flam-E's engine is not running. The message at the top says what to do.")
        : state.engineStatus === "restarting"
          ? "Flam-E's engine stopped and is starting again."
          : "Waiting for the engine.";
      says.textContent = "";
      eyebrow.textContent = "";
      if (!live) {
        values.keys.textContent = "0";
        values.switches.textContent = "0";
        values.idle.textContent = "0%";
        meetingButton.classList.remove("on");
      }
    } else {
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
      meetingButton.classList.toggle("on", live.meeting);
    }
    const cells = state.day ? state.day.cells : [];
    const minutes = Math.round(cells.filter((c) => c.state === "focused" || c.state === "locked_in")
      .reduce((sum, c) => sum + c.minutes, 0));
    sub.textContent = state.day ? hoursMinutes(minutes) + " in focus today" : "";
    const filled = cells.some((c) => c.state);
    emptyNote.hidden = !(state.day && !filled);
    if (cells.length) {
      strip.style.gridTemplateColumns = "repeat(" + cells.length + ", 1fr)";
      strip.replaceChildren(...cells.map((c) => c.state
        ? el("div", { style: "background:" + COLORS[c.state] })
        : el("div", { class: "ghost" })));
      axis.replaceChildren(...["08", "11", "14", "17", "20"].map((h) => el("span", { text: h })));
    } else {
      strip.style.gridTemplateColumns = "";
      strip.replaceChildren();
      axis.replaceChildren();
    }
  }
  const stop = subscribe(draw);
  draw();
  return { destroy() { stop(); flame.destroy(); } };
}
