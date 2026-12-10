import { defineConfig, devices } from "@playwright/test";

/**
 * MANUAL real-infrastructure demo run (NOT part of CI / the deterministic suite):
 *   backend uses backend/.env (hosted Supabase runtime role, Cloudflare Workers AI, live Boston records) with AI
 *   enabled; consumes real free-tier neurons (~150 per run). Captures screenshots to ../docs/screenshots/real/.
 *   npx playwright test -c playwright.real.config.ts
 */
const API = "http://127.0.0.1:8780";
const WEB = "http://127.0.0.1:3180";

export default defineConfig({
  testDir: "./e2e-real",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 180_000,
  reporter: [["list"]],
  use: { baseURL: WEB },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] }, grep: /@mobile/ },
  ],
  webServer: [
    {
      command: "uv run uvicorn app.main:app --host 127.0.0.1 --port 8780",
      cwd: "../backend",
      url: `${API}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: { SUBLETSHIELD_CORS_ORIGINS: WEB, SUBLETSHIELD_AI_ENABLED: "true" },
    },
    {
      command: "npx next build && npx serve out -l 3180 --no-clipboard",
      url: WEB,
      reuseExistingServer: false,
      timeout: 240_000,
      env: { NEXT_PUBLIC_API_BASE_URL: API, NEXT_TELEMETRY_DISABLED: "1" },
    },
  ],
});
