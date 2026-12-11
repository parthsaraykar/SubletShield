import Link from "next/link";
import { BrandMark } from "@/components/site/brand";
import { StatusIcon } from "@/components/report/status-icon";

/** Clearly labelled illustration — not a live result (no real address, no real verification). */
function PreviewReport() {
  const rows: { name: string; value: string; tone: string; icon: "check" | "question" | "alert" }[] = [
    { name: "Property records", value: "Record found", tone: "tint-passed", icon: "check" },
    { name: "Landlord authorization", value: "Unverified", tone: "tint-unknown", icon: "question" },
    { name: "Rent comparison", value: "Below benchmark", tone: "tint-caution", icon: "alert" },
  ];
  return (
    <figure className="float-soft relative mx-auto w-full max-w-[26rem]" aria-label="Illustrative example of a SubletShield report">
      <div className="glass-elevated rounded-[1.75rem] p-5 sm:p-6">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-2 text-[0.8125rem] font-semibold text-ink-2">
            <span className="text-jade"><BrandMark size={16} /></span> Example report
          </span>
          <span className="rounded-full bg-sand/70 px-2.5 py-0.5 text-[0.75rem] font-semibold text-ink">Illustrative</span>
        </div>
        <div className="tint-caution mt-4 rounded-2xl border p-4">
          <p className="inline-flex items-center gap-2 font-display text-[1.375rem] font-bold tracking-tight">
            <StatusIcon name="alert" size={20} /> Proceed with caution
          </p>
        </div>
        <ul className="mt-3 divide-y divide-ink/8">
          {rows.map((r) => (
            <li key={r.name} className="flex items-center justify-between gap-3 py-3">
              <span className="text-[0.9375rem] font-medium text-ink">{r.name}</span>
              <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[0.8125rem] font-semibold ${r.tone}`}>
                <StatusIcon name={r.icon} size={14} /> {r.value}
              </span>
            </li>
          ))}
        </ul>
        <div className="mt-2 rounded-2xl bg-white/70 p-4">
          <p className="text-[0.8125rem] font-semibold text-ink-2">Next step</p>
          <p className="mt-0.5 font-semibold text-ink">Verify the landlord&apos;s authorization before paying.</p>
        </div>
      </div>
      <figcaption className="mt-3 text-center text-[0.8125rem] text-ink-calm">Illustration only — not a real listing or a live result.</figcaption>
    </figure>
  );
}

const STEPS = [
  { n: "1", title: "Share a listing or conversation", text: "An address, the rent, screenshots or the landlord's messages — whatever you have." },
  { n: "2", title: "Check the evidence", text: "Public property records, HUD rent benchmarks and the warning signs consumer-protection agencies describe." },
  { n: "3", title: "Know what to do next", text: "A clear verdict, the findings behind it and the steps to take before you pay anything." },
];

export default function Home() {
  return (
    <div className="space-y-24 sm:space-y-32">
      {/* Hero ---------------------------------------------------------------------------------------------------- */}
      <section className="grid items-center gap-12 pt-2 lg:grid-cols-[1.15fr_1fr] lg:gap-10 lg:pt-8">
        <div className="enter">
          <p className="inline-flex items-center gap-2 rounded-full bg-white/60 px-3 py-1 text-[0.875rem] font-medium text-jade">
            <span className="size-1.5 rounded-full bg-jade-2" aria-hidden /> For renters and students in Boston
          </p>
          <h1 className="t-hero mt-6 text-ink">Home starts<br className="hidden sm:block" /> with trust.</h1>
          <p className="t-lead mt-6 max-w-xl text-[1.1875rem] sm:text-[1.3125rem]">Know what you&apos;re renting before you send money.</p>
          <div className="mt-9 flex flex-wrap gap-3">
            <Link href="/analyze/" className="btn-primary !min-h-12 !px-6 text-base">Check a listing</Link>
            <Link href="/analyze/?example=1" className="btn-glass !min-h-12 !px-6 text-base">See an example</Link>
          </div>
          <p className="mt-6 text-[0.875rem] text-ink-calm">Free · No account · Your inputs are not stored</p>
        </div>
        <PreviewReport />
      </section>

      {/* How it works ------------------------------------------------------------------------------------------ */}
      <section id="how" className="scroll-mt-28" aria-labelledby="how-h">
        <h2 id="how-h" className="t-title max-w-2xl text-ink">Three steps before you pay.</h2>
        <ol className="mt-10 grid gap-0 border-t border-ink/12 md:grid-cols-3">
          {STEPS.map((s) => (
            <li key={s.n} className="border-b border-ink/12 py-7 md:border-b-0 md:border-r md:px-7 md:first:pl-0 md:last:border-r-0">
              <span className="tnum font-display text-[2.75rem] font-bold leading-none text-jade-2">{s.n}</span>
              <h3 className="mt-4 font-display text-[1.25rem] font-bold tracking-tight text-ink">{s.title}</h3>
              <p className="t-body mt-2 text-ink-calm">{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Sources and trust ------------------------------------------------------------------------------------ */}
      <section aria-labelledby="sources-h" className="glass rounded-[1.75rem] p-6 sm:p-10">
        <div className="grid gap-8 lg:grid-cols-[1fr_1.4fr]">
          <div>
            <h2 id="sources-h" className="t-section">What SubletShield checks against</h2>
            <p className="t-support mt-2">
              Public sources, cited in every report. SubletShield is independent and is not affiliated with or endorsed by
              any of these organisations.
            </p>
          </div>
          <dl className="grid gap-5 sm:grid-cols-3">
            <div>
              <dt className="font-semibold text-ink">City of Boston records</dt>
              <dd className="t-support mt-1">Property assessment and housing-condition records from Analyze Boston.</dd>
            </div>
            <div>
              <dt className="font-semibold text-ink">HUD rent benchmarks</dt>
              <dd className="t-support mt-1">FY2027 Small Area Fair Market Rents by ZIP code and bedroom count.</dd>
            </div>
            <div>
              <dt className="font-semibold text-ink">Consumer-safety guidance</dt>
              <dd className="t-support mt-1">FTC and Massachusetts guidance on rental scams and tenant rights.</dd>
            </div>
          </dl>
        </div>
      </section>

      {/* Methodology, privacy and limitations (expandable) ----------------------------------------------------- */}
      <section id="privacy" className="scroll-mt-28" aria-labelledby="more-h">
        <h2 id="more-h" className="t-section">Good to know</h2>
        <div className="glass-data mt-4 divide-y divide-ink/8 rounded-2xl">
          {[
            ["How the verdict is decided", "Five checks — property records, landlord authorization, rent, listing photos and the conversation — feed fixed, published rules. The verdict (Likely scam, Proceed with caution, or Checks passed) comes from those rules, never from an AI model, and there is no made-up probability. A real address does not prove a listing is legitimate, and a low price alone is not proof of a scam."],
            ["What AI does — and only with your consent", "AI can read screenshots, review a conversation in context and write answers from cited sources. It is optional, off by default, and currently a private beta. Every AI-written statement is checked against its sources before it is shown; if it can't be supported, you see the sources instead."],
            ["Privacy", "Inputs are analysed in memory and not stored. Phone numbers, emails and account numbers are removed before anything is sent to AI, though this removal is not perfect — cover personal details in screenshots first."],
            ["Limits", "SubletShield cannot confirm who you are talking to or that they may rent the unit, and reverse image search is not available. A result is an automated risk screening, not legal advice and not an accusation."],
          ].map(([t, b]) => (
            <details key={t} className="group px-5">
              <summary className="flex min-h-14 items-center justify-between gap-3 font-semibold text-ink">
                {t}
                <svg className="chevron shrink-0 text-ink-2" width="16" height="16" viewBox="0 0 16 16" aria-hidden>
                  <path d="m6 3.5 4.5 4.5L6 12.5" stroke="currentColor" strokeWidth="1.7" fill="none" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </summary>
              <p className="t-body pb-5 text-ink-2">{b}</p>
            </details>
          ))}
        </div>
      </section>

      {/* Closing CTA --------------------------------------------------------------------------------------------- */}
      <section className="glass-elevated flex flex-col items-start justify-between gap-6 rounded-[1.75rem] p-7 sm:flex-row sm:items-center sm:p-10">
        <div>
          <p className="t-section">Considering a place right now?</p>
          <p className="t-support mt-1">It takes a minute. Check it before you send anything.</p>
        </div>
        <Link href="/analyze/" className="btn-primary !min-h-12 !px-6 text-base">Check a listing</Link>
      </section>
    </div>
  );
}
