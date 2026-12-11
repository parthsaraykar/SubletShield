"use client";

import { useState } from "react";
import { ApiError, api, reportContext, type AnalysisReport, type AssistantAnswer } from "@/lib/api";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { BetaCodeField } from "@/components/site/beta-code-field";
import { useHumanCheck } from "@/lib/turnstile";

const GENERAL_EXAMPLES = [
  "Is it normal to pay a deposit before viewing an apartment?",
  "What should I ask before signing a sublease?",
  "How can I independently verify who owns a property?",
  "Can a broker charge me a fee in Boston?",
];
const REPORT_EXAMPLES = [
  "What does the warning in my report mean?",
  "Why does the landlord name differ from public records?",
  "Is the advertised rent unusually low?",
];

const MODE_LABEL: Record<AssistantAnswer["answer_mode"], string> = {
  GENERATED_GROUNDED: "AI answer from cited sources",
  EXCERPTS_ONLY: "Source excerpts (no AI answer)",
  OUT_OF_SCOPE: "Outside scope",
  NEEDS_REPORT: "Needs a report",
};
const AGENT_LABEL: Record<string, string> = {
  supervisor: "Supervisor agent",
  retriever: "Guidance retrieval",
  rental_guidance: "Rental guidance agent",
  claim_extraction: "Claim extraction",
  fact_check: "Fact check (rules)",
  safety_check: "Safety check (rules)",
  verification: "Verification agent",
  decision: "Validation decision",
  revision: "Revision agent",
};

export function AssistantPanel({ report }: { report?: AnalysisReport }) {
  const [question, setQuestion] = useState("");
  const [consent, setConsent] = useState(false);
  const { enabled: humanOn, attach: humanAttach, ready: humanReady, failed: humanFailed, consume: humanConsume } =
    useHumanCheck(consent);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null);
  const examples = report ? [...REPORT_EXAMPLES, ...GENERAL_EXAMPLES.slice(0, 2)] : GENERAL_EXAMPLES;

  async function ask(q: string) {
    if (q.trim().length < 3) return;
    if (consent && !humanReady) {
      setError("Please complete the verification check first, or untick AI consent.");
      return;
    }
    setBusy(true);
    setError(null);
    setAnswer(null);
    try {
      setAnswer(
        await api.ask({
          question: q.trim(),
          consent_external_ai: consent,
          report_context: report ? reportContext(report) : null,
        }, consent ? humanConsume() : undefined),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The assistant is unavailable right now.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card data-testid="assistant" className="print:hidden">
      <CardHeader>
        <CardTitle>{report ? "Ask about this report" : "Ask a rental-safety question"}</CardTitle>
        <CardDescription>
          Answers come only from authoritative sources (FTC, City of Boston) and are cited. General guidance is not
          evidence about a specific landlord, and it never changes a report&apos;s verdict.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap gap-2">
          {examples.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => {
                setQuestion(q);
                void ask(q);
              }}
              disabled={busy}
              className="rounded-full border bg-white px-3 py-1 text-left text-xs text-muted-foreground hover:border-primary hover:text-foreground disabled:opacity-50"
            >
              {q}
            </button>
          ))}
        </div>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void ask(question);
          }}
        >
          <label htmlFor="assistant-q" className="sr-only">
            Your question
          </label>
          <Textarea
            id="assistant-q"
            data-testid="assistant-question"
            value={question}
            maxLength={800}
            rows={2}
            placeholder="e.g. The landlord says they are abroad and will mail the keys — what should I do?"
            onChange={(e) => setQuestion(e.target.value)}
          />
          <label className="flex items-start gap-2 text-xs text-muted-foreground">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              data-testid="assistant-consent"
            />
            <span>
              Send my question (with phone numbers, emails and similar details removed) to Cloudflare Workers AI for an
              AI-written answer. Without this, you get the relevant source excerpts only. Nothing is stored.
            </span>
          </label>
          {consent && <BetaCodeField testId="beta-code-assistant" />}
          {humanOn && <div ref={humanAttach} data-testid="human-check-assistant" />}
          {humanFailed && <p className="text-xs text-red-700">The verification check could not load. Untick AI consent or try again later.</p>}
          <Button type="submit" disabled={busy || question.trim().length < 3} data-testid="assistant-ask">
            {busy ? "Checking every statement against the sources…" : "Ask"}
          </Button>
        </form>

        {error && (
          <Alert variant="destructive">
            <AlertTitle>Could not answer</AlertTitle>
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        {answer && (
          <div className="space-y-3 rounded-lg border bg-white p-4 text-sm" data-testid="assistant-answer">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline" data-testid="assistant-mode">
                {MODE_LABEL[answer.answer_mode]}
              </Badge>
              {answer.validation.status === "VERIFIED" && (
                <Badge variant="outline" data-testid="assistant-verified">
                  Checked: {answer.validation.claims_verified}/{answer.validation.claims_material} statements supported
                </Badge>
              )}
              {answer.scope !== "NONE" && (
                <Badge variant="secondary">
                  {answer.scope === "ABOUT_YOUR_REPORT" ? "About your report" : "General guidance"}
                </Badge>
              )}
            </div>
            <p className="whitespace-pre-line leading-relaxed">{answer.answer}</p>
            {answer.follow_up_questions.length > 0 && (
              <div>
                <p className="font-medium">Questions you could ask or check</p>
                <ul className="list-disc pl-5 text-muted-foreground">
                  {answer.follow_up_questions.map((q, i) => (
                    <li key={i}>{q}</li>
                  ))}
                </ul>
              </div>
            )}
            {answer.citations.length > 0 && (
              <ol className="space-y-2" data-testid="assistant-citations">
                {answer.citations.map((c) => (
                  <li key={c.n} className="rounded-md bg-muted/50 p-2">
                    <p className="font-medium">
                      [{c.n}]{" "}
                      {c.url.startsWith("https://") ? (
                        <a href={c.url} target="_blank" rel="noopener noreferrer" className="underline">
                          {c.title}
                        </a>
                      ) : (
                        <span>{c.title}</span>
                      )}{" "}
                      <span className="text-muted-foreground">— {c.publisher}</span>
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">{c.excerpt}</p>
                  </li>
                ))}
              </ol>
            )}
            <p className="text-xs text-muted-foreground">{answer.disclaimer}</p>
            {answer.limitations.length > 0 && (
              <ul className="list-disc pl-5 text-xs text-muted-foreground">
                {answer.limitations.map((l, i) => (
                  <li key={i}>{l}</li>
                ))}
              </ul>
            )}
            <details className="text-xs" data-testid="assistant-trace">
              <summary className="cursor-pointer text-muted-foreground">How this answer was produced</summary>
              <ol className="mt-1 list-decimal space-y-0.5 pl-5">
                {answer.agents_trace.map((s, i) => (
                  <li key={i}>
                    <span className="font-medium">{AGENT_LABEL[s.agent] ?? s.agent}</span>
                    {s.model ? ` (${s.model})` : ""} — {s.action}: {s.status.toLowerCase()} ({s.duration_ms} ms)
                    {s.detail ? ` — ${s.detail}` : ""}
                  </li>
                ))}
              </ol>
            </details>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
