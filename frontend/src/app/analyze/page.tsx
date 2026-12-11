import type { Metadata } from "next";
import { AnalysisPanel } from "@/components/analyze/analysis-panel";

export const metadata: Metadata = { title: "Check your rental" };

export default function AnalyzePage() {
  return (
    <div className="space-y-8">
      <header className="enter max-w-3xl">
        <h1 className="t-title text-ink">Check your rental.</h1>
        <p className="t-lead mt-3">Start with what you know. Never send money before you are sure.</p>
      </header>
      <AnalysisPanel />
    </div>
  );
}
