import type { Metadata } from "next";
import type { AnalysisReport, AssistantAnswer } from "@/lib/api";
import { ReportView } from "@/components/report/report-view";
import { AnswerView } from "@/components/assistant/assistant-panel";
import extraction from "@/data/replay/extraction.json";
import report from "@/data/replay/report.json";
import followUp from "@/data/replay/follow_up.json";
import question from "@/data/replay/question.json";

// Backup demonstration: the exact API responses saved from a real browser run on 2026-12-12 (submission/demo/).
// This page makes NO API calls and is not linked from the navigation. It never presents these as live results.
export const metadata: Metadata = { title: "Recorded demonstration", robots: { index: false, follow: false } };

type Field = { name: string; value: unknown; source_ref: string; source_text: string };
type Turn = { content: string; speaker: string };

const RECORDED = "Recorded demonstration — results from a previous successful AI investigation.";

export default function ReplayPage() {
  const ex = extraction as { model_id: string; fields: Field[]; conversation_turns: Turn[] };
  return (
    <div className="space-y-8">
      <div role="note" className="tint-caution sticky top-24 z-20 rounded-2xl border px-5 py-4 shadow-sm" data-testid="replay-banner">
        <p className="text-[1.0625rem] font-semibold text-ink">{RECORDED}</p>
        <p className="mt-1 text-[0.875rem] text-ink-2">
          Saved responses from a live run on 2026-12-12 (01:39–01:52 UTC) of the local app: Gemma 4 screenshot reading,
          the investigation with the AI conversation check, and two assistant answers. Nothing on this page is generated
          now. Synthetic listing; private owner names in public records are redacted. For a live check use{" "}
          <a href="/analyze/" className="font-semibold text-jade underline decoration-jade/30">Investigate</a>.
        </p>
      </div>

      <section className="glass rounded-3xl p-5 sm:p-7" aria-labelledby="rx-h">
        <h2 id="rx-h" className="t-section">1. Screenshots read by {ex.model_id.split("/").pop()} (recorded)</h2>
        <p className="mt-1 text-[0.875rem] text-ink-2">Inputs: ad.png and chat.png (synthetic). Values were unconfirmed until the user reviewed them.</p>
        <ul className="mt-3 divide-y divide-ink/8 rounded-xl border border-ink/8 bg-white/70 text-[0.9375rem]">
          {ex.fields.map((f, i) => (
            <li key={i} className="flex flex-wrap justify-between gap-x-4 px-3.5 py-2.5">
              <span><strong className="capitalize">{f.name.replaceAll("_", " ")}:</strong> {Array.isArray(f.value) ? f.value.join(", ") : String(f.value)}</span>
              <span className="text-[0.8125rem] text-ink-2">from {f.source_ref}: “{f.source_text}”</span>
            </li>
          ))}
        </ul>
        <p className="mt-4 font-semibold text-ink">Messages read from the chat screenshot</p>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-[0.9375rem] text-ink">
          {ex.conversation_turns.map((t, i) => <li key={i}>{t.content} <span className="text-ink-2">(model guess: {t.speaker.toLowerCase()})</span></li>)}
        </ul>
      </section>

      <section aria-label="Recorded report" className="space-y-3">
        <h2 className="t-section">2. Investigation report (recorded)</h2>
        <ReportView report={report as unknown as AnalysisReport} />
      </section>

      <section className="glass-elevated rounded-3xl p-5 sm:p-7" aria-labelledby="ra-h">
        <h2 id="ra-h" className="t-section">3. Assistant answers (recorded)</h2>
        <p className="mt-1 text-[0.875rem] text-ink-2">
          Recorded in the second run (01:48 UTC), where the same listing was typed in and the report ran without the AI
          conversation check. The follow-up could not be fully verified, so it shows source excerpts, as the app does.
        </p>
        <AnswerView a={followUp as unknown as AssistantAnswer} q="What does my report mean, and what should I do next?" consented />
        <AnswerView a={question as unknown as AssistantAnswer} q="Should I pay a deposit before viewing?" consented />
      </section>
    </div>
  );
}
