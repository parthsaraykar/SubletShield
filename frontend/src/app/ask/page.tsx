import type { Metadata } from "next";
import { AssistantPanel } from "@/components/assistant/assistant-panel";

export const metadata: Metadata = { title: "Ask SubletShield" };

export default function AskPage() {
  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,22rem)_1fr] lg:gap-12">
      <header className="enter lg:pt-4">
        <h1 className="t-title text-ink">Ask SubletShield.</h1>
        <p className="t-lead mt-3">
          Deposits, sublets, brokers, checking who owns a building — answered from cited consumer-protection sources.
        </p>
        <p className="t-support mt-4">
          General guidance is not evidence about a specific landlord. To check a particular listing, use{" "}
          <a href="/analyze/" className="font-semibold text-jade underline decoration-jade/30">Investigate</a>.
        </p>
      </header>
      <AssistantPanel />
    </div>
  );
}
