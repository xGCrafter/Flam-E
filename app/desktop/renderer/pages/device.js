import { state, subscribe, el } from "../store.js";
import { makeFlame } from "../flame.js";
import { isMock } from "../bridge.js";

export function mount(root) {
  const flame = makeFlame(256, "content");
  let connected = false;
  let previewing = false;
  let previewTimer = null;
  const lead = el("p", { class: "lead" });
  const body = el("p", { class: "small" });
  const action = el("button", { class: "btn primary", onclick: () => { connected = !connected; draw(); } });
  const moods = el("div", { class: "pills" }, ["happy", "content", "curious", "frustrated", "sleepy"].map((m) =>
    el("button", { class: "pill", text: m, onclick: () => { previewing = true; flame.setMood(m); clearTimeout(previewTimer); previewTimer = setTimeout(() => { previewing = false; draw(); }, 4000); } })));
  root.append(el("div", { class: "page-head" }, el("div", {},
    el("h1", { class: "page-title", text: "Device" }),
    el("p", { class: "page-sub", text: "The ESP32 flame is optional. The one on screen always works" }))),
    el("div", { class: "device" }, el("div", { class: "matrix" }, flame.canvas),
      el("div", { class: "device-side" }, lead, body, action,
        el("div", { class: "card" }, el("div", { class: "card-title", text: "Preview a mood" }), moods))));

  function draw() {
    if (isMock) {
      lead.textContent = connected ? "ESP32 connected" : "No device connected";
      body.textContent = connected ? "Mirroring the flame to the desk." : "Plug it in and connect to mirror the flame to your desk.";
      action.textContent = connected ? "Disconnect" : "Connect";
      action.hidden = false;
    } else {
      lead.textContent = "No device connected";
      body.textContent = "The link to the ESP32 is not built yet. Everything else works without it.";
      action.hidden = true;
    }
    if (!previewing) flame.setMood(state.live ? state.live.sprite : "content");
  }
  const stop = subscribe(draw);
  draw();
  return { destroy() { stop(); clearTimeout(previewTimer); flame.destroy(); } };
}
