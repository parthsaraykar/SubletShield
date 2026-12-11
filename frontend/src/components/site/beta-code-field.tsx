"use client";

import { useId, useState } from "react";

import { AI_BETA, getBetaCode, setBetaCode } from "@/lib/beta";

/** Shown next to an AI-consent checkbox while the AI beta is access-controlled. Functional only; no redesign. */
export function BetaCodeField({ testId }: { testId: string }) {
  const id = useId();
  // Rendered only after the user ticks AI consent (never in the prerendered HTML), so reading storage here is safe.
  const [code, setCode] = useState(getBetaCode);
  if (!AI_BETA) return null;
  return (
    <div className="mt-3 rounded-xl bg-white/60 p-3.5 text-[0.9375rem]" data-testid={testId}>
      <label htmlFor={id} className="font-semibold text-ink">
        Beta access code (AI features are in a private beta)
      </label>
      <input
        id={id}
        type="password"
        autoComplete="off"
        value={code}
        onChange={(e) => {
          setCode(e.target.value);
          setBetaCode(e.target.value);
        }}
        className="glass-inset mt-1.5 block h-11 w-full max-w-xs rounded-[10px] px-3 text-ink outline-none focus-visible:border-jade-2 focus-visible:ring-3 focus-visible:ring-sage/70"
        aria-describedby={`${id}-hint`}
      />
      <p id={`${id}-hint`} className="mt-1.5 text-[0.8125rem] text-ink-2">
        Without a code, untick AI to run the rule-based checks, which are available to everyone.
      </p>
    </div>
  );
}
