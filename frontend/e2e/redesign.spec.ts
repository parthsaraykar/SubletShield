import { expect, test, type Page } from "@playwright/test";

/** Pearl Glass redesign regressions (fixture demo data only; no AI inference). */

async function demoReport(page: Page, title: RegExp) {
  await page.goto("/analyze/");
  await page.getByRole("tab", { name: /Try an example/ }).click();
  await page.getByRole("radio", { name: title }).check();
  const resp = page.waitForResponse((r) => r.url().endsWith("/api/v1/analyses") && r.request().method() === "POST");
  await page.getByTestId("run-demo").click();
  const body = await (await resp).json();
  await expect(page.getByTestId("report")).toBeVisible();
  return body;
}

test("rent comparison shows the API's own numbers and ratio", async ({ page }) => {
  const body = await demoReport(page, /Overseas 'owner'/);
  const rent = body.checks.rent;
  const box = page.getByTestId("rent-comparison");
  await expect(box).toBeVisible();
  const usd = (n: number) => n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
  await expect(box).toContainText(usd(rent.advertised_rent_usd));
  await expect(box).toContainText(usd(rent.benchmark.monthly_rent_usd));
  const pct = Math.round((rent.ratio_to_benchmark ?? rent.advertised_rent_usd / rent.benchmark.monthly_rent_usd) * 100);
  await expect(box).toContainText(`Advertised rent is ${pct}% of the benchmark.`);
  await expect(box).toContainText("not an exact asking price");
});

test("rent comparison is not drawn when rent could not be compared", async ({ page }) => {
  const body = await demoReport(page, /Summer room sublet/);
  if (!["PASSED", "WARNING", "HIGH_RISK"].includes(body.checks.rent.status) || !body.checks.rent.benchmark) {
    await expect(page.getByTestId("rent-comparison")).toHaveCount(0);
  }
});

test("verdict header uses the backend verdict and the page keeps a single h1", async ({ page }) => {
  const body = await demoReport(page, /Overseas 'owner'/);
  await expect(page.getByTestId("verdict-label")).toContainText("Likely scam");
  await expect(page.getByTestId("verdict-headline")).toHaveText(body.headline);
  await expect(page.locator("h1")).toHaveCount(1);
  await expect(page.getByTestId("verdict")).not.toContainText(/\d+\s?% (chance|probability)/i);
});

test("finishing a check moves focus to the verdict heading", async ({ page }) => {
  await demoReport(page, /Overseas 'owner'/);
  await expect(page.locator("#verdict-h")).toBeFocused();
});

test("example tabs are keyboard operable", async ({ page }) => {
  await page.goto("/analyze/");
  const listing = page.getByRole("tab", { name: /Check a listing/ });
  await listing.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: /Try an example/ })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tabpanel")).toBeVisible();
});

test("reduced motion stops the ambient animation", async ({ browser }) => {
  const ctx = await browser.newContext({ reducedMotion: "reduce" });
  const page = await ctx.newPage();
  await page.goto("/");
  const anim = await page.locator(".ambient__blob").first().evaluate((el) => getComputedStyle(el).animationName);
  expect(anim).toBe("none");
  await ctx.close();
});

for (const width of [320, 375, 390, 768, 1024, 1440]) {
  test(`no horizontal overflow at ${width}px (home, workspace, report)`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width, height: 900 } });
    const page = await ctx.newPage();
    const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await page.goto("/");
    expect(await overflow()).toBeLessThanOrEqual(0);
    await page.goto("/analyze/");
    expect(await overflow()).toBeLessThanOrEqual(0);
    await demoReport(page, /Overseas 'owner'/);
    await page.getByTestId("check-CONVERSATION").locator("summary").click();
    expect(await overflow()).toBeLessThanOrEqual(0);
    await ctx.close();
  });
}

test("mobile menu is an accessible disclosure", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 375, height: 800 } });
  const page = await ctx.newPage();
  await page.goto("/");
  const btn = page.getByRole("button", { name: /Open menu/ });
  await expect(btn).toHaveAttribute("aria-expanded", "false");
  await btn.click();
  await expect(page.getByRole("button", { name: /Close menu/ })).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#mobile-nav").getByRole("link", { name: "Ask SubletShield" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("#mobile-nav")).toHaveCount(0);
  await ctx.close();
});

test.describe("automated WCAG 2.2 AA scan (axe-core)", () => {
  for (const [name, path] of [["home", "/"], ["workspace", "/analyze/"], ["ask", "/ask/"]] as const) {
    test(`no serious or critical violations: ${name}`, async ({ page }) => {
      const { default: AxeBuilder } = await import("@axe-core/playwright");
      await page.goto(path);
      const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
      const bad = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(bad.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`)).toEqual([]);
    });
  }
  test("no serious or critical violations: report (demo)", async ({ page }) => {
    const { default: AxeBuilder } = await import("@axe-core/playwright");
    await demoReport(page, /Overseas 'owner'/);
    await page.getByTestId("check-CONVERSATION").locator("summary").click();
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    const bad = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    expect(bad.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`)).toEqual([]);
  });
});
