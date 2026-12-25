import { state, subscribe, el, clock, pad, COLORS, NAMES } from "../store.js";

export function mount(root) {
  let picked = null;
  const rows = el("div", { class: "rows" });
  const detail = el("aside", { class: "detail" });
  root.append(el("div", { class: "page-head" }, el("div", {},
    el("h1", { class: "page-title", text: "Timeline" }),
    el("p", { class: "page-sub", text: "Today from 08:00 to 20:00, one square per five minutes" }))),
    el("div", { class: "timeline" }, rows, detail));

  function showDetail() {
    const c = picked && state.day ? state.day.cells.find((x) => x.start === picked.start) : null;
    if (!c) {
      const empty = state.day && !state.day.cells.some((x) => x.state);
      detail.replaceChildren(el("div", { class: "card-title", text: empty ? "Nothing recorded yet" : "Pick a square" }),
        el("p", { class: "small", text: empty
          ? "Press Start session and use your computer. Each block of five minutes shows up here with what it looked like."
          : "Select any five minute block to see what happened in it." }));
      return;
    }
    detail.replaceChildren(
      el("div", { class: "detail-time", text: clock(c.start) + " to " + clock(c.end) }),
      el("div", { class: "detail-state" }, el("i", { style: "background:" + (c.state ? COLORS[c.state] : "var(--empty)") }),
        c.state ? NAMES[c.state] : "No data"),
      c.state ? el("dl", { class: "kv" },
        el("dt", { text: "Keys per minute" }), el("dd", { text: String(c.keys_per_min) }),
        el("dt", { text: "Main app" }), el("dd", { text: c.app || "App names off" }),
        el("dt", { text: "App switches" }), el("dd", { text: String(c.switches) })) : null);
  }

  function draw() {
    if (!state.day) {
      picked = null;
      rows.replaceChildren();
      const offline = state.engineStatus === "offline";
      detail.replaceChildren(el("div", { class: "card-title", text: offline ? "Engine offline" : "Waiting for data" }),
        el("p", { class: "small", text: offline
          ? (state.engineMessage || "Flam-E is not recording right now. The message at the top says what to do.")
          : "Your recorded day will show up here in a moment." }));
      return;
    }
    const cells = state.day.cells;
    if (picked && !cells.some((x) => x.start === picked.start)) picked = null;
    const out = [];
    for (let i = 0; i < cells.length; i += 12) {
      const hour = new Date(cells[i].start * 1000).getHours();
      out.push(el("div", { class: "row" }, el("div", { class: "hour", text: pad(hour) }),
        el("div", { class: "cells" }, cells.slice(i, i + 12).map((c) => el("button", {
          class: "cell" + (picked && picked.start === c.start ? " picked" : ""),
          style: c.state ? "background:" + COLORS[c.state] : "",
          ...(c.state ? {} : { class: "cell ghost" + (picked && picked.start === c.start ? " picked" : "") }),
          "aria-label": clock(c.start) + " " + (c.state ? NAMES[c.state] : "no data"),
          onclick: () => { picked = c; draw(); },
        })))));
    }
    rows.replaceChildren(...out);
    showDetail();
  }
  const stop = subscribe(draw);
  draw();
  return { destroy: stop };
}
