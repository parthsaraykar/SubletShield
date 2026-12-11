"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, api, type AnalysisReport, type DemoScenarioInfo, type ListingInput, type ReadyResponse } from "@/lib/api";
import { ListingForm } from "@/components/analyze/listing-form";
import { ReportView } from "@/components/report/report-view";
import { AssistantPanel } from "@/components/assistant/assistant-panel";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { cn } from "@/lib/utils";

type Mode = "listing" | "demo";
const TABS: [Mode, string][] = [["listing", "Check a listing"], ["demo", "Try an example"]];

function Availability({ ready }: { ready: ReadyResponse | null }) {
  if (!ready) return null;
  const p = ready.providers;
  const row = (label: string, v: string | undefined) => (
    <li className="flex flex-col gap-0.5 sm:flex-row sm:gap-2"><span className="font-semibold text-ink sm:w-64 sm:shrink-0">{label}</span><span className="text-ink-2">{v ?? "unknown"}</span></li>
  );
  return (
    <details className="glass rounded-2xl px-5 py-1" data-testid="availability">
      <summary className="flex min-h-12 items-center gap-2 py-2 text-[0.9375rem] font-semibold text-ink">
        <span className="size-2 rounded-full bg-passed" aria-hidden /> What this server can check right now
      </summary>
      <ul className="space-y-2 pb-4 text-[0.875rem]">
        {row("Boston property records", p.property_records)}
        {row("Rent benchmarks", p.rent_benchmarks)}
        {row("Photo reuse search", p.image_search)}
        {row("Conversation rules", p.conversation_analysis)}
        {row("AI (contextual analysis, screenshot reading)", p.ai_models)}
      </ul>
    </details>
  );
}

/** Honest loading state: the API returns one response (no stage stream), so no fake stages or percentages. */
function Loading() {
  const [s, setS] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setS((x) => x + 1), 1000);
    return () => clearInterval(t);
  }, []);
  return (
    <div role="status" aria-live="polite" className="glass-elevated enter rounded-3xl p-6 sm:p-8" data-testid="loading">
      <div className="flex items-baseline justify-between gap-3">
        <p className="t-section">Checking your listing…</p>
        <span className="tnum text-[0.875rem] text-ink-2" aria-hidden>{s}s</span>
      </div>
      <div className="indeterminate mt-4 h-1.5 rounded-full bg-jade/12" />
      <p className="t-support mt-4 max-w-2xl">
        Public records, the HUD benchmark and the conversation rules usually take a few seconds. With the AI check it can
        take up to a minute, and the first request after a quiet period may take about a minute while the server wakes up.
      </p>
    </div>
  );
}

export function AnalysisPanel() {
  const [mode, setMode] = useState<Mode>("listing");
  const [scenarios, setScenarios] = useState<DemoScenarioInfo[] | null>(null);
  const [scenarioError, setScenarioError] = useState<string | null>(null);
  const [ready, setReady] = useState<ReadyResponse | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [report, setReport] = useState<AnalysisReport | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  useEffect(() => {
    const wantsExample = new URLSearchParams(window.location.search).has("example"); // homepage "See an example"
    api.demoScenarios()
      .then((s) => { setScenarios(s); if (s.length) setSelected(s[0].id); if (wantsExample) setMode("demo"); })
      .catch((e: ApiError) => setScenarioError(e.message));
    api.ready().then(setReady).catch(() => setReady(null));
  }, []);

  async function run(body: { demo_scenario: string } | { listing: ListingInput }, humanToken?: string) {
    setLoading(true); setError(null); setReport(null);
    try {
      const r = await api.analyze(body, humanToken);
      setReport(r);
      setTimeout(() => {
        resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
        document.getElementById("verdict-h")?.focus({ preventScroll: true });
      }, 60);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError("Unexpected error.", "client_error", null));
    } finally {
      setLoading(false);
    }
  }

  function onTabKey(e: React.KeyboardEvent, i: number) {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const next = (i + (e.key === "ArrowRight" ? 1 : TABS.length - 1)) % TABS.length;
    setMode(TABS[next][0]);
    tabRefs.current[next]?.focus();
  }

  return (
    <div className="space-y-6">
      <div role="tablist" aria-label="What would you like to do?" className="glass inline-flex rounded-xl p-1">
        {TABS.map(([m, label], i) => (
          <button key={m} role="tab" type="button" id={`tab-${m}`} aria-selected={mode === m} aria-controls={`panel-${m}`}
            tabIndex={mode === m ? 0 : -1} ref={(el) => { tabRefs.current[i] = el; }}
            onClick={() => setMode(m)} onKeyDown={(e) => onTabKey(e, i)}
            className={cn("min-h-10 rounded-lg px-4 text-[0.9375rem] font-semibold transition-colors",
              mode === m ? "bg-jade text-white shadow-sm" : "text-ink-2 hover:bg-white/70 hover:text-ink")}>
            {label}
          </button>
        ))}
      </div>

      {mode === "demo" ? (
        <section role="tabpanel" id="panel-demo" aria-labelledby="tab-demo" className="glass-elevated rounded-3xl p-5 sm:p-7">
          <h2 className="t-section">Example scenarios</h2>
          <p className="t-support mt-1">Each example uses fictional, pre-built data to show how a report reads. Nothing real is checked.</p>
          {scenarioError && (
            <Alert variant="destructive" className="mt-4"><AlertTitle>Could not load the examples</AlertTitle><AlertDescription>{scenarioError}</AlertDescription></Alert>
          )}
          {scenarios === null && !scenarioError && <p className="t-support mt-4">Loading examples…</p>}
          <fieldset className="mt-4 grid gap-3 md:grid-cols-2">
            <legend className="sr-only">Choose an example</legend>
            {scenarios?.map((s) => (
              <label key={s.id} className={cn("flex min-h-20 cursor-pointer gap-3 rounded-2xl border bg-white/55 p-4 transition-colors",
                selected === s.id ? "border-jade-2 bg-white/90 ring-2 ring-sage/70" : "border-white/80 hover:bg-white/80")}>
                <input type="radio" name="scenario" value={s.id} checked={selected === s.id} onChange={() => setSelected(s.id)} className="mt-1 size-4 accent-jade" />
                <span><span className="block font-semibold text-ink">{s.title}</span><span className="t-support">{s.description}</span></span>
              </label>
            ))}
          </fieldset>
          <button type="button" className="btn-primary mt-5" onClick={() => void run({ demo_scenario: selected })} disabled={!selected || loading} data-testid="run-demo">
            {loading ? "Checking…" : "Run this example"}
          </button>
        </section>
      ) : (
        <div role="tabpanel" id="panel-listing" aria-labelledby="tab-listing" className="space-y-5">
          <Availability ready={ready} />
          <ListingForm loading={loading} onSubmit={(listing, token) => void run({ listing }, token)} />
        </div>
      )}

      {loading && <Loading />}
      {error && (
        <Alert variant="destructive" data-testid="error">
          <AlertTitle>The check could not be completed</AlertTitle>
          <AlertDescription>
            <p>{error.message}</p>
            {error.fields.length > 0 && (
              <ul className="mt-1 list-disc pl-5">{error.fields.map((f, i) => <li key={i}>{f.field || "request"}: {f.message}</li>)}</ul>
            )}
            <p className="mt-1 text-[0.8125rem]">Your entries are kept — fix anything above and try again.{error.requestId ? ` Reference: ${error.requestId}` : ""}</p>
          </AlertDescription>
        </Alert>
      )}
      <div ref={resultRef} className="scroll-mt-28 space-y-6">
        {report && <ReportView report={report} onAsk={() => {
          document.getElementById("assistant")?.scrollIntoView({ behavior: "smooth", block: "start" });
          setTimeout(() => document.getElementById("assistant-q")?.focus(), 400);
        }} />}
        {report && <AssistantPanel report={report} />}
      </div>
    </div>
  );
}
