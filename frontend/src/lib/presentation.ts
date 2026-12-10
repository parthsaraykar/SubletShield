import type { CheckStatus, RiskVerdict } from "./api";

/** Status presentation. Colour is never the only signal: every status also has a text label and icon. */
export const STATUS: Record<CheckStatus, { label: string; icon: string; className: string }> = {
  PASSED: { label: "Passed", icon: "✓", className: "bg-emerald-50 text-emerald-800 border-emerald-200" },
  WARNING: { label: "Warning", icon: "!", className: "bg-amber-50 text-amber-900 border-amber-300" },
  HIGH_RISK: { label: "High risk", icon: "✕", className: "bg-red-50 text-red-800 border-red-300" },
  UNKNOWN: { label: "Not verified", icon: "?", className: "bg-slate-100 text-slate-700 border-slate-300" },
  NOT_APPLICABLE: {
    label: "Not applicable",
    icon: "–",
    className: "bg-white text-slate-500 border-slate-200 border-dashed",
  },
};

export const VERDICT: Record<RiskVerdict, { label: string; className: string; icon: string }> = {
  CHECKS_PASSED: {
    label: "Checks passed",
    icon: "✓",
    className: "bg-emerald-50 border-emerald-300 text-emerald-950",
  },
  CAUTION: { label: "Caution", icon: "!", className: "bg-amber-50 border-amber-300 text-amber-950" },
  LIKELY_SCAM: { label: "Likely scam", icon: "✕", className: "bg-red-50 border-red-300 text-red-950" },
};

export const humanize = (s: string) => s.toLowerCase().replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
