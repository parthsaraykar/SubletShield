import type { Metadata } from "next";
import { AssistantPanel } from "@/components/assistant/assistant-panel";

export const metadata: Metadata = { title: "Ask a rental question — SubletShield" };

export default function AskPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Ask a rental-safety question</h1>
        <p className="mt-1 text-muted-foreground">
          Deposits, sublets, brokers, verifying an owner — answered from cited consumer-protection sources.
        </p>
      </div>
      <AssistantPanel />
    </div>
  );
}
