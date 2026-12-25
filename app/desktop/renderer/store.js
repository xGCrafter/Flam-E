// The one place the window keeps what the engine last told it.
export const state = {
  live: null, // last "state" event
  settings: null,
  day: null,
  week: null,
  ready: false,
  engineError: false,
  engineStatus: "starting", // starting, online, restarting or offline
  engineMessage: null,
  loginItem: null,
  preview: false,
};

export function engineOnline() {
  return state.engineStatus === "online";
}

const listeners = new Set();

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function change(patch) {
  Object.assign(state, patch);
  for (const fn of listeners) fn(state);
}

export const COLORS = {
  locked_in: "var(--locked_in)",
  focused: "var(--focused)",
  drifting: "var(--drifting)",
  grumpy: "var(--grumpy)",
  away: "var(--away)",
};

export const NAMES = {
  locked_in: "Locked in",
  focused: "Focused",
  drifting: "Drifting",
  grumpy: "Grumpy",
  away: "Away",
};

export function pad(n) {
  return String(n).padStart(2, "0");
}

export function clock(seconds) {
  const d = new Date(seconds * 1000);
  return pad(d.getHours()) + ":" + pad(d.getMinutes());
}

export function duration(seconds) {
  const total = Math.max(0, Math.floor(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h ? h + ":" + pad(m) + ":" + pad(s) : pad(m) + ":" + pad(s);
}

export function hoursMinutes(minutes) {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h + "h " + pad(m) + "m";
}

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    node.append(child.nodeType ? child : document.createTextNode(child));
  }
  return node;
}
