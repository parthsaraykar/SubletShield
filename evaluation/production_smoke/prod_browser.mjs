// Production browser journeys (Chromium) against the DEPLOYED site, without AI (AI needs a beta code + a human-solved
// Turnstile). Run from frontend/ (so @playwright/test resolves):
//   node ../evaluation/production_smoke/prod_browser.mjs <screenshot-dir> <results.json>
import { chromium, devices } from "@playwright/test";
import fs from "node:fs";

const [outDir, resultsFile] = process.argv.slice(2);
const BASE = "https://subletshield.pages.dev";
const API = "https://subletshield-api.onrender.com";
fs.mkdirSync(outDir, { recursive: true });
const results = [];
const rec = (name, ok, detail) => { results.push({ name, ok, detail }); console.log(ok ? "ok  " : "FAIL", name, detail ?? ""); };
const b = await chromium.launch();

async function journey(name, ctxOpts, fn) {
  const ctx = await b.newContext(ctxOpts);
  const p = await ctx.newPage();
  const errors = [];
  p.on("console", (m) => { if (m.type() === "error" && !/%c%[do]/.test(m.text())) errors.push(m.text().slice(0, 160)); });
  try { await fn(p); if (errors.length) rec(`${name}: console errors`, false, errors.slice(0, 3)); }
  catch (e) { rec(name, false, String(e).slice(0, 300)); await p.screenshot({ path: `${outDir}/FAILED-${name}.png`, fullPage: true }); }
  await ctx.close();
}

await journey("landing-desktop", { viewport: { width: 1280, height: 900 } }, async (p) => {
  await p.goto(BASE + "/");
  const h1 = await p.getByRole("heading", { level: 1 }).textContent();
  rec("landing renders", /rental scams/i.test(h1 ?? ""), h1?.trim());
  await p.screenshot({ path: `${outDir}/01-landing-desktop.png`, fullPage: true });
});

await journey("demo", { viewport: { width: 1280, height: 900 } }, async (p) => {
  await p.goto(BASE + "/analyze/");
  await p.getByRole("radio", { name: /Overseas 'owner'/ }).check();
  const r = p.waitForResponse((x) => x.url() === API + "/api/v1/analyses", { timeout: 120000 });
  await p.getByTestId("run-demo").click();
  const body = await (await r).json();
  await p.getByTestId("report").waitFor();
  const banner = await p.getByTestId("demo-banner").isVisible();
  rec("demo scenario: backend report + DEMONSTRATION banner", body.mode === "FIXTURE" && banner, `${body.mode} ${body.verdict}`);
  await p.screenshot({ path: `${outDir}/02-demo-report.png`, fullPage: true });
});

await journey("live-listing", { viewport: { width: 1280, height: 900 } }, async (p) => {
  await p.goto(BASE + "/analyze/");
  await p.getByRole("tab", { name: /Check a listing/ }).click();
  await p.getByLabel("Address").fill("249 Commonwealth Ave, Boston, MA 02116");
  await p.locator("#rent").fill("1150");
  await p.locator("#bedrooms").fill("2");
  await p.locator("#rental_type").selectOption("ENTIRE_UNIT");
  await p.getByLabel("Messages from the landlord").fill(
    "Landlord: I'm overseas so I can't show the place.\nMe: Can someone else show it?\nLandlord: No. Send the $1,150 deposit by Zelle today and I'll mail the keys.");
  await p.getByLabel("Who wrote these messages?").selectOption("FULL_CONVERSATION");
  rec("AI consent is off by default", !(await p.getByTestId("ai-consent").isChecked()));
  await p.getByRole("checkbox", { name: /limited preview/ }).check();
  const r = p.waitForResponse((x) => x.url() === API + "/api/v1/analyses", { timeout: 120000 });
  await p.getByTestId("run-listing").click();
  const resp = await r; const body = await resp.json();
  await p.getByTestId("report").waitFor();
  const st = Object.fromEntries(Object.entries(body.checks).map(([k, v]) => [k, v.status]));
  rec("live listing report (no AI)", resp.status() === 200 && body.mode === "LIVE", `${body.verdict} ${JSON.stringify(st)}`);
  const uiVerdict = (await p.getByTestId("verdict-label").textContent())?.trim();
  const expectedLabel = { LIKELY_SCAM: /likely scam/i, CAUTION: /caution/i, CHECKS_PASSED: /checks passed/i }[body.verdict];
  rec("UI verdict label matches the API verdict", !!uiVerdict && !!expectedLabel && expectedLabel.test(uiVerdict), `${uiVerdict} / ${body.verdict}`);
  const cites = await p.getByTestId("citations").count();
  rec("report shows citations section", cites > 0);
  rec("no probability shown", !/\d+\s?% (chance|probability|likely)/i.test(await p.getByTestId("report").innerText()));
  await p.screenshot({ path: `${outDir}/03-live-report-desktop.png`, fullPage: true });
});

await journey("assistant-no-ai", { viewport: { width: 1280, height: 900 } }, async (p) => {
  await p.goto(BASE + "/ask/");
  await p.getByTestId("assistant-question").fill("Is it normal to pay a deposit before viewing an apartment?");
  const r = p.waitForResponse((x) => x.url() === API + "/api/v1/assistant", { timeout: 120000 });
  await p.getByTestId("assistant-ask").click();
  const body = await (await r).json();
  await p.getByTestId("assistant-answer").waitFor();
  rec("assistant without AI: cited excerpts", body.answer_mode === "EXCERPTS_ONLY" && (body.citations || []).length > 0,
      `${body.answer_mode} citations=${(body.citations || []).length}`);
  await p.screenshot({ path: `${outDir}/04-assistant-excerpts.png`, fullPage: true });
});

await journey("ai-consent-gates", { viewport: { width: 1280, height: 900 } }, async (p) => {
  await p.goto(BASE + "/analyze/");
  await p.getByRole("tab", { name: /Check a listing/ }).click();
  await p.getByTestId("ai-consent").check();
  const beta = await p.getByTestId("beta-code-analysis").isVisible();
  await p.getByTestId("human-check-analysis").waitFor();
  rec("AI consent shows beta-code field and Turnstile widget", beta);
  await p.getByLabel("Messages from the landlord").fill("Landlord: Send the deposit by Zelle before the viewing.");
  await p.getByRole("checkbox", { name: /limited preview/ }).check();
  await p.getByTestId("run-listing").click();
  const err = await p.getByTestId("error").first().textContent({ timeout: 10000 }).catch(() => "");
  rec("submitting AI analysis without completing the human check is blocked with a message", /verification|human/i.test(err ?? ""), err?.trim().slice(0, 140));
  await p.screenshot({ path: `${outDir}/05-ai-consent-beta-turnstile.png`, fullPage: true });
});

await journey("validation-and-upload", { viewport: { width: 1280, height: 900 } }, async (p) => {
  await p.goto(BASE + "/analyze/");
  await p.getByRole("tab", { name: /Check a listing/ }).click();
  await p.getByRole("checkbox", { name: /limited preview/ }).check();
  await p.getByTestId("run-listing").click();
  const err = await p.getByTestId("error").first().textContent({ timeout: 10000 }).catch(() => "");
  rec("empty listing shows a validation message", !!err, err?.trim().slice(0, 120));
  await p.getByLabel("Listing screenshots").setInputFiles("../evaluation/production_smoke/inputs/ad.png");
  const r = p.waitForResponse((x) => x.url() === API + "/api/v1/extractions", { timeout: 120000 });
  await p.getByTestId("read-screenshots").click();
  const body = await (await r).json();
  rec("screenshot without consent is not sent to AI", body.status === "NOT_REQUESTED", body.status);
  await p.screenshot({ path: `${outDir}/06-validation-upload-no-consent.png`, fullPage: true });
});

await journey("export", { viewport: { width: 1280, height: 900 }, acceptDownloads: true }, async (p) => {
  await p.goto(BASE + "/analyze/");
  await p.getByRole("radio", { name: /Overseas 'owner'/ }).check();
  const r = p.waitForResponse((x) => x.url() === API + "/api/v1/analyses", { timeout: 120000 });
  await p.getByTestId("run-demo").click();
  const api = await (await r).json();
  await p.getByTestId("report").waitFor();
  const dl = p.waitForEvent("download");
  await p.getByTestId("download-report").click();
  const file = await dl; const path = await file.path();
  const saved = JSON.parse(fs.readFileSync(path, "utf8"));
  rec("report export (JSON) matches the API report", saved.verdict === api.verdict && saved.report_id === api.report_id
      && /-DEMO-/.test(file.suggestedFilename()), `${file.suggestedFilename()} verdict=${saved.verdict}`);
  rec("print / save-as-PDF button present", await p.getByRole("button", { name: /Print/ }).isVisible());
});

await journey("mobile", { ...devices["Pixel 7"] }, async (p) => {
  await p.goto(BASE + "/analyze/");
  await p.getByRole("radio", { name: /Summer room sublet/ }).check();
  const r = p.waitForResponse((x) => x.url() === API + "/api/v1/analyses", { timeout: 120000 });
  await p.getByTestId("run-demo").click();
  await r; await p.getByTestId("report").waitFor();
  const overflow = await p.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  rec("mobile report renders without horizontal overflow", !overflow);
  await p.screenshot({ path: `${outDir}/07-mobile-report.png`, fullPage: true });
});

await b.close();
fs.writeFileSync(resultsFile, JSON.stringify(results, null, 1));
console.log("failures:", results.filter((r) => !r.ok).length, "of", results.length);
