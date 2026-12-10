import { expect, test, type Page } from "@playwright/test";

const SHOTS = "../docs/screenshots";

async function runDemo(page: Page, title: RegExp) {
  await page.goto("/analyze/");
  await page.getByRole("radio", { name: title }).check();
  const responsePromise = page.waitForResponse((r) => r.url().endsWith("/api/v1/analyses") && r.request().method() === "POST");
  await page.getByTestId("run-demo").click();
  const response = await responsePromise;
  expect(response.status()).toBe(200);
  const body = await response.json();
  await expect(page.getByTestId("report")).toBeVisible();
  return body;
}

test("landing page shows branding, five checks and disclaimers @mobile", async ({ page }, info) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Spot rental scams");
  await expect(page.getByText("Check Before You Rent")).toBeVisible();
  for (const t of ["Property records", "Landlord authorization", "Rent comparison", "Photo reuse", "Conversation red flags"]) {
    await expect(page.locator("[data-slot=card-title]", { hasText: t })).toBeVisible();
  }
  await expect(page.getByText(/not affiliated with the City of Boston/)).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/landing-${info.project.name}.png`, fullPage: true });
});

test("high-risk demo renders the backend's report with demonstration labels @mobile", async ({ page }, info) => {
  const body = await runDemo(page, /Overseas 'owner'/);
  // The rendered verdict is exactly what the backend returned (no hard-coded report in the frontend).
  await expect(page.getByTestId("verdict-headline")).toHaveText(body.headline);
  expect(body.verdict).toBe("LIKELY_SCAM");
  await expect(page.getByTestId("verdict-label")).toContainText("Likely scam");
  await expect(page.getByTestId("demo-banner")).toContainText("DEMONSTRATION");
  for (const c of ["PROPERTY", "LANDLORD", "RENT", "IMAGE", "CONVERSATION"]) {
    await expect(page.getByTestId(`check-${c}`)).toBeVisible();
  }
  await expect(page.getByTestId("check-IMAGE").getByTestId("status-badge")).toHaveText(/High risk/);
  await expect(page.getByTestId("fired-rules")).toContainText("LS-1");
  await expect(page.getByTestId("citations")).toContainText("Rental Listing Scams");
  await page.screenshot({ path: `${SHOTS}/demo-likely-scam-${info.project.name}.png`, fullPage: true });
});

test("ambiguous demo shows unknown checks as 'Not verified' and caution", async ({ page }) => {
  const body = await runDemo(page, /Summer room sublet/);
  expect(body.verdict).toBe("CAUTION");
  await expect(page.getByTestId("verdict-label")).toContainText("Caution");
  await expect(page.getByTestId("check-RENT").getByTestId("status-badge")).toHaveText(/Not verified/);
  await expect(page.getByTestId("check-IMAGE").getByTestId("status-badge")).toHaveText(/Not verified/);
  await expect(page.getByTestId("completeness")).toContainText("not a probability");
  await page.screenshot({ path: `${SHOTS}/demo-caution-desktop.png`, fullPage: true });
});

test("low-risk demo passes checks without implying a guarantee", async ({ page }) => {
  const body = await runDemo(page, /Verified owner/);
  expect(body.verdict).toBe("CHECKS_PASSED");
  await expect(page.getByTestId("verdict-label")).toContainText("Checks passed");
  await expect(page.getByTestId("verdict")).toContainText("not a guarantee");
  await expect(page.getByTestId("check-PROPERTY")).toContainText("Housing-condition records (not scam indicators)");
  await expect(page.getByTestId("demo-banner")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/demo-checks-passed-desktop.png`, fullPage: true });
});

test("limited-preview listing check runs the live path with no demo data", async ({ page }) => {
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Check a listing/ }).click();
  await page.getByLabel("Messages from the landlord").fill(
    "I'm out of the country so I can't show the apartment. Please pay the deposit with Apple gift cards today.",
  );
  await page.getByLabel("Address").fill("1 Real Street, Boston, MA");
  await page.getByRole("checkbox", { name: /limited preview/ }).check();
  const resp = page.waitForResponse((r) => r.url().endsWith("/api/v1/analyses"));
  await page.getByTestId("run-listing").click();
  const body = await (await resp).json();
  expect(body.mode).toBe("LIVE");
  expect(body.verdict).toBe("LIKELY_SCAM");
  await expect(page.getByTestId("preview-banner")).toBeVisible();
  await expect(page.getByTestId("demo-banner")).toHaveCount(0);
  await expect(page.getByTestId("check-PROPERTY").getByTestId("status-badge")).toHaveText(/Not verified/);
  await page.screenshot({ path: `${SHOTS}/live-preview-likely-scam-desktop.png`, fullPage: true });
});

test("backend validation errors are shown with field details", async ({ page }) => {
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Check a listing/ }).click();
  await page.getByLabel("Listing link").fill("http://169.254.169.254/latest/meta-data/");
  await page.getByRole("checkbox", { name: /limited preview/ }).check();
  await page.getByTestId("run-listing").click();
  await expect(page.getByTestId("error")).toContainText("Some fields are invalid");
  await expect(page.getByTestId("error")).toContainText("listing_url");
});

test("client-side check: empty listing is not sent", async ({ page }) => {
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Check a listing/ }).click();
  await page.getByRole("checkbox", { name: /limited preview/ }).check();
  await page.getByTestId("run-listing").click();
  await expect(page.getByTestId("error")).toContainText("Add at least one of");
});

test("network failure shows a recoverable error", async ({ page }) => {
  await page.route("**/api/v1/analyses", (route) => route.abort("connectionrefused"));
  await page.goto("/analyze/");
  await page.getByTestId("run-demo").click();
  await expect(page.getByTestId("error")).toContainText("Could not reach the SubletShield server");
  await expect(page.getByTestId("report")).toHaveCount(0);
});
