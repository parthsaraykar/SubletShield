import { defineConfig, devices } from "@playwright/test";

/**
 * MANUAL check of the optional Turnstile gate with Cloudflare's documented TEST keys (no AI, no inference quota):
 * site key 1x00000000000000000000AA (always passes); backend secret chosen by TURNSTILE_TEST_SECRET:
 *   1x0000000000000000000000000000000AA (always passes) | 2x0000000000000000000000000000000AA (always fails).
 * Needs network access to challenges.cloudflare.com.  npx playwright test -c playwright.turnstile.config.ts
 */
const API = "http://127.0.0.1:8781";
const WEB = "http://127.0.0.1:3181";
const SECRET = process.env.TURNSTILE_TEST_SECRET ?? "1x0000000000000000000000000000000AA";

export default defineConfig({
  testDir: "./e2e-turnstile",
  workers: 1,
  timeout: 120_000,
  reporter: [["list"]],
  use: { baseURL: WEB, ...devices["Desktop Chrome"] },
  webServer: [
    {
      command: "uv run uvicorn app.main:app --host 127.0.0.1 --port 8781",
      cwd: "../backend",
      url: `${API}/health`,
      reuseExistingServer: false,
      env: {
        SUBLETSHIELD_IGNORE_DOTENV: "1",
        SUBLETSHIELD_CORS_ORIGINS: WEB,
        SUBLETSHIELD_BOSTON_DATA_ENABLED: "false",
        SUBLETSHIELD_TURNSTILE_SECRET_KEY: SECRET,
      },
    },
    {
      command: "npx next build && npx serve out -l 3181 --no-clipboard",
      url: WEB,
      reuseExistingServer: false,
      timeout: 240_000,
      env: {
        NEXT_PUBLIC_API_BASE_URL: API,
        NEXT_PUBLIC_TURNSTILE_SITE_KEY: "1x00000000000000000000AA",
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  ],
});
