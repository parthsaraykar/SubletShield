"use client";

import { useEffect } from "react";
import type { components } from "@/lib/api-types";
import type { AnalysisReport, Citation } from "@/lib/api";
import { STATUS, VERDICT, firstSentence, humanize, usd } from "@/lib/presentation";
import { BrandMark } from "@/components/site/brand";
import { StatusIcon } from "@/components/report/status-icon";
import { cn } from "@/lib/utils";

type S = components["schemas"];
type AnyCheck = S["PropertyResult"] | S["LandlordResult"] | S["RentResult"] | S["ImageResult"] | S["ConversationResult"];

/** Plain names for the five checks (the backend's `title` stays visible inside each row). */
const CHECK_NAME: Record<AnyCheck["check"], string> = {
  PROPERTY: "Property records",
  LANDLORD: "Landlord authorization",
  RENT: "Rent comparison",
  IMAGE: "Listing photos",
  CONVERSATION: "Conversation warning signs",
};

function StatusBadge({ status }: { status: AnyCheck["status"] }) {
  const s = STATUS[status];
  return (
    <span data-testid="status-badge"
      className={cn("inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-[0.8125rem] font-semibold leading-none", s.className)}>
      <StatusIcon name={s.icon} size={14} />
      {s.label}
    </span>
  );
}

function Chevron() {
  return (
    <svg className="chevron shrink-0 text-ink-2" width="16" height="16" viewBox="0 0 16 16" aria-hidden>
      <path d="m6 3.5 4.5 4.5L6 12.5" stroke="currentColor" strokeWidth="1.7" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Disclosure({ title, count, children, testId, defaultOpen }: {
  title: string; count?: number; children: React.ReactNode; testId?: string; defaultOpen?: boolean;
}) {
  return (
    <details className="group border-t border-ink/8 first:border-t-0" data-testid={testId} open={defaultOpen}>
      <summary className="flex min-h-12 items-center gap-2 py-3 text-[0.9375rem] font-semibold text-ink">
        <Chevron />
        <span>{title}</span>
        {count !== undefined && <span className="tnum font-normal text-ink-2">({count})</span>}
      </summary>
      <div className="pb-4 pl-6 text-[0.9375rem] leading-relaxed">{children}</div>
    </details>
  );
}

function Link2({ href, children }: { href?: string | null; children: React.ReactNode }) {
  return href ? (
    <a className="font-medium text-jade underline decoration-jade/30 hover:decoration-jade" href={href} target="_blank" rel="noreferrer noopener">
      {children}<span className="sr-only"> (opens in a new tab)</span>
    </a>
  ) : (
    <>{children}</>
  );
}

/* ---- Key findings: derived only from typed report data ------------------------------------------------------------ */
type Finding = { text: string; status: AnyCheck["status"] };
const SEV: Record<string, number> = { HIGH: 3, MODERATE: 2, LOW: 1 };

function keyFindings(checks: AnyCheck[]): Finding[] {
  const out: Finding[] = [];
  const indicators = checks.flatMap((c) =>
    c.indicators.map((i) => ({ i, status: c.status })),
  ).sort((a, b) => Number(b.i.direct_scam_indicator) - Number(a.i.direct_scam_indicator) ||
    (SEV[b.i.severity] ?? 0) - (SEV[a.i.severity] ?? 0));
  for (const { i, status } of indicators) out.push({ text: firstSentence(i.description), status });
  for (const c of checks) {
    if (c.critical && c.status === "UNKNOWN") out.push({ text: `${CHECK_NAME[c.check]} not verified.`, status: "UNKNOWN" });
  }
  const seen = new Set<string>();
  return out.filter((f) => (seen.has(f.text) ? false : (seen.add(f.text), true))).slice(0, 3);
}

/* ---- Rent comparison --------------------------------------------------------------------------------------------- */
function RentComparison({ rent }: { rent: S["RentResult"] }) {
  const b = rent.benchmark;
  const adv = rent.advertised_rent_usd;
  // Only when the backend actually compared (a determined status, a direct benchmark and positive values).
  if (!b || !adv || adv <= 0 || b.monthly_rent_usd <= 0 || !["PASSED", "WARNING", "HIGH_RISK"].includes(rent.status)) {
    return null;
  }
  const ratio = rent.ratio_to_benchmark ?? adv / b.monthly_rent_usd;
  const pct = Math.round(ratio * 100);
  const max = Math.max(adv, b.monthly_rent_usd) * 1.08;
  const bar = (v: number) => `${Math.max(2, (v / max) * 100)}%`;
  const tone = rent.status === "PASSED" ? "bg-passed/70" : rent.status === "WARNING" ? "bg-caution/75" : "bg-risk/75";
  return (
    <section className="glass-data rounded-2xl p-5 sm:p-6" aria-labelledby="rent-h" data-testid="rent-comparison">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="rent-h" className="t-section">Rent comparison</h3>
        <StatusBadge status={rent.status} />
      </div>
      <dl className="mt-4 grid gap-4 sm:grid-cols-2">
        <div>
          <dt className="t-support">Advertised monthly rent</dt>
          <dd>
            <span className="tnum block font-display text-3xl font-bold tracking-tight text-ink">{usd(adv)}</span>
            <span className="mt-2 block h-2.5 rounded-full bg-ink/6" aria-hidden><span className={cn("block h-full rounded-full", tone)} style={{ width: bar(adv) }} /></span>
          </dd>
        </div>
        <div>
          <dt className="t-support">HUD gross-rent benchmark{b.bedrooms !== null && b.bedrooms !== undefined ? ` (${b.bedrooms === 0 ? "studio" : `${b.bedrooms} bedroom${b.bedrooms === 1 ? "" : "s"}`})` : ""}</dt>
          <dd>
            <span className="tnum block font-display text-3xl font-bold tracking-tight text-ink">{usd(b.monthly_rent_usd)}</span>
            <span className="mt-2 block h-2.5 rounded-full bg-ink/6" aria-hidden><span className="block h-full rounded-full bg-jade/55" style={{ width: bar(b.monthly_rent_usd) }} /></span>
          </dd>
        </div>
      </dl>
      <p className="tnum mt-4 text-[0.9375rem] font-semibold text-ink">Advertised rent is {pct}% of the benchmark.</p>
      <p className="t-support mt-1">
        HUD&apos;s Small Area Fair Market Rent is a gross-rent benchmark (rent plus utilities) for ZIP {b.zip_code ?? b.geography}
        — useful context, not an exact asking price. A low price alone does not prove fraud.
      </p>
    </section>
  );
}

/* ---- One check row ----------------------------------------------------------------------------------------------- */
function CheckRow({ check, citations }: { check: AnyCheck; citations: Map<string, Citation> }) {
  const housing = "housing_issues" in check ? check.housing_issues : [];
  const bench = "benchmark" in check ? check.benchmark : null;
  return (
    <details data-testid={`check-${check.check}`} className="group border-t border-ink/8 first:border-t-0">
      <summary className="grid min-h-16 grid-cols-[auto_1fr] items-start gap-x-3 gap-y-1 px-4 py-4 sm:grid-cols-[auto_minmax(0,14rem)_1fr_auto] sm:items-center sm:px-5">
        <Chevron />
        <span className="font-semibold text-ink">
          {CHECK_NAME[check.check]}
          {check.critical && <span className="sr-only"> (critical check)</span>}
        </span>
        <span className="col-start-2 text-[0.9375rem] text-ink-2 sm:col-start-auto">{firstSentence(check.summary)}</span>
        <span className="col-start-2 sm:col-start-auto"><StatusBadge status={check.status} /></span>
      </summary>
      <div className="space-y-3 px-4 pb-5 pl-11 text-[0.9375rem] leading-relaxed sm:px-5 sm:pl-12">
        <p className="text-ink">{check.summary}</p>
        {check.critical && <p className="t-support">Critical check: the verdict depends on it.</p>}
        {check.indicators.length > 0 && (
          <ul className="space-y-2" aria-label="Warning signs">
            {check.indicators.map((i) => (
              <li key={i.code} className={cn("rounded-xl border px-3.5 py-2.5",
                i.severity === "HIGH" ? "tint-risk" : i.severity === "MODERATE" ? "tint-caution" : "tint-unknown")}>
                <span className="font-semibold">{humanize(i.severity)} · </span>{i.description}
              </li>
            ))}
          </ul>
        )}
        {bench && (
          <p className="t-support tnum">
            Benchmark: {usd(bench.monthly_rent_usd)} ({bench.statistic}, {bench.geography}, {bench.benchmark_date}). Relevance: {humanize(bench.relevance)}.
          </p>
        )}
        {housing.length > 0 && (
          <div className="tint-unknown rounded-xl border px-3.5 py-2.5">
            <p className="font-semibold">Housing-condition records (not scam indicators)</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {housing.map((h, i) => (
                <li key={i}>{h.date ? `${h.date}: ` : ""}{h.category} — {h.description}{h.status ? ` (${h.status})` : ""}</li>
              ))}
            </ul>
          </div>
        )}
        {"provenance" in check && check.provenance && (
          <p className="t-support" data-testid="provenance">
            Source: {check.provenance.source_organization} · record {check.provenance.record_id ?? "—"} ·{" "}
            {check.match_level === "UNIT" ? "unit-level match" : "building-level match"} · {check.provenance.match_quality.toLowerCase().replaceAll("_", " ")}
            {" "}· retrieved {check.provenance.retrieved_at.slice(0, 10)}{check.provenance.is_fixture ? " · demo data" : ""}
          </p>
        )}
        {"user_reported_verification" in check && (check.user_reported_verification.owner_confirmed_independently || check.user_reported_verification.toured_in_person) && (
          <p className="rounded-xl border border-dashed border-ink/20 px-3.5 py-2.5 text-sm" data-testid="user-reported">
            <strong>You reported:</strong>{" "}
            {[check.user_reported_verification.owner_confirmed_independently && "confirming with the owner/manager yourself",
              check.user_reported_verification.toured_in_person && "touring in person"].filter(Boolean).join(" and ")}
            . SubletShield has not verified this.
          </p>
        )}
        {check.missing_information.length > 0 && (
          <p><span className="font-semibold text-ink">Missing: </span><span className="text-ink-2">{check.missing_information.join("; ")}</span></p>
        )}
        {check.evidence.length > 0 && (
          <div>
            <p className="font-semibold text-ink">Evidence ({check.evidence.length})</p>
            <ul className="mt-1.5 space-y-2.5">
              {check.evidence.map((e) => {
                const c = e.citation_id ? citations.get(e.citation_id) : undefined;
                return (
                  <li key={e.id} className="border-l-2 border-sage pl-3">
                    <span className="t-support block">
                      {humanize(e.stance)} · {humanize(e.relevance)} · {humanize(e.quality)}{e.is_fixture ? " · demo data" : ""}
                    </span>
                    {e.summary}
                    {typeof e.data?.excerpt === "string" && <q className="mt-1 block italic text-ink-2">{e.data.excerpt}</q>}{" "}
                    <span className="text-ink-2">— <Link2 href={c?.url}>{e.source_name}</Link2></span>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
        {check.limitations.length > 0 && (
          <div className="t-support">
            <p className="font-semibold text-ink-2">Limitations of this check</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-5">{check.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
          </div>
        )}
      </div>
    </details>
  );
}

/** Who performs each LangGraph node. AI agents use models only with consent; everything else is deterministic. */
const ACTOR: Record<string, string> = {
  validate_submission: "deterministic", extract: "extraction", validate_extraction: "deterministic",
  plan_investigation: "orchestrator", check_property: "property tools", check_landlord: "property tools",
  check_rent: "property tools", check_image: "deterministic", check_conversation: "scam analysis agent",
  aggregate: "orchestrator", assess_risk: "risk rules", retrieve_guidance: "guidance retrieval",
  explain: "explanation", finalize: "orchestrator",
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

function splitExplanation(s: string): [string, string] {
  const parts = s.match(/[^.!?]+[.!?]+(\s|$)/g) ?? [s];
  return [parts.slice(0, 2).join("").trim(), parts.slice(2).join("").trim()];
}

export function ReportView({ report, onAsk }: { report: AnalysisReport; onAsk?: () => void }) {
  const v = VERDICT[report.verdict];
  const citations = new Map(report.citations.map((c) => [c.id, c]));
  const checks: AnyCheck[] = [report.checks.property, report.checks.landlord, report.checks.rent, report.checks.image,
    report.checks.conversation];
  const comp = report.completeness;
  const pct = Math.round(comp.score * 100);
  const findings = keyFindings(checks);
  const [lead, rest] = splitExplanation(report.explanation);
  const conv = report.checks.conversation;

  // Printing shows every section (closed <details> would otherwise hide evidence on paper).
  useEffect(() => {
    const open = () => document.querySelectorAll<HTMLDetailsElement>("[data-testid=report] details").forEach((d) => (d.open = true));
    window.addEventListener("beforeprint", open);
    return () => window.removeEventListener("beforeprint", open);
  }, []);

  return (
    <article className="enter space-y-5" data-testid="report" aria-live="polite" aria-labelledby="verdict-h">
      {report.mode === "FIXTURE" && (
        <div role="note" data-testid="demo-banner" className="rounded-xl border border-dashed border-caution/50 bg-sand/45 px-4 py-3 text-[0.9375rem] text-ink">
          <p className="font-semibold">DEMONSTRATION — fictional data</p>
          <p className="text-ink-2">{report.demonstration_notice}</p>
        </div>
      )}
      {report.mode === "LIVE" && (
        <div role="note" className="glass rounded-xl px-4 py-3 text-[0.9375rem]" data-testid="preview-banner">
          <p className="font-semibold text-ink">
            {comp.determined_checks < comp.applicable_checks ? "Partial investigation" : "Live data"}
          </p>
          <p className="text-ink-2">
            This report used live sources where available.{" "}
            {comp.unavailable_sources.length > 0 && `Unavailable: ${comp.unavailable_sources.map((x) => x.split(":")[0]).join(", ")}. `}
            Anything that could not be checked is shown as “Not verified”, never as passed.
          </p>
          {conv.model_status === "QUOTA_EXHAUSTED" && (
            <p className="mt-1 font-semibold text-caution" data-testid="quota-banner">
              Today’s free AI allowance is used up, so only rule-based conversation checks ran.
            </p>
          )}
          {["NOT_CONFIGURED", "FAILED"].includes(conv.model_status) && (
            <p className="mt-1 text-ink-2" data-testid="ai-unavailable">Contextual AI analysis was not available for this report.</p>
          )}
        </div>
      )}

      {/* A. Verdict header ------------------------------------------------------------------------------------------- */}
      <section className={cn("glass-elevated overflow-hidden rounded-3xl border", `verdict-${v.tone}`)} data-testid="verdict">
        <div className="p-6 sm:p-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className={cn("inline-flex items-center gap-2 rounded-full border bg-white/80 px-3.5 py-1.5 text-[0.9375rem] font-bold", v.className)}
              data-testid="verdict-label">
              <StatusIcon name={v.icon} size={18} /> {v.label}
            </span>
            <span className="inline-flex items-center gap-2 text-[0.8125rem] text-ink-2">
              <span className="text-jade"><BrandMark size={16} /></span>
              SubletShield report · rules {report.ruleset_version}
            </span>
          </div>
          <h2 id="verdict-h" tabIndex={-1} className="mt-4 outline-none font-display text-[1.75rem] font-bold leading-tight tracking-tight text-ink sm:text-[2.125rem]"
            data-testid="verdict-headline">
            {report.headline}
          </h2>
          <p className="mt-3 max-w-3xl text-[1.0625rem] leading-relaxed text-ink">{lead}</p>
          {(findings[0] || report.next_actions[0]) && (
            <dl className="mt-5 grid gap-3 sm:grid-cols-2">
              {findings[0] && (
                <div className="rounded-2xl bg-white/65 p-4">
                  <dt className="t-support font-semibold">Most important finding</dt>
                  <dd className="mt-1 font-semibold text-ink">{findings[0].text}</dd>
                </div>
              )}
              {report.next_actions[0] && (
                <div className="rounded-2xl bg-white/65 p-4">
                  <dt className="t-support font-semibold">Do this next</dt>
                  <dd className="mt-1 font-semibold text-ink">{report.next_actions[0]}</dd>
                </div>
              )}
            </dl>
          )}
          {rest && (
            <details className="mt-4">
              <summary className="inline-flex items-center gap-1.5 text-[0.9375rem] font-semibold text-ink"><Chevron />Why this verdict</summary>
              <p className="mt-2 max-w-3xl pl-6 leading-relaxed text-ink">{rest}</p>
            </details>
          )}
          <p className="t-support mt-4" data-testid="explanation-source">
            Explanation: {report.explanation_source.startsWith("MODEL") ? "AI-written from the evidence and checked against it" : "standard text"}
            {" "}· The verdict comes from fixed rules, not from an AI model.
          </p>
        </div>
      </section>

      {/* B. Key findings -------------------------------------------------------------------------------------------- */}
      {findings.length > 1 && (
        <section className="glass rounded-2xl p-5 sm:p-6" aria-labelledby="findings-h" data-testid="key-findings">
          <h3 id="findings-h" className="t-section">Also found</h3>
          <ul className="mt-3 space-y-2.5">
            {findings.slice(1).map((f, i) => (
              <li key={i} className="flex items-start gap-3">
                <span className={cn("mt-0.5 grid size-7 shrink-0 place-items-center rounded-full border", STATUS[f.status].className)}>
                  <StatusIcon name={STATUS[f.status].icon} size={15} />
                </span>
                <span className="pt-0.5 text-[0.9688rem] text-ink">{f.text}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* C. Five checks ----------------------------------------------------------------------------------------------- */}
      <section aria-labelledby="checks-h">
        <div className="mb-3 flex items-end justify-between gap-3 px-1">
          <h3 id="checks-h" className="t-section">The five checks</h3>
          <p className="t-support hidden sm:block">Open any check to see its evidence.</p>
        </div>
        <div className="glass-data overflow-hidden rounded-2xl">
          {checks.map((c) => <CheckRow key={c.check} check={c} citations={citations} />)}
        </div>
      </section>

      {/* D. Rent comparison ------------------------------------------------------------------------------------------- */}
      <RentComparison rent={report.checks.rent} />

      {/* E. Recommended actions ---------------------------------------------------------------------------------------- */}
      <div className="grid gap-5 md:grid-cols-2">
        <section className="glass rounded-2xl p-5 sm:p-6" data-testid="next-actions" aria-labelledby="next-h">
          <h3 id="next-h" className="t-section">Recommended next steps</h3>
          <ol className="mt-3 space-y-2.5">
            {report.next_actions.map((q, i) => (
              <li key={i} className="flex gap-3">
                <span className="tnum grid size-6 shrink-0 place-items-center rounded-full bg-jade text-[0.75rem] font-bold text-white">{i + 1}</span>
                <span className="text-ink">{q}</span>
              </li>
            ))}
          </ol>
        </section>
        <section className="glass rounded-2xl p-5 sm:p-6" data-testid="questions" aria-labelledby="q-h">
          <h3 id="q-h" className="t-section">Questions to ask the landlord</h3>
          <ul className="mt-3 list-disc space-y-1.5 pl-5 text-ink">
            {report.questions_for_landlord.map((q, i) => <li key={i}>{q}</li>)}
          </ul>
        </section>
      </div>

      {/* Coverage (honest meter, not a probability) ---------------------------------------------------------------- */}
      <section className="glass rounded-2xl p-5 sm:p-6" data-testid="completeness" aria-labelledby="cov-h">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 id="cov-h" className="t-section">How much could be checked</h3>
          <span className="tnum font-semibold text-ink">{comp.determined_checks} of {comp.applicable_checks} checks</span>
        </div>
        <div className="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-ink/8" role="meter" aria-valuemin={0} aria-valuemax={100}
          aria-valuenow={pct} aria-label="Share of applicable checks that could be determined">
          <div className="h-full rounded-full bg-jade-2" style={{ width: `${pct}%` }} />
        </div>
        <p className="t-support mt-2">
          {comp.determined_checks} of {comp.applicable_checks} applicable checks could be determined. This measures how much
          could be checked — it is not a probability of fraud.
          {comp.critical_checks_unresolved.length > 0 && ` Critical checks not passed: ${comp.critical_checks_unresolved.map(humanize).join(", ")}.`}
        </p>
      </section>


      {/* F. Detailed evidence ---------------------------------------------------------------------------------------- */}
      <section className="glass-data rounded-2xl px-5 py-2 sm:px-6" aria-labelledby="detail-h">
        <h3 id="detail-h" className="t-section pb-1 pt-4">Detailed evidence</h3>
        {conv.turns.length > 0 && (
          <Disclosure title="Messages as analysed" count={conv.turns.length} testId="turns">
            <ul className="space-y-2">
              {conv.turns.map((t) => (
                <li key={t.id}>
                  <span className={cn("mr-2 inline-block rounded-md px-2 py-0.5 text-[0.75rem] font-semibold",
                    t.speaker === "LANDLORD" ? "bg-ink text-white" : t.speaker === "STUDENT" ? "bg-mist/70 text-ink" : "bg-ink/10 text-ink")}>
                    {t.speaker === "STUDENT" ? "You" : t.speaker.toLowerCase()} · {t.attribution_confidence.toLowerCase()} confidence
                  </span>
                  {t.content}
                </li>
              ))}
            </ul>
            <p className="t-support mt-2">
              Rules: {conv.rules_status.toLowerCase()} · contextual AI: {conv.model_status.toLowerCase().replaceAll("_", " ")}
              {conv.model_id ? ` (${conv.model_id})` : ""}
            </p>
          </Disclosure>
        )}
        {report.contradictions.length > 0 && (
          <Disclosure title="Contradictory evidence" count={report.contradictions.length} testId="contradictions">
            <ul className="list-disc space-y-1.5 pl-5">
              {report.contradictions.map((c) => <li key={c.id}>{c.description}{c.significant ? " (significant)" : ""}</li>)}
            </ul>
          </Disclosure>
        )}
        <Disclosure title="How this verdict was decided" testId="fired-rules">
          <p className="text-ink-2">
            The verdict comes from fixed, published rules applied to the check results — not from an AI model. All matching
            rules are listed; the most severe one decides the verdict.
          </p>
          <ul className="mt-2 space-y-1">
            {report.fired_rules.map((r) => (
              <li key={r.id}><code className="rounded bg-ink/6 px-1.5 py-0.5 text-[0.8125rem]">{r.id}</code> {r.description}</li>
            ))}
          </ul>
        </Disclosure>
        {report.missing_information.length > 0 && (
          <Disclosure title="Information that would improve this check" count={report.missing_information.length} testId="missing">
            <ul className="list-disc space-y-1 pl-5">{report.missing_information.map((m, i) => <li key={i}>{m}</li>)}</ul>
          </Disclosure>
        )}
        {report.guidance.length > 0 && (
          <Disclosure title="Official guidance related to these findings" count={report.guidance.length} testId="guidance">
            <p className="text-ink-2">From our guidance library. It explains warning signs; it does not prove anything about a specific person.</p>
            <ul className="mt-2 space-y-2.5">
              {report.guidance.map((g) => {
                const c = citations.get(g.citation_id);
                return (
                  <li key={g.chunk_ref} className="rounded-xl bg-white/80 px-3.5 py-3">
                    <p className="whitespace-pre-line">{g.passage.replace(/^#+ /gm, "")}</p>
                    <p className="t-support mt-1">— <Link2 href={c?.url}>{c?.title}</Link2>, {c?.publisher}</p>
                  </li>
                );
              })}
            </ul>
          </Disclosure>
        )}
        {report.citations.length > 0 && (
          <Disclosure title="Sources" count={report.citations.length} testId="citations">
            <ul className="list-disc space-y-1.5 pl-5">
              {report.citations.map((c) => (
                <li key={c.id}><Link2 href={c.url}>{c.title}</Link2> — {c.publisher}{c.accessed ? `, accessed ${c.accessed}` : ""}</li>
              ))}
            </ul>
          </Disclosure>
        )}
        {report.execution_trace.length > 0 && (
          <Disclosure title="What was checked" count={report.execution_trace.length} testId="trace">
            <ol className="list-decimal space-y-1 pl-5">
              {report.execution_trace.map((t, i) => (
                <li key={i}>
                  <span className="mr-1.5 rounded bg-ink/6 px-1.5 py-0.5 text-[0.75rem] text-ink-2">{ACTOR[t.node] ?? "workflow"}</span>
                  <code className="text-[0.8125rem]">{t.node}</code> — {t.status.toLowerCase()} ({t.duration_ms} ms){t.detail ? `: ${t.detail}` : ""}
                </li>
              ))}
            </ol>
          </Disclosure>
        )}
        <Disclosure title="Limitations" count={report.limitations.length} testId="limitations">
          <ul className="list-disc space-y-1 pl-5 text-ink-2">{report.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </Disclosure>
      </section>

      {/* G. Report actions ------------------------------------------------------------------------------------------ */}
      <div className="flex flex-wrap gap-3 print:hidden">
        {onAsk && <button type="button" className="btn-primary" onClick={onAsk}>Ask a follow-up question</button>}
        <button type="button" className="btn-glass" onClick={() => download(report)} data-testid="download-report">
          Download report (JSON)
        </button>
        <button type="button" className="btn-glass" onClick={() => window.print()}>Print / save as PDF</button>
        <a href="/analyze/" className="btn-glass">Start another check</a>
      </div>
    </article>
  );
}
