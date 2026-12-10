import { expect, test } from "@playwright/test";
import path from "node:path";

const OUT = path.resolve(__dirname, "../../docs/screenshots/real");
const IMG = path.resolve(__dirname, "../../evaluation/dev/ai_activation_v1/images");
const shot = (name: string, project: string) => path.join(OUT, `${name}-${project}.png`);

const SCAM_CHAT =
  "Student: Hi, is the 1 bedroom still available? Can I see it this weekend?\n" +
  "Landlord: Yes but I'm currently abroad for work so no viewing is possible. I will mail you the keys.\n" +
  "Landlord: To hold it, buy two Apple gift cards ($500 each) and text me the codes on the back today.";

test("landing @mobile", async ({ page }, info) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.screenshot({ path: shot("01-landing", info.project.name), fullPage: true });
});

test("screenshot -> extraction -> investigation -> report -> assistant (real infrastructure)", async ({ page }, info) => {
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Check a listing/ }).click();
  await page.locator("#ls").setInputFiles(path.join(IMG, "listing_complete.png"));
  await page.getByRole("checkbox", { name: /send these images to Cloudflare/ }).check();
  await page.getByTestId("read-screenshots").click();
  await expect(page.getByTestId("extraction-draft")).toBeVisible({ timeout: 90_000 });
  await page.screenshot({ path: shot("02-extraction-draft", info.project.name), fullPage: true });
  await page.getByTestId("apply-extraction").click();
  // Real public building (City of Boston-owned) instead of the fictional demo address; conversation is fictional.
  await page.getByLabel("Address").fill("1 City Hall Square, Boston, MA 02114");
  await page.getByLabel("Messages from the landlord").fill(SCAM_CHAT);
  await page.getByLabel("Who wrote these messages?").selectOption("FULL_CONVERSATION");
  await page.getByTestId("ai-consent").check();
  await page.getByRole("checkbox", { name: /limited preview/ }).check();
  const resp = page.waitForResponse((r) => r.url().endsWith("/api/v1/analyses"), { timeout: 120_000 });
  await page.getByTestId("run-listing").click();
  const body = await (await resp).json();
  expect(body.mode).toBe("LIVE");
  await expect(page.getByTestId("report")).toBeVisible();
  await page.getByTestId("trace").locator("summary").click();
  await page.screenshot({ path: shot("03-report-real", info.project.name), fullPage: true });
  await page.getByTestId("assistant-consent").check();
  await page.getByTestId("assistant-question").fill("What does the warning about payment in my report mean?");
  await page.getByTestId("assistant-ask").click();
  await expect(page.getByTestId("assistant-answer")).toBeVisible({ timeout: 90_000 });
  await page.getByTestId("assistant-trace").locator("summary").click();
  await page.getByTestId("assistant").screenshot({ path: shot("04-assistant-report-context", info.project.name) });
});

test("ask page grounded answer @mobile", async ({ page }, info) => {
  await page.goto("/ask/");
  await page.getByTestId("assistant-consent").check();
  await page.getByTestId("assistant-question").fill("Is it normal to pay a deposit before viewing an apartment?");
  await page.getByTestId("assistant-ask").click();
  await expect(page.getByTestId("assistant-answer")).toBeVisible({ timeout: 90_000 });
  await page.getByTestId("assistant-trace").locator("summary").click();
  await page.screenshot({ path: shot("05-ask", info.project.name), fullPage: true });
});
