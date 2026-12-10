import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests against the REAL stack:
 *   - FastAPI backend (uvicorn) on :8765
 *   - the static export in out/ served by a plain static HTTP server on :3100 (no Next.js server involved)
 * The frontend is rebuilt with NEXT_PUBLIC_API_BASE_URL pointing at the test backend.
 */
const API = "http://127.0.0.1:8765";
const WEB = "http://127.0.0.1:3100";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: { baseURL: WEB, trace: "retain-on-failure" },
  projects: [
    { name: "desktop-chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile-chromium", use: { ...devices["Pixel 7"] }, grep: /@mobile/ },
  ],
  webServer: [
    {
      command: "uv run uvicorn app.main:app --host 127.0.0.1 --port 8765",
      cwd: "../backend",
      url: `${API}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        SUBLETSHIELD_CORS_ORIGINS: WEB,
        SUBLETSHIELD_RATE_LIMIT_PER_MINUTE: "200",
        SUBLETSHIELD_ENGINE_TIMEOUT_S: "2",
        // Deterministic browser tests: no live network sources (real Boston data is covered by backend INT tests)
        SUBLETSHIELD_BOSTON_DATA_ENABLED: "false",
        SUBLETSHIELD_IGNORE_DOTENV: "1", // never use real hosted credentials in deterministic browser tests
      },
    },
    {
      command: "npx next build && npx serve out -l 3100 --no-clipboard",
      url: WEB,
      reuseExistingServer: false,
      timeout: 240_000,
      env: { NEXT_PUBLIC_API_BASE_URL: API, NEXT_TELEMETRY_DISABLED: "1" },
    },
  ],
});
