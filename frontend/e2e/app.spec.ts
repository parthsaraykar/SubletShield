import { expect, test, type Page } from "@playwright/test";

const SHOTS = "../docs/screenshots";

async function runDemo(page: Page, title: RegExp) {
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Try an example/ }).click();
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
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Home starts with trust");
  await expect(page.getByText("Know what you're renting before you send money.").first()).toBeVisible();
  // The hero preview is explicitly labelled as an illustration, never a live result.
  await expect(page.getByText("Illustration only — not a real listing or a live result.")).toBeVisible();
  for (const t of ["Share a listing or conversation", "Check the evidence", "Know what to do next"]) {
    await expect(page.getByRole("heading", { name: t })).toBeVisible();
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
  await expect(page.getByTestId("verdict-label")).toContainText("Proceed with caution");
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
  await page.getByLabel("Who wrote these messages?").selectOption("LANDLORD_ONLY");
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
  await page.getByRole("tab", { name: /Try an example/ }).click();
  await page.getByTestId("run-demo").click();
  await expect(page.getByTestId("error")).toContainText("Could not reach the SubletShield server");
  await expect(page.getByTestId("report")).toHaveCount(0);
});

test("student questions are not attributed to the landlord", async ({ page }) => {
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Check a listing/ }).click();
  await page.getByLabel("Messages from the landlord").fill(
    "Me: Can I pay with gift cards?\nLandlord: Absolutely not, please come view the property first.",
  );
  await page.getByLabel("Who wrote these messages?").selectOption("FULL_CONVERSATION");
  await page.getByRole("checkbox", { name: /limited preview/ }).check();
  const resp = page.waitForResponse((r) => r.url().endsWith("/api/v1/analyses"));
  await page.getByTestId("run-listing").click();
  const body = await (await resp).json();
  expect(body.verdict).not.toBe("LIKELY_SCAM");
  await page.getByTestId("turns").locator("summary").click();
  await expect(page.getByTestId("turns")).toContainText("You · high confidence");
  await expect(page.getByTestId("turns")).toContainText("landlord · high confidence");
  await expect(page.getByTestId("ai-unavailable")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/live-attribution-desktop.png`, fullPage: true });
});

test("screenshot upload requires consent and reports honest availability", async ({ page }) => {
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Check a listing/ }).click();
  await expect(page.getByTestId("availability")).toBeVisible();
  const png = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
  await page.getByLabel("Listing screenshots").setInputFiles({ name: "listing.png", mimeType: "image/png", buffer: png });
  await page.getByTestId("read-screenshots").click();
  await expect(page.getByTestId("extraction-draft")).toContainText("not requested");
  await expect(page.getByTestId("extraction-draft")).toContainText("did not consent");
  await page.getByRole("checkbox", { name: /send these images to Cloudflare/ }).check();
  await page.getByTestId("read-screenshots").click();
  await expect(page.getByTestId("extraction-draft")).toContainText("not configured");
});

test("conflicting values from different screenshots are shown and not auto-filled (P-9)", async ({ page }) => {
  // The extraction response is mocked (shape of a real Gemma response recorded 2026-12-11); the UI logic is under test.
  await page.route("**/api/v1/extractions", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
    status: "COMPLETED", model_id: "@cf/google/gemma-4-26b-a4b-it", images_received: 2, images_processed: 2,
    rejected_images: [], dropped_fields: 0, conversation_turns: [], limitations: [],
    fields: [
      { name: "rent_usd_per_month", value: 1150, source_ref: "listing_screenshot:1", source_text: "$1,150", status: "MODEL_EXTRACTED_UNCONFIRMED" },
      { name: "rental_type", value: "ENTIRE_UNIT", source_ref: "listing_screenshot:1", source_text: "entire unit", status: "MODEL_EXTRACTED_UNCONFIRMED" },
      { name: "rental_type", value: "SHORT_TERM_SUBLET", source_ref: "listing_screenshot:2", source_text: "Sublet", status: "MODEL_EXTRACTED_UNCONFIRMED" },
    ] }) }));
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Check a listing/ }).click();
  const png = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
  await page.getByLabel("Listing screenshots").setInputFiles({ name: "listing.png", mimeType: "image/png", buffer: png });
  await page.getByRole("checkbox", { name: /send these images to Cloudflare/ }).check();
  await page.getByTestId("read-screenshots").click();
  await expect(page.getByTestId("extraction-conflicts")).toContainText("rental type");
  await page.getByTestId("apply-extraction").click();
  await expect(page.locator("#rental_type")).toHaveValue("UNSPECIFIED");
  await expect(page.locator("#rent")).toHaveValue("1150");
});

test("demo report shows guidance, provenance and the real execution trace", async ({ page }) => {
  await runDemo(page, /Overseas 'owner'/);
  await expect(page.getByTestId("guidance")).toContainText("Federal Trade Commission");
  await expect(page.getByTestId("provenance")).toContainText("demo data");
  await page.getByTestId("trace").locator("summary").click();
  await expect(page.getByTestId("trace")).toContainText("assess_risk");
  await expect(page.getByTestId("explanation-source")).toContainText("standard text");
});

test("AI consent defaults to off and is sent only when the user opts in", async ({ page }) => {
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Check a listing/ }).click();
  await expect(page.getByTestId("ai-consent-box")).toContainText("Cloudflare Workers AI");
  await page.getByLabel("Messages from the landlord").fill("Landlord: Tours are on Saturday and we sign the lease at the office.");
  await page.getByRole("checkbox", { name: /limited preview/ }).check();
  let req = page.waitForRequest((r) => r.url().endsWith("/api/v1/analyses"));
  await page.getByTestId("run-listing").click();
  expect((await req).postDataJSON().listing.consent_external_ai).toBe(false);
  await expect(page.getByTestId("report")).toBeVisible();
  await page.getByTestId("ai-consent").check();
  req = page.waitForRequest((r) => r.url().endsWith("/api/v1/analyses"));
  await page.getByTestId("run-listing").click();
  expect((await req).postDataJSON().listing.consent_external_ai).toBe(true);
});
