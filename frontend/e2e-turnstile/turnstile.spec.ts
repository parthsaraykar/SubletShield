import { expect, test } from "@playwright/test";

const EXPECT_PASS = (process.env.TURNSTILE_TEST_SECRET ?? "1x").startsWith("1x");

test("AI-consented assistant request carries a Turnstile token; backend verifies it", async ({ page }) => {
  await page.goto("/ask/");
  await expect(page.getByTestId("human-check-assistant")).toHaveCount(0); // no widget without AI consent
  await page.getByTestId("assistant-consent").check();
  await expect(page.getByTestId("human-check-assistant")).toBeVisible();
  await page.getByTestId("assistant-question").fill("Is it normal to pay a deposit before viewing an apartment?");
  const resp = page.waitForResponse((r) => r.url().endsWith("/api/v1/assistant"));
  // The test site key auto-solves; wait until the token exists before asking.
  await expect(async () => {
    await page.getByTestId("assistant-ask").click();
    await expect(page.getByText(/complete the verification check/)).toHaveCount(0);
  }).toPass({ timeout: 30_000 });
  const r = await resp;
  expect(r.request().headers()["x-turnstile-token"]).toBeTruthy();
  if (EXPECT_PASS) {
    expect(r.status()).toBe(200);
    await expect(page.getByTestId("assistant-answer")).toBeVisible();
  } else {
    expect(r.status()).toBe(403);
    await expect(page.getByText(/human-verification check/)).toBeVisible();
  }
});
