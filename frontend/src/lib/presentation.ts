import type { CheckStatus, RiskVerdict } from "./api";

/** Status presentation. Colour is never the only signal: every status has a text label and an icon shape. */
export const STATUS: Record<CheckStatus, { label: string; icon: StatusIconName; className: string }> = {
  PASSED: { label: "Passed", icon: "check", className: "tint-passed" },
  WARNING: { label: "Warning", icon: "alert", className: "tint-caution" },
  HIGH_RISK: { label: "High risk", icon: "stop", className: "tint-risk" },
  UNKNOWN: { label: "Not verified", icon: "question", className: "tint-unknown" },
  NOT_APPLICABLE: { label: "Not applicable", icon: "dash", className: "tint-na" },
};

/** Human verdict labels. Only the backend's verdict is ever shown; these are wordings, not new verdicts. */
export const VERDICT: Record<RiskVerdict, { label: string; icon: StatusIconName; className: string; tone: string }> = {
  CHECKS_PASSED: { label: "Checks passed", icon: "check", className: "tint-passed", tone: "passed" },
  CAUTION: { label: "Proceed with caution", icon: "alert", className: "tint-caution", tone: "caution" },
  LIKELY_SCAM: { label: "Likely scam", icon: "stop", className: "tint-risk", tone: "risk" },
};

export type StatusIconName = "check" | "alert" | "stop" | "question" | "dash";

export const humanize = (s: string) => s.toLowerCase().replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

/** First sentence of a backend string (keeps qualifiers that sit inside it). */
export function firstSentence(s: string): string {
  const m = s.match(/^(.+?[.!?])(\s|$)/);
  return (m ? m[1] : s).trim();
}

export const usd = (n: number) =>
  n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
