// Writes out/_headers for Cloudflare Pages (developers.cloudflare.com/pages/configuration/headers/, verified
// 2026-12-10). The API origin is taken from NEXT_PUBLIC_API_BASE_URL so connect-src is exact. Next static export
// uses inline bootstrap scripts, hence 'unsafe-inline' for script-src; Turnstile needs challenges.cloudflare.com.
import { writeFileSync } from "node:fs";

const api = new URL(process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000").origin;
const csp = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline' https://challenges.cloudflare.com",
  "frame-src https://challenges.cloudflare.com",
  `connect-src 'self' ${api}`,
  "img-src 'self' data: blob:",
  "style-src 'self' 'unsafe-inline'",
  "font-src 'self' data:",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");
writeFileSync(
  "out/_headers",
  `/*\n  Content-Security-Policy: ${csp}\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n` +
    `  Permissions-Policy: camera=(), microphone=(), geolocation=()\n  X-Frame-Options: DENY\n`,
);
console.log(`wrote out/_headers (connect-src ${api})`);
