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
    <div className="mt-2 text-sm" data-testid={testId}>
      <label htmlFor={id} className="font-medium">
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
        className="mt-1 block h-9 w-full max-w-xs rounded-md border bg-background px-2"
        aria-describedby={`${id}-hint`}
      />
      <p id={`${id}-hint`} className="mt-1 text-xs text-muted-foreground">
        Without a code, untick AI to run the rule-based checks, which are available to everyone.
      </p>
    </div>
  );
}
