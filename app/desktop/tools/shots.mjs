// node tools/shots.mjs  -> screenshots of every page into tools/shots/
import { createRequire } from "module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
import { createServer } from "http";
import { readFile, mkdir } from "fs/promises";
import path from "path";
import { fileURLToPath } from "url";

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "renderer");
const types = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2" };
const server = createServer(async (req, res) => {
  try {
    const file = path.join(root, req.url.split("?")[0] === "/" ? "index.html" : req.url.split("?")[0]);
    res.setHeader("content-type", types[path.extname(file)] || "application/octet-stream");
    res.end(await readFile(file));
  } catch { res.statusCode = 404; res.end(); }
}).listen(0);
const port = server.address().port;
const out = path.join(root, "..", "tools", "shots");
await mkdir(out, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
page.on("pageerror", (e) => console.log("page error:", e.message));
page.on("console", (m) => { if (m.type() === "error") console.log("console:", m.text()); });
const shots = [
  ["today", "tick=off&skipwelcome", "today"],
  ["timeline", "tick=off&skipwelcome", "timeline"],
  ["week", "tick=off&skipwelcome", "week"],
  ["device", "tick=off&skipwelcome", "device"],
  ["settings", "tick=off&skipwelcome", "settings"],
  ["empty-today", "tick=off&skipwelcome&scenario=empty", "today"],
  ["empty-timeline", "tick=off&skipwelcome&scenario=empty", "timeline"],
  ["empty-week", "tick=off&skipwelcome&scenario=empty", "week"],
  ["error", "tick=off&skipwelcome&scenario=error", "today"],
  ["welcome", "tick=off", "today"],
  ["welcome-mac", "tick=off", "today"],
];
for (const [name, query, route] of shots) {
  await page.goto(`http://localhost:${port}/?${query}#${route}`);
  await page.evaluate(() => { try { localStorage.clear(); } catch (e) {} });
  if (name === "welcome-mac") await page.addInitScript(() => Object.defineProperty(navigator, "platform", { get: () => "MacIntel" }));
  if (name.startsWith("welcome")) await page.reload();
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(out, name + ".png") });
}
await browser.close();
server.close();
