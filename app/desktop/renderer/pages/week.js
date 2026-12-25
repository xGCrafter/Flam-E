import { state, subscribe, el, hoursMinutes, COLORS } from "../store.js";

const NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function mount(root) {
  const list = el("div", { class: "card" });
  const tiles = el("div", { class: "tiles" });
  root.append(el("div", { class: "page-head" }, el("div", {},
    el("h1", { class: "page-title", text: "Week" }),
    el("p", { class: "page-sub", text: "Each day from 07:00 to 23:00, one square per 15 minutes" }))),
    tiles, list);

  function draw() {
    const w = state.week;
    if (!w) {
      tiles.replaceChildren();
      const offline = state.engineStatus === "offline";
      list.replaceChildren(el("div", { class: "empty-note", text: offline
        ? (state.engineMessage || "Engine offline. The message at the top says what to do.")
        : "Waiting for this week's data." }));
      return;
    }
    const total = w.days.reduce((sum, d) => sum + d.focus_minutes, 0);
    const tile = (value, label) => el("div", { class: "tile" }, el("div", { class: "pixel", text: value }),
      el("div", { class: "stat-label", text: label }));
    tiles.replaceChildren(tile(hoursMinutes(total), "in focus sessions this week"),
      tile(String(w.growls), "growls this week"), tile(String(w.fair), "of them you called fair"));
    const anything = w.days.some((d) => d.cells.some((c) => c.state));
    list.replaceChildren(...(anything ? [] : [el("div", { class: "empty-note",
      text: "Nothing recorded this week yet. Each row is a day, and the squares fill in as you work." })]),
      ...w.days.map((d, i) => el("div", { class: "week-day" },
      el("div", { class: "week-name", text: NAMES[i] }),
      el("div", { class: "week-cells" }, d.cells.map((c) =>
        c.state ? el("div", { style: "background:" + COLORS[c.state] }) : el("div", { class: "ghost" }))),
      el("div", { class: "week-hours", text: hoursMinutes(d.focus_minutes) }))));
  }
  const stop = subscribe(draw);
  draw();
  return { destroy: stop };
}
