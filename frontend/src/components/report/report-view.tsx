"use client";

import type { components } from "@/lib/api-types";
import type { AnalysisReport, Citation } from "@/lib/api";
import { STATUS, VERDICT, humanize } from "@/lib/presentation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type S = components["schemas"];
type AnyCheck = S["PropertyResult"] | S["LandlordResult"] | S["RentResult"] | S["ImageResult"] | S["ConversationResult"];

function StatusBadge({ status }: { status: AnyCheck["status"] }) {
  const s = STATUS[status];
  return (
    <span
      data-testid="status-badge"
      className={cn("inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold", s.className)}
    >
      <span aria-hidden>{s.icon}</span>
      {s.label}
    </span>
  );
}

function Section({ title, children, testId }: { title: string; children: React.ReactNode; testId?: string }) {
  return (
    <section className="space-y-3" data-testid={testId}>
      <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
      {children}
    </section>
  );
}

function CheckCard({ check, citations }: { check: AnyCheck; citations: Map<string, Citation> }) {
  const housing = "housing_issues" in check ? check.housing_issues : [];
  const bench = "benchmark" in check ? check.benchmark : null;
  return (
    <Card data-testid={`check-${check.check}`} className="gap-3">
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div>
          <CardTitle className="text-base">{check.title}</CardTitle>
          {check.critical && <p className="mt-0.5 text-xs text-muted-foreground">Critical check</p>}
        </div>
        <StatusBadge status={check.status} />
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p>{check.summary}</p>
        {check.indicators.length > 0 && (
          <ul className="space-y-1.5" aria-label="Warning signs">
            {check.indicators.map((i) => (
              <li
                key={i.code}
                className={cn(
                  "rounded-md border px-3 py-2",
                  i.severity === "HIGH"
                    ? "border-red-200 bg-red-50/70"
                    : i.severity === "MODERATE"
                      ? "border-amber-200 bg-amber-50/60"
                      : "border-slate-200 bg-slate-50",
                )}
              >
                <span className="font-medium">{humanize(i.severity)} · </span>
                {i.description}
              </li>
            ))}
          </ul>
        )}
        {bench && (
          <p className="text-muted-foreground">
            Benchmark: ${bench.monthly_rent_usd.toLocaleString()} ({bench.statistic}, {bench.geography},{" "}
            {bench.benchmark_date}). Relevance: {humanize(bench.relevance)}.
          </p>
        )}
        {housing.length > 0 && (
          <div className="rounded-md border bg-muted/40 px-3 py-2">
            <p className="font-medium">Housing-condition records (not scam indicators)</p>
            <ul className="mt-1 list-disc pl-5">
              {housing.map((h, i) => (
                <li key={i}>
                  {h.date ? `${h.date}: ` : ""}
                  {h.category} — {h.description}
                  {h.status ? ` (${h.status})` : ""}
                </li>
              ))}
            </ul>
          </div>
        )}
        {"provenance" in check && check.provenance && (
          <p className="text-xs text-muted-foreground" data-testid="provenance">
            Source: {check.provenance.source_organization} · record {check.provenance.record_id ?? "—"} ·{" "}
            {check.match_level === "UNIT" ? "unit-level match" : "building-level match"} · {check.provenance.match_quality.toLowerCase().replaceAll("_", " ")}
            {" "}· retrieved {check.provenance.retrieved_at.slice(0, 10)}
            {check.provenance.is_fixture ? " · demo data" : ""}
          </p>
        )}
        {"user_reported_verification" in check && (check.user_reported_verification.owner_confirmed_independently || check.user_reported_verification.toured_in_person) && (
          <p className="rounded-md border border-dashed px-3 py-2 text-xs" data-testid="user-reported">
            <strong>You reported:</strong>{" "}
            {[check.user_reported_verification.owner_confirmed_independently && "confirming with the owner/manager yourself",
              check.user_reported_verification.toured_in_person && "touring in person"].filter(Boolean).join(" and ")}
            . SubletShield has not verified this.
          </p>
        )}
        {"turns" in check && check.turns.length > 0 && (
          <details className="rounded-md border px-3 py-2" data-testid="turns">
            <summary className="cursor-pointer font-medium">Messages as analysed ({check.turns.length})</summary>
            <ul className="mt-2 space-y-1.5">
              {check.turns.map((t) => (
                <li key={t.id} className="text-sm">
                  <span className={cn("mr-2 rounded px-1.5 py-0.5 text-xs font-semibold",
                    t.speaker === "LANDLORD" ? "bg-slate-800 text-white" : t.speaker === "STUDENT" ? "bg-sky-100 text-sky-900" : "bg-slate-200 text-slate-800")}>
                    {t.speaker === "STUDENT" ? "You" : t.speaker.toLowerCase()} · {t.attribution_confidence.toLowerCase()} confidence
                  </span>
                  {t.content}
                </li>
              ))}
            </ul>
            <p className="mt-1 text-xs text-muted-foreground">
              Rules: {check.rules_status.toLowerCase()} · contextual AI: {check.model_status.toLowerCase().replaceAll("_", " ")}
              {check.model_id ? ` (${check.model_id})` : ""}
            </p>
          </details>
        )}
        {check.missing_information.length > 0 && (
          <p className="text-muted-foreground">
            <span className="font-medium text-foreground">Missing: </span>
            {check.missing_information.join("; ")}
          </p>
        )}
        {check.evidence.length > 0 && (
          <details className="rounded-md border px-3 py-2">
            <summary className="cursor-pointer font-medium">Evidence ({check.evidence.length})</summary>
            <ul className="mt-2 space-y-2">
              {check.evidence.map((e) => {
                const c = e.citation_id ? citations.get(e.citation_id) : undefined;
                return (
                  <li key={e.id} className="text-sm">
                    <span className="mr-1 text-xs uppercase text-muted-foreground">
                      {humanize(e.stance)} · {humanize(e.relevance)} · {humanize(e.quality)}
                      {e.is_fixture ? " · demo data" : ""}
                    </span>
                    <br />
                    {e.summary}
                    {typeof e.data?.excerpt === "string" && (
                      <q className="mt-1 block text-muted-foreground italic">{e.data.excerpt}</q>
                    )}{" "}
                    <span className="text-muted-foreground">— {c?.url ? <a className="underline" href={c.url} target="_blank" rel="noreferrer noopener">{e.source_name}</a> : e.source_name}</span>
                  </li>
                );
              })}
            </ul>
          </details>
        )}
        {check.limitations.length > 0 && (
          <details className="text-muted-foreground">
            <summary className="cursor-pointer">Limitations of this check</summary>
            <ul className="mt-1 list-disc pl-5">
              {check.limitations.map((l, i) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
          </details>
        )}
      </CardContent>
    </Card>
  );
}

/** Who performs each LangGraph node. AI agents use models only with consent; everything else is deterministic. */
const ACTOR: Record<string, string> = {
  validate_submission: "deterministic",
  extract: "extraction",
  validate_extraction: "deterministic",
  plan_investigation: "orchestrator",
  check_property: "property tools",
  check_landlord: "property tools",
  check_rent: "property tools",
  check_image: "deterministic",
  check_conversation: "scam analysis agent",
  aggregate: "orchestrator",
  assess_risk: "risk rules",
  retrieve_guidance: "guidance retrieval",
  explain: "explanation",
  finalize: "orchestrator",
};

function download(report: AnalysisReport) {
  const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `subletshield-report-${report.mode === "FIXTURE" ? "DEMO-" : ""}${report.report_id.slice(0, 8)}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

export function ReportView({ report }: { report: AnalysisReport }) {
  const v = VERDICT[report.verdict];
  const citations = new Map(report.citations.map((c) => [c.id, c]));
  const checks: AnyCheck[] = [
    report.checks.property,
    report.checks.landlord,
    report.checks.rent,
    report.checks.image,
    report.checks.conversation,
  ];
  const comp = report.completeness;
  const pct = Math.round(comp.score * 100);

  return (
    <article className="space-y-8" data-testid="report" aria-live="polite">
      {report.mode === "FIXTURE" && (
        <div
          role="note"
          data-testid="demo-banner"
          className="rounded-lg border-2 border-dashed border-violet-400 bg-violet-50 px-4 py-3 text-sm text-violet-950"
        >
          <p className="font-semibold">DEMONSTRATION — fictional data</p>
          <p>{report.demonstration_notice}</p>
        </div>
      )}
      {report.mode === "LIVE" && (
        <div role="note" className="rounded-lg border bg-muted/50 px-4 py-3 text-sm" data-testid="preview-banner">
          <p className="font-semibold">
            {report.completeness.determined_checks < report.completeness.applicable_checks ? "Partial investigation" : "Live data"}
          </p>
          <p>
            This report used live sources where available. {report.completeness.unavailable_sources.length > 0 &&
              `Unavailable: ${report.completeness.unavailable_sources.map((x) => x.split(":")[0]).join(", ")}. `}
            Anything that could not be checked is shown as “Not verified”, never as passed.
          </p>
          {report.checks.conversation.model_status === "QUOTA_EXHAUSTED" && (
            <p className="mt-1 font-medium" data-testid="quota-banner">Today’s free AI allowance is used up, so only rule-based conversation checks ran.</p>
          )}
          {["NOT_CONFIGURED", "FAILED"].includes(report.checks.conversation.model_status) && (
            <p className="mt-1" data-testid="ai-unavailable">Contextual AI analysis was not available for this report.</p>
          )}
        </div>
      )}

      <div className={cn("rounded-xl border-2 p-5", v.className)} data-testid="verdict">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline" className="border-current bg-white/60 text-sm" data-testid="verdict-label">
            <span aria-hidden>{v.icon}</span> {v.label}
          </Badge>
          <span className="text-xs opacity-80">Rules {report.ruleset_version}</span>
        </div>
        <h1 className="mt-2 text-2xl font-bold tracking-tight" data-testid="verdict-headline">
          {report.headline}
        </h1>
        <p className="mt-2 text-sm leading-relaxed">{report.explanation}</p>
        <p className="mt-2 text-xs opacity-70" data-testid="explanation-source">
          Explanation: {report.explanation_source.startsWith("MODEL") ? "AI-written from the evidence and checked against it" : "standard text"}
        </p>
      </div>

      <Section title="Evidence coverage" testId="completeness">
        <div className="space-y-2 text-sm">
          <div
            className="h-2 w-full overflow-hidden rounded-full bg-muted"
            role="meter"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={pct}
            aria-label="Share of applicable checks that could be determined"
          >
            <div className="h-full bg-primary" style={{ width: `${pct}%` }} />
          </div>
          <p>
            {comp.determined_checks} of {comp.applicable_checks} applicable checks could be determined. This measures
            how much could be checked — it is not a probability of fraud.
          </p>
          {comp.critical_checks_unresolved.length > 0 && (
            <p className="text-muted-foreground">
              Critical checks not passed: {comp.critical_checks_unresolved.map(humanize).join(", ")}
            </p>
          )}
        </div>
      </Section>

      <Section title="Verification checks">
        <div className="grid gap-4 md:grid-cols-2">
          {checks.map((c) => (
            <CheckCard key={c.check} check={c} citations={citations} />
          ))}
        </div>
      </Section>

      {report.contradictions.length > 0 && (
        <Section title="Contradictory evidence" testId="contradictions">
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {report.contradictions.map((c) => (
              <li key={c.id}>
                {c.description}
                {c.significant ? " (significant)" : ""}
              </li>
            ))}
          </ul>
        </Section>
      )}

      <div className="grid gap-8 md:grid-cols-2">
        <Section title="Questions to ask the landlord" testId="questions">
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {report.questions_for_landlord.map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
        </Section>
        <Section title="Recommended next steps" testId="next-actions">
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {report.next_actions.map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
        </Section>
      </div>

      {report.missing_information.length > 0 && (
        <Section title="Information that would improve this check" testId="missing">
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {report.missing_information.map((m, i) => (
              <li key={i}>{m}</li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="How this verdict was decided" testId="fired-rules">
        <p className="text-sm text-muted-foreground">
          The verdict comes from fixed, published rules applied to the check results — not from an AI model. All
          matching rules are listed; the most severe one decides the verdict.
        </p>
        <ul className="space-y-1 text-sm">
          {report.fired_rules.map((r) => (
            <li key={r.id}>
              <code className="rounded bg-muted px-1.5 py-0.5 text-xs">{r.id}</code> {r.description}
            </li>
          ))}
        </ul>
      </Section>

      {report.citations.length > 0 && (
        <Section title="Sources" testId="citations">
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {report.citations.map((c) => (
              <li key={c.id}>
                {c.url ? (
                  <a className="underline" href={c.url} target="_blank" rel="noreferrer noopener">
                    {c.title}
                  </a>
                ) : (
                  c.title
                )}{" "}
                — {c.publisher}
                {c.accessed ? `, accessed ${c.accessed}` : ""}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {report.guidance.length > 0 && (
        <Section title="Official guidance related to these findings" testId="guidance">
          <p className="text-sm text-muted-foreground">Retrieved from our guidance library. It explains warning signs; it does not prove anything about a specific person.</p>
          <ul className="space-y-2">
            {report.guidance.map((g) => {
              const c = citations.get(g.citation_id);
              return (
                <li key={g.chunk_ref} className="rounded-md border bg-white px-3 py-2 text-sm">
                  <p className="whitespace-pre-line">{g.passage.replace(/^#+ /gm, "")}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    — {c?.url ? <a className="underline" href={c.url} target="_blank" rel="noreferrer noopener">{c.title}</a> : c?.title}, {c?.publisher}
                  </p>
                </li>
              );
            })}
          </ul>
        </Section>
      )}

      {report.execution_trace.length > 0 && (
        <Section title="What was checked" testId="trace">
          <details className="text-sm">
            <summary className="cursor-pointer text-muted-foreground">Steps the investigation actually ran ({report.execution_trace.length})</summary>
            <ol className="mt-2 list-decimal space-y-0.5 pl-5">
              {report.execution_trace.map((t, i) => (
                <li key={i}>
                  <span className="mr-1 rounded bg-muted px-1 text-[10px] uppercase tracking-wide">{ACTOR[t.node] ?? "workflow"}</span>
                  <code className="text-xs">{t.node}</code> — {t.status.toLowerCase()} ({t.duration_ms} ms){t.detail ? `: ${t.detail}` : ""}
                </li>
              ))}
            </ol>
          </details>
        </Section>
      )}

      <Section title="Limitations" testId="limitations">
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
          {report.limitations.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      </Section>

      <div className="flex flex-wrap gap-3 print:hidden">
        <Button variant="outline" onClick={() => download(report)} data-testid="download-report">
          Download report (JSON)
        </Button>
        <Button variant="outline" onClick={() => window.print()}>
          Print / save as PDF
        </Button>
      </div>
    </article>
  );
}
