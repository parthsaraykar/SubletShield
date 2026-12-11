/**
 * Access-controlled AI beta (production sprint P-4). When the build sets NEXT_PUBLIC_AI_BETA=1, AI features need a
 * beta access code from the project owner. The code is kept for this browser tab only (sessionStorage) and sent as
 * the X-Beta-Access header; the server compares its SHA-256 digest in constant time. Requests without AI consent
 * never need it.
 */
export const AI_BETA = process.env.NEXT_PUBLIC_AI_BETA === "1";
const KEY = "subletshield.beta-access";

export function getBetaCode(): string {
  if (typeof window === "undefined") return "";
  try {
    return window.sessionStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

export function setBetaCode(code: string): void {
  try {
    if (code.trim()) window.sessionStorage.setItem(KEY, code.trim());
    else window.sessionStorage.removeItem(KEY);
  } catch {
    /* storage unavailable: the field still works for this render */
  }
}
