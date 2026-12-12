"use client";

import { useState } from "react";
import { ApiError, api, reportContext, type AnalysisReport, type AssistantAnswer } from "@/lib/api";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Textarea } from "@/components/ui/textarea";
import { BetaCodeField } from "@/components/site/beta-code-field";
import { StatusIcon } from "@/components/report/status-icon";
import { useHumanCheck } from "@/lib/turnstile";
import { cn } from "@/lib/utils";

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

/** What the user is looking at, derived only from the response's own fields. */
function describe(a: AssistantAnswer, consented: boolean): { label: string; note?: string; tone: "checked" | "sources" | "muted" } {
  if (a.answer_mode === "GENERATED_GROUNDED") {
    return { label: "Answer written from cited sources", tone: "checked" };
  }
  if (a.answer_mode === "OUT_OF_SCOPE") return { label: "Outside what SubletShield answers", tone: "muted" };
  if (a.answer_mode === "NEEDS_REPORT") return { label: "This needs a report", tone: "muted" };
  const unavailable = a.agents_trace.some((s) => /quota|unavailable|exhaust/i.test(`${s.status} ${s.detail ?? ""}`));
  if (!consented) return { label: "Source excerpts", note: "You did not request an AI answer, so these are the relevant passages.", tone: "sources" };
  if (unavailable) return { label: "Source excerpts", note: "AI is temporarily unavailable, so these are the relevant passages instead.", tone: "sources" };
  return { label: "Source excerpts", note: "An AI answer could not be fully supported by the sources, so it was not shown.", tone: "sources" };
}

export function AssistantPanel({ report }: { report?: AnalysisReport }) {
  const [question, setQuestion] = useState("");
  const [consent, setConsent] = useState(false);
  const { enabled: humanOn, attach: humanAttach, ready: humanReady, failed: humanFailed, consume: humanConsume } =
    useHumanCheck(consent);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answer, setAnswer] = useState<{ a: AssistantAnswer; q: string; consented: boolean } | null>(null);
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
      const a = await api.ask({
        question: q.trim(),
        consent_external_ai: consent,
        report_context: report ? reportContext(report) : null,
      }, consent ? humanConsume() : undefined);
      setAnswer({ a, q: q.trim(), consented: consent });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The assistant is unavailable right now.");
    } finally {
      setBusy(false);
    }
  }


  return (
    <section id="assistant" data-testid="assistant" className="glass-elevated scroll-mt-28 rounded-3xl p-5 print:hidden sm:p-7" aria-labelledby="assistant-h">
      <h2 id="assistant-h" className="t-section">{report ? "Ask about this report" : "What would you like to know?"}</h2>
      <p className="t-support mt-1 max-w-2xl">
        Answers come only from authoritative sources (FTC, City of Boston) and are cited. General guidance is not evidence
        about a specific landlord, and it never changes a report&apos;s verdict.
      </p>

      <div className="mt-4 flex flex-wrap gap-2" aria-label="Suggested questions">
        {examples.map((q) => (
          <button key={q} type="button" disabled={busy}
            onClick={() => { setQuestion(q); void ask(q); }}
            className="min-h-10 rounded-full border border-white/80 bg-white/55 px-3.5 py-1.5 text-left text-[0.875rem] text-ink transition-colors hover:bg-white/90 disabled:opacity-50">
            {q}
          </button>
        ))}
      </div>

      <form className="mt-4 space-y-3" onSubmit={(e) => { e.preventDefault(); void ask(question); }}>
        <label htmlFor="assistant-q" className="sr-only">Your question</label>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <Textarea id="assistant-q" data-testid="assistant-question" value={question} maxLength={800} rows={2}
            className="min-h-14 flex-1"
            placeholder="e.g. The landlord says they are abroad and will mail the keys — what should I do?"
            onChange={(e) => setQuestion(e.target.value)} />
          <button type="submit" className="btn-primary shrink-0 sm:min-w-28" disabled={busy || question.trim().length < 3} data-testid="assistant-ask">
            {busy ? "Checking…" : "Ask"}
          </button>
        </div>
        <label className="flex items-start gap-3 text-[0.875rem] text-ink-2">
          <input type="checkbox" className="mt-0.5 size-4 accent-jade" checked={consent} onChange={(e) => setConsent(e.target.checked)}
            data-testid="assistant-consent" />
          <span>
            Send my question (with phone numbers, emails and similar details removed) to Cloudflare Workers AI for an
            AI-written answer. Without this, you get the relevant source excerpts only. Nothing is stored.
          </span>
        </label>
        {consent && <BetaCodeField testId="beta-code-assistant" />}
        {humanOn && <div ref={humanAttach} data-testid="human-check-assistant" />}
        {humanFailed && <p role="alert" className="text-[0.875rem] text-risk">The verification check could not load. Untick AI consent or try again later.</p>}
      </form>

      {busy && (
        <div role="status" className="mt-5 rounded-2xl bg-white/55 p-4">
          <p className="text-[0.9375rem] font-semibold text-ink">{consent ? "Writing an answer and checking every statement against the sources…" : "Finding the relevant sources…"}</p>
          <div className="indeterminate mt-3 h-1.5 rounded-full bg-jade/12" />
        </div>
      )}

      {error && (
        <Alert variant="destructive" className="mt-5"><AlertTitle>Could not answer</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>
      )}

      {answer && <AnswerView a={answer.a} q={answer.q} consented={answer.consented} />}
    </section>
  );
}

/** One assistant answer, rendered only from the response's own fields (also used by the labelled /replay page). */
export function AnswerView({ a, q, consented }: { a: AssistantAnswer; q: string; consented: boolean }) {
  const d = describe(a, consented);
  const answer = { a, q };
  return (
    <article className="glass-data enter mt-5 space-y-4 rounded-2xl p-5 sm:p-6" data-testid="assistant-answer" aria-live="polite">
      <p className="text-[0.875rem] text-ink-2"><span className="font-semibold text-ink">You asked:</span> {answer.q}</p>
      <div className="flex flex-wrap items-center gap-2">
        <span data-testid="assistant-mode" className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[0.8125rem] font-semibold",
          d.tone === "checked" ? "tint-passed" : d.tone === "sources" ? "tint-unknown" : "tint-na")}>
          <StatusIcon name={d.tone === "checked" ? "check" : d.tone === "sources" ? "question" : "dash"} size={14} />
          {d.label}
        </span>
        {answer.a.validation.status === "VERIFIED" && (
          <span data-testid="assistant-verified" className="tnum text-[0.8125rem] text-ink-2">
            {answer.a.validation.claims_verified} of {answer.a.validation.claims_material} statements supported by the cited sources
          </span>
        )}
        {answer.a.scope !== "NONE" && (
          <span className="text-[0.8125rem] text-ink-2">· {answer.a.scope === "ABOUT_YOUR_REPORT" ? "About your report" : "General guidance"}</span>
        )}
      </div>
      {d.note && <p className="text-[0.9375rem] text-ink-2">{d.note}</p>}
      <p className="whitespace-pre-line text-[1rem] leading-relaxed text-ink">{answer.a.answer}</p>
      {answer.a.follow_up_questions.length > 0 && (
        <div>
          <p className="font-semibold text-ink">Questions you could ask or check</p>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-ink">{answer.a.follow_up_questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
        </div>
      )}
      {answer.a.citations.length > 0 && (
        <div>
          <p className="font-semibold text-ink">Sources</p>
          <ol className="mt-2 space-y-2" data-testid="assistant-citations">
            {answer.a.citations.map((c) => (
              <li key={c.n} className="rounded-xl border border-ink/8 bg-white/80 p-3.5">
                <p className="text-[0.9375rem] font-semibold text-ink">
                  <span className="tnum mr-1.5 text-jade">[{c.n}]</span>
                  {c.url.startsWith("https://") ? (
                    <a href={c.url} target="_blank" rel="noopener noreferrer" className="underline decoration-jade/30 hover:decoration-jade">
                      {c.title}<span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  ) : <span>{c.title}</span>}{" "}
                  <span className="font-normal text-ink-2">— {c.publisher}</span>
                </p>
                <p className="mt-1 break-words text-[0.875rem] leading-relaxed text-ink-2">{c.excerpt.replace(/(^|\s)#{1,6}\s/g, "$1")}</p>
              </li>
            ))}
          </ol>
        </div>
      )}
      <p className="text-[0.8125rem] text-ink-2">{answer.a.disclaimer}</p>
      {answer.a.limitations.length > 0 && (
        <ul className="list-disc pl-5 text-[0.8125rem] text-ink-2">{answer.a.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
      )}
      <details className="border-t border-ink/8 pt-2 text-[0.8125rem]" data-testid="assistant-trace">
        <summary className="flex min-h-10 items-center font-semibold text-ink-2">How this answer was produced</summary>
        <ol className="mt-1 list-decimal space-y-0.5 pl-5 text-ink-2">
          {answer.a.agents_trace.map((s, i) => (
            <li key={i}>
              <span className="font-semibold text-ink">{AGENT_LABEL[s.agent] ?? s.agent}</span>
              {s.model ? ` (${s.model})` : ""} — {s.action}: {s.status.toLowerCase()} ({s.duration_ms} ms)
              {s.detail ? ` — ${s.detail}` : ""}
            </li>
          ))}
        </ol>
      </details>
    </article>
  );
}
