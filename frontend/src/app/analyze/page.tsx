import type { Metadata } from "next";
import { AnalysisPanel } from "@/components/analyze/analysis-panel";

export const metadata: Metadata = { title: "Check a listing — SubletShield" };

export default function AnalyzePage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Check a listing</h1>
        <p className="mt-1 text-muted-foreground">
          Run a demonstration, or screen a listing you are considering. Never send money before you are sure.
        </p>
      </div>
      <AnalysisPanel />
    </div>
  );
}
