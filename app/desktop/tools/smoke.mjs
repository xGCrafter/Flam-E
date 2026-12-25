// Short Electron smoke checks: npm run smoke
// Uses temporary user-data folders so the real database is never touched.
import { createRequire } from "module";
const require = createRequire(import.meta.url);
const { _electron: electron } = require("playwright");
const electronPath = require("electron");
import { existsSync } from "fs";
import { mkdtemp, rm } from "fs/promises";
import os from "os";
import path from "path";
import { fileURLToPath } from "url";

const desktop = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = path.join(desktop, "..", "..");
const venvPython = process.platform === "win32"
  ? path.join(repoRoot, ".venv", "Scripts", "python.exe")
  : path.join(repoRoot, ".venv", "bin", "python3");
const defaultPython = existsSync(venvPython)
  ? venvPython
  : (process.env.FLAME_PYTHON || (process.platform === "win32" ? "python" : "python3"));

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function launch(extraEnv = {}) {
  const userData = await mkdtemp(path.join(os.tmpdir(), "flame-smoke-"));
  const app = await electron.launch({
    executablePath: electronPath,
    args: ["."],
    cwd: desktop,
    env: {
      ...process.env,
      FLAME_USER_DATA: userData,
      FLAME_PYTHON: defaultPython,
      ...extraEnv,
    },
    timeout: 20000,
  });
  const page = await app.firstWindow();
  page.on("pageerror", (error) => console.error("[page error]", error.message));
  await page.waitForSelector("#page", { timeout: 15000 });
  return { app, page, userData };
}

async function dismissWelcome(page) {
  await page.waitForTimeout(250);
  const button = page.locator("#welcome:not([hidden]) button", { hasText: "Got it" });
  if (await button.count()) await button.click();
}

async function close(ctx) {
  if (!ctx) return;
  try {
    await ctx.app.close();
  } catch (error) {
    console.error("[smoke] close warning:", error.message);
  }
  try {
    await rm(ctx.userData, { recursive: true, force: true });
  } catch (error) {
    console.error("[smoke] cleanup warning:", error.message);
  }
}

let first = null;
let second = null;
try {
  // 1. App starts, engine reaches online, Today renders.
  first = await launch();
  const { page } = first;
  await dismissWelcome(page);
  await page.waitForFunction(() => document.querySelector("#page h1")?.textContent === "Today", null, { timeout: 15000 });
  await page.waitForSelector("#sidebar .dot.on", { timeout: 15000 });
  const startWord = await page.locator(".state-word").innerText();
  assert(startWord && !["Starting", "Offline", "Restarting"].includes(startWord), "Today did not show engine state: " + startWord);
  console.log("ok 1 - startup, engine online, Today renders");

  // 2. Sidebar navigation opens every page.
  for (const [id, title] of [["timeline", "Timeline"], ["week", "Week"], ["device", "Device"], ["settings", "Settings"], ["today", "Today"]]) {
    await page.click(`a[data-page="${id}"]`);
    await page.waitForFunction((expected) => document.querySelector("#page h1")?.textContent === expected, title, { timeout: 5000 });
  }
  console.log("ok 2 - navigation opens every page");

  // 3. Preview goes in and out cleanly.
  await page.click('a[data-page="settings"]');
  await page.waitForSelector('button:has-text("Show a sample day")', { timeout: 5000 });
  await page.click('button:has-text("Show a sample day")');
  await page.waitForSelector("#ribbon:not([hidden])", { timeout: 5000 });
  await page.click('a[data-page="today"]');
  await page.waitForFunction(() => document.querySelector(".state-word")?.textContent === "Focused", null, { timeout: 5000 });
  await page.click('#ribbon button:has-text("Exit preview")');
  await page.waitForFunction(() => {
    const ribbon = document.getElementById("ribbon");
    const word = document.querySelector(".state-word")?.textContent || "";
    const sub = document.getElementById("sub")?.textContent || "";
    return ribbon && ribbon.hidden && word !== "Focused" && sub.startsWith("0h 00m");
  }, null, { timeout: 8000 });
  const afterPreview = await page.evaluate(() => ({
    ribbonHidden: document.getElementById("ribbon").hidden,
    word: document.querySelector(".state-word")?.textContent || "",
    detail: document.querySelector(".state-detail")?.textContent || "",
    keys: document.querySelector(".stat-value")?.textContent || "",
    sub: document.getElementById("sub")?.textContent || "",
  }));
  assert(afterPreview.ribbonHidden, "preview ribbon stayed visible after exit");
  assert(afterPreview.word !== "Focused", "sample state stayed on screen after exit");
  assert(!afterPreview.detail.includes("Code for the last 12 minutes"), "sample detail stayed on screen");
  assert(afterPreview.keys === "0", "sample stats stayed on screen: " + afterPreview.keys);
  assert(afterPreview.sub.startsWith("0h 00m"), "sample day stayed on screen: " + afterPreview.sub);
  console.log("ok 3 - preview enters and exits cleanly");

  // 4. Settings renders, a normal toggle round-trips, login item is disabled in dev.
  await page.click('a[data-page="settings"]');
  await page.waitForSelector('.switch[aria-label="Growls"]', { timeout: 5000 });
  const growls = page.locator('.switch[aria-label="Growls"]');
  await page.waitForFunction(() => document.querySelector('.switch[aria-label="Growls"]')?.getAttribute("aria-checked") === "true", null, { timeout: 5000 });
  await growls.click();
  await page.waitForFunction(() => document.querySelector('.switch[aria-label="Growls"]')?.getAttribute("aria-checked") === "false", null, { timeout: 5000 });
  await growls.click();
  await page.waitForFunction(() => document.querySelector('.switch[aria-label="Growls"]')?.getAttribute("aria-checked") === "true", null, { timeout: 5000 });
  const login = page.locator('.switch[aria-label="Open at login"]');
  await login.waitFor({ timeout: 5000 });
  assert(await login.isDisabled(), "Open at login should be disabled in an unpackaged development run");
  const loginHint = await login.evaluate((node) => node.closest(".card").innerText);
  assert(loginHint.includes("installed app"), "Open at login should explain why it is disabled: " + loginHint);
  const settingsCards = await page.locator("#page .card").count();
  assert(settingsCards >= 5, "Settings rendered too few cards: " + settingsCards);
  console.log("ok 4 - settings render, toggle round-trips, login item disabled in dev");

  await close(first);
  first = null;

  // 5. Broken Python path shows the offline state everywhere.
  second = await launch({ FLAME_PYTHON: "/nonexistent/flame-python-for-smoke-test" });
  const broken = second.page;
  await dismissWelcome(broken);
  await broken.waitForFunction(() => {
    const banner = document.getElementById("banner");
    return banner && !banner.hidden && /Could not start Python/.test(banner.textContent || "");
  }, null, { timeout: 15000 });
  assert(await broken.locator("#sidebar .session-box .btn").isDisabled(), "sidebar session button should be disabled offline");
  assert(await broken.locator('#page button:has-text("Pause for 1 hour")').isDisabled(), "Pause should be disabled offline");
  assert(await broken.locator('#page button:has-text("I\'m in a meeting")').isDisabled(), "Meeting should be disabled offline");
  await broken.click('a[data-page="settings"]');
  await broken.waitForFunction(() => document.getElementById("page")?.innerText.includes("Engine offline"), null, { timeout: 5000 });
  const offlineSettings = await broken.evaluate(() => {
    const buttons = [...document.querySelectorAll("#page button")];
    const preview = buttons.find((b) => b.textContent === "Show a sample day");
    return {
      cards: document.querySelectorAll("#page .card").length,
      previewEnabled: Boolean(preview) && !preview.disabled,
      text: document.getElementById("page")?.innerText || "",
    };
  });
  assert(offlineSettings.cards >= 2, "Settings should not be blank when offline: " + offlineSettings.cards);
  assert(offlineSettings.previewEnabled, "Sample preview should stay usable when offline");
  assert(offlineSettings.text.includes("Engine offline"), "Settings should show the offline card");
  await broken.click('button:has-text("Show a sample day")');
  await broken.waitForSelector("#ribbon:not([hidden])", { timeout: 5000 });
  await broken.click('a[data-page="today"]');
  await broken.waitForFunction(() => document.querySelector(".state-word")?.textContent === "Focused", null, { timeout: 5000 });
  await broken.click('#ribbon button:has-text("Exit preview")');
  await broken.waitForFunction(() => {
    const ribbon = document.getElementById("ribbon");
    const word = document.querySelector(".state-word")?.textContent || "";
    const sub = document.getElementById("sub")?.textContent || "";
    return ribbon && ribbon.hidden && word !== "Focused" && sub === "";
  }, null, { timeout: 5000 });
  console.log("ok 5 - broken engine shows offline state, disabled controls and clean preview exit");

  console.log("smoke: all 5 checks passed");
} catch (error) {
  console.error("smoke failed:", error.message);
  process.exitCode = 1;
} finally {
  await close(first);
  await close(second);
}
