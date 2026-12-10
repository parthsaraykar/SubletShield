"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, api, type AnalysisReport, type DemoScenarioInfo, type ListingInput, type ReadyResponse } from "@/lib/api";
import { ListingForm } from "@/components/analyze/listing-form";
import { ReportView } from "@/components/report/report-view";
import { AssistantPanel } from "@/components/assistant/assistant-panel";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type Mode = "demo" | "listing";

function Availability({ ready }: { ready: ReadyResponse | null }) {
  if (!ready) return null;
  const p = ready.providers;
  const row = (label: string, v: string | undefined) => (
    <li><span className="font-medium">{label}:</span> {v ?? "unknown"}</li>
  );
  return (
    <details className="rounded-lg border bg-white px-4 py-3 text-sm" data-testid="availability">
      <summary className="cursor-pointer font-medium">What this server can check right now</summary>
      <ul className="mt-2 space-y-1 text-muted-foreground">
        {row("Boston property records", p.property_records)}
        {row("Rent benchmarks", p.rent_benchmarks)}
        {row("Photo reuse search", p.image_search)}
        {row("Conversation rules", p.conversation_analysis)}
        {row("AI (contextual analysis, screenshot reading)", p.ai_models)}
      </ul>
    </details>
  );
}

export function AnalysisPanel() {
  const [mode, setMode] = useState<Mode>("demo");
  const [scenarios, setScenarios] = useState<DemoScenarioInfo[] | null>(null);
  const [scenarioError, setScenarioError] = useState<string | null>(null);
  const [ready, setReady] = useState<ReadyResponse | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [report, setReport] = useState<AnalysisReport | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.demoScenarios()
      .then((s) => { setScenarios(s); if (s.length) setSelected(s[0].id); })
      .catch((e: ApiError) => setScenarioError(e.message));
    api.ready().then(setReady).catch(() => setReady(null));
  }, []);

  async function run(body: { demo_scenario: string } | { listing: ListingInput }, humanToken?: string) {
    setLoading(true); setError(null); setReport(null);
    try {
      const r = await api.analyze(body, humanToken);
      setReport(r);
      setTimeout(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError("Unexpected error.", "client_error", null));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-8">
      <div role="tablist" aria-label="Analysis type" className="inline-flex rounded-lg border bg-white p-1">
        {([["demo", "Try a demo scenario"], ["listing", "Check a listing"]] as const).map(([m, label]) => (
          <button key={m} role="tab" type="button" aria-selected={mode === m} onClick={() => setMode(m)}
            className={cn("rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
              mode === m ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground")}>
            {label}
          </button>
        ))}
      </div>

      {mode === "demo" ? (
        <Card>
          <CardHeader>
            <CardTitle>Demonstration scenarios</CardTitle>
            <CardDescription>Each scenario uses fictional, pre-built data to show how a report works. Nothing real is checked.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {scenarioError && (
              <Alert variant="destructive"><AlertTitle>Could not load demo scenarios</AlertTitle><AlertDescription>{scenarioError}</AlertDescription></Alert>
            )}
            {scenarios === null && !scenarioError && <p className="text-sm text-muted-foreground">Loading scenarios…</p>}
            <fieldset className="space-y-2">
              <legend className="sr-only">Choose a scenario</legend>
              {scenarios?.map((s) => (
                <label key={s.id} className={cn("flex cursor-pointer gap-3 rounded-lg border bg-white p-3 text-sm",
                  selected === s.id && "border-primary ring-2 ring-primary/20")}>
                  <input type="radio" name="scenario" value={s.id} checked={selected === s.id} onChange={() => setSelected(s.id)} className="mt-1" />
                  <span><span className="block font-medium">{s.title}</span><span className="text-muted-foreground">{s.description}</span></span>
                </label>
              ))}
            </fieldset>
            <Button onClick={() => void run({ demo_scenario: selected })} disabled={!selected || loading} data-testid="run-demo">
              {loading ? "Analyzing…" : "Run demo analysis"}
            </Button>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Check a listing</CardTitle>
            <CardDescription>
              Real checks on your input: City of Boston property and housing-condition records, HUD FY2027 rent
              benchmarks, conversation warning-sign rules and — only if you consent — AI reading of screenshots and
              messages. Photo reverse-search is not available. Anything that cannot be checked is shown as
              “Not verified”, never as passed.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Availability ready={ready} />
            <ListingForm loading={loading} onSubmit={(listing, token) => void run({ listing }, token)} />
          </CardContent>
        </Card>
      )}

      {loading && (
        <p role="status" className="text-sm text-muted-foreground" data-testid="loading">
          Analyzing… (the first request after a quiet period can take up to a minute while the server wakes up)
        </p>
      )}
      {error && (
        <Alert variant="destructive" data-testid="error">
          <AlertTitle>Analysis failed</AlertTitle>
          <AlertDescription>
            <p>{error.message}</p>
            {error.fields.length > 0 && (
              <ul className="mt-1 list-disc pl-5">{error.fields.map((f, i) => <li key={i}>{f.field || "request"}: {f.message}</li>)}</ul>
            )}
            {error.requestId && <p className="mt-1 text-xs">Reference: {error.requestId}</p>}
          </AlertDescription>
        </Alert>
      )}
      <div ref={resultRef} className="space-y-8">
        {report && <ReportView report={report} />}
        {report && <AssistantPanel report={report} />}
      </div>
    </div>
  );
}
