// Real browser capture of the SubletShield workflow on the LOCAL app (no simulated responses).
//   cd frontend && node ../submission/demo/tools/capture_demo.mjs            # live take (uses real Workers AI)
//   cd frontend && DRY=1 node ../submission/demo/tools/capture_demo.mjs      # selector check: no AI consent at all
// Writes: submission/demo/<run>/ {video/*.webm, screenshots/*.png, api/*.json (actual API responses), run.json}
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const require = createRequire(path.resolve("node_modules") + "/");
const { chromium } = require("playwright");

const DRY = process.env.DRY === "1";
// ASSIST=1: report built from manually entered fields WITHOUT AI (no quota); real AI only for the two assistant answers.
const ASSIST = process.env.ASSIST === "1";
const MANUAL = DRY || ASSIST;
const WEB = process.env.WEB || "http://localhost:3000";
const ROOT = path.resolve("..");
const OUT = path.join(ROOT, "submission", "demo", DRY ? "dry_run" : ASSIST ? "live_assistant_run" : "live_run");
const INPUTS = path.join(ROOT, "evaluation", "production_smoke", "inputs");
fs.rmSync(OUT, { recursive: true, force: true });
for (const d of ["video", "screenshots", "api"]) fs.mkdirSync(path.join(OUT, d), { recursive: true });

const ADDRESS = "249 Commonwealth Ave, Boston, MA 02116";
const CONVERSATION = [
  "Landlord: Hi! I am overseas for work so I cannot show the place.",
  "Me: Can someone else show it to me?",
  "Landlord: No, but send the $1,150 deposit by Zelle today and I will mail the keys.",
  "Landlord: Other students are interested, so you need to decide in 2 hours.",
  "Me: I would like to see it first.",
].join("\n");
const FOLLOW_UP = "What does my report mean, and what should I do next?";
const QUESTION = "Should I pay a deposit before viewing?";

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2,
  recordVideo: { dir: path.join(OUT, "video"), size: { width: 1280, height: 800 } },
});
// Hide only the Next.js development badge (not part of the product UI).
await context.addInitScript(() => {
  const s = document.createElement("style");
  s.textContent = "nextjs-portal{display:none!important}";
  document.addEventListener("DOMContentLoaded", () => document.head.appendChild(s));
});
const page = await context.newPage();
page.setDefaultTimeout(30_000);

const api = [];
page.on("response", async (r) => {
  const u = new URL(r.url());
  if (!u.pathname.startsWith("/api/v1/")) return;
  let body = null;
  try { body = await r.json(); } catch { /* non-JSON */ }
  const name = `${String(api.length + 1).padStart(2, "0")}_${u.pathname.split("/").pop()}.json`;
  api.push({ file: name, path: u.pathname, status: r.status(), at: new Date().toISOString() });
  fs.writeFileSync(path.join(OUT, "api", name), JSON.stringify(body, null, 1));
});

const log = [];
const t0 = Date.now();
const step = (s) => { log.push({ t_s: +((Date.now() - t0) / 1000).toFixed(1), step: s }); console.log(log.at(-1)); };
let shot = 0;
const snap = async (name, full = false) => {
  shot += 1;
  await page.screenshot({ path: path.join(OUT, "screenshots", `${String(shot).padStart(2, "0")}-${name}.png`), fullPage: full });
};
const pause = (ms) => page.waitForTimeout(ms);
const into = async (loc) => { await loc.scrollIntoViewIfNeeded(); await page.evaluate(() => window.scrollBy(0, -150)); };
const glide = async (px) => { for (let i = 0; i < 6; i++) { await page.mouse.wheel(0, px / 6); await pause(120); } };

// 1. Home
step("home");
await page.goto(WEB, { waitUntil: "networkidle" });
await pause(2500);
await snap("home");
await glide(700); await pause(1200); await snap("home-how-it-works");
await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" })); await pause(800);

// 2. Investigation form
step("open workspace");
await page.goto(`${WEB}/analyze`, { waitUntil: "networkidle" });
await page.getByRole("tab", { name: /Check a listing/ }).click();
await pause(1200);
await snap("workspace");

if (!MANUAL) {
  // 3-4. Screenshot upload, real Gemma 4 extraction, user confirmation
  step("upload screenshots");
  await page.getByLabel("Listing screenshots").setInputFiles(path.join(INPUTS, "ad.png"));
  await page.getByLabel("Chat screenshots").setInputFiles(path.join(INPUTS, "chat.png"));
  await page.getByRole("checkbox", { name: /send these images to Cloudflare/ }).check();
  await pause(1000);
  await snap("screenshots-selected");
  step("read screenshots (Gemma 4)");
  await page.getByTestId("read-screenshots").click();
  await page.getByTestId("apply-extraction").waitFor({ timeout: 170_000 });
  await pause(800);
  await into(page.getByTestId("apply-extraction"));
  await snap("extraction-review");
  step("confirm speakers");
  const selects = page.getByRole("combobox", { name: /Speaker of message/ });
  for (let i = 0; i < await selects.count(); i++) {
    const row = selects.nth(i).locator("xpath=..");
    const text = (await row.innerText()).toLowerCase();
    const mine = /show it to me|see it first|i would like|i'd like/.test(text);
    await selects.nth(i).selectOption(mine ? "STUDENT" : "LANDLORD");
    await pause(250);
  }
  await snap("extraction-confirmed");
  await page.getByTestId("apply-extraction").click();
  await pause(1000);
  step("set public address for the property check");
  await page.locator("#address").fill(ADDRESS);
} else {
  step("fill fields manually (dry run)");
  await page.locator("#address").fill(ADDRESS);
  await page.locator("#rent").fill("1150");
  await page.locator("#rental_type").selectOption("ENTIRE_UNIT");
  await page.locator("#bedrooms").fill("2");
  await page.locator("#messages_text").fill(CONVERSATION);
  await page.locator("#messages_source").selectOption("FULL_CONVERSATION");
  const lp = page.locator("summary").filter({ hasText: /The landlord and payment/ }).first();
  if (await lp.count() && !(await page.locator("#deposit").isVisible())) await lp.click();
  await page.locator("#deposit").fill("1150");
  await page.locator("#payment_method").selectOption("ZELLE");
  await page.locator("#before_viewing").selectOption("yes");
}
await page.locator("#address").scrollIntoViewIfNeeded();
await pause(1000);
await snap("form-filled");

// 5-6. Conversation + run the investigation
step("consent + run");
if (!MANUAL) await page.getByTestId("ai-consent").check();
const ack = page.locator('input[type="checkbox"][required]');
if (await ack.count()) await ack.first().check();
await into(page.getByTestId("run-listing"));
await pause(800);
await snap("ready-to-run");
await page.getByTestId("run-listing").click();
await pause(1500);
await snap("processing");

// 7. Verdict
step("report");
await page.getByText(/Likely scam|Proceed with caution|Checks passed/).first().waitFor({ timeout: 170_000 });
await pause(2500);
await snap("verdict");

// 8-10. Five checks, property records, HUD comparison, evidence and sources
step("five checks");
const checks = page.getByRole("heading", { name: "The five checks" });
await into(checks); await pause(1200); await snap("five-checks");
for (const name of [/Property/, /Rent/, /Conversation/]) {
  const s = page.locator("summary").filter({ hasText: name }).first();
  if (await s.count()) { await s.click(); await pause(900); await into(s); await pause(700);
    await snap(`check-${String(name).replace(/\W/g, "").toLowerCase()}`); }
}
step("detailed evidence");
const turns = page.getByTestId("turns");
if (await turns.count()) { await into(turns); await turns.locator("summary").first().click(); await pause(1000); await snap("messages-as-analysed"); }
const rules = page.getByTestId("fired-rules");
if (await rules.count()) { await rules.locator("summary").first().click(); await pause(900); await into(rules); await snap("how-verdict-decided"); }
await snap("report-full", true);

// 12. Report-specific follow-up
step("report follow-up");
await page.getByRole("button", { name: "Ask a follow-up question" }).click();
const panel = page.getByTestId("assistant").first();
await into(panel);
if (!DRY) await panel.getByTestId("assistant-consent").check();
await panel.locator("textarea, input[type=text]").first().fill(FOLLOW_UP);
await pause(800);
await panel.getByTestId("assistant-ask").click();
await panel.getByText("You asked:").first().waitFor({ timeout: 170_000 });
await pause(2000);
await into(panel);
await snap("follow-up-answer");
const how1 = panel.locator("summary").filter({ hasText: /How this answer was produced/ });
if (await how1.count()) { await how1.first().click(); await pause(1200); await snap("follow-up-trace"); }

// 11. General rental assistant question
step("ask page");
await page.goto(`${WEB}/ask`, { waitUntil: "networkidle" });
await pause(1200);
const ask = page.getByTestId("assistant").first();
if (!DRY) await ask.getByTestId("assistant-consent").check();
await ask.locator("textarea, input[type=text]").first().fill(QUESTION);
await pause(800);
await snap("ask-question");
await ask.getByTestId("assistant-ask").click();
await ask.getByText("You asked:").first().waitFor({ timeout: 170_000 });
await pause(2000);
await snap("ask-answer");
const how2 = ask.locator("summary").filter({ hasText: /How this answer was produced/ });
if (await how2.count()) { await how2.first().click(); await pause(1500); await snap("ask-trace"); }
await pause(1500);

step("done");
const video = page.video();
await context.close();
await browser.close();
fs.writeFileSync(path.join(OUT, "run.json"), JSON.stringify({
  mode: DRY ? "dry_run (no AI consent; not a demonstration of AI)" : ASSIST ? "live assistant (manual fields, deterministic report; real Workers AI for the two assistant answers)" : "live (real Cloudflare Workers AI)",
  web: WEB, started_utc: new Date(t0).toISOString(), finished_utc: new Date().toISOString(),
  video: video ? path.relative(OUT, await video.path()) : null, steps: log, api_responses: api,
}, null, 1));
console.log("saved", OUT);
