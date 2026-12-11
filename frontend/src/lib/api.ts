import type { components } from "./api-types";
import { getBetaCode } from "./beta";

export type AnalysisReport = components["schemas"]["AnalysisReport"];
export type AnalysisRequest = components["schemas"]["AnalysisRequest"];
export type ListingInput = components["schemas"]["ListingInput"];
export type DemoScenarioInfo = components["schemas"]["DemoScenarioInfo"];
export type CheckStatus = components["schemas"]["CheckStatus"];
export type RiskVerdict = components["schemas"]["RiskVerdict"];
export type EvidenceItem = components["schemas"]["EvidenceItem"];
export type Citation = components["schemas"]["Citation"];
export type ExtractionDraft = components["schemas"]["ExtractionDraft"];
export type ReadyResponse = components["schemas"]["ReadyResponse"];
export type ConversationTurn = components["schemas"]["ConversationTurn"];
export type AssistantRequest = components["schemas"]["AssistantRequest"];
export type AssistantAnswer = components["schemas"]["AssistantAnswer"];
export type ReportContext = components["schemas"]["ReportContext"];
type ErrorResponse = components["schemas"]["ErrorResponse"];

/** Backend base URL, baked into the static build. Configure with NEXT_PUBLIC_API_BASE_URL. */
export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
// Render Free sleeps after 15 min idle and takes ~1 minute to wake; a verified assistant answer takes ~30-45 s and an
// investigation with AI up to the 90 s server deadline. Deadlines therefore cover cold start + the slowest path.
const TIMEOUT_MS = 90_000;
const SLOW_TIMEOUT_MS = 170_000;

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number | null,
    readonly requestId: string | null = null,
    readonly fields: { field: string; message: string }[] = [],
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit, humanToken?: string, timeoutMs = TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        ...(init?.body instanceof FormData ? {} : { "content-type": "application/json" }),
        ...(humanToken ? { "x-turnstile-token": humanToken } : {}),
        ...(getBetaCode() ? { "x-beta-access": getBetaCode() } : {}),
        ...((init?.headers as Record<string, string> | undefined) ?? {}),
      },
    });
  } catch (e) {
    const aborted = e instanceof DOMException && e.name === "AbortError";
    throw new ApiError(
      aborted
        ? "The server took too long to respond. Please try again."
        : "Could not reach the SubletShield server. If it has been idle it can take up to a minute to wake up — please try again.",
      aborted ? "timeout" : "network_error",
      null,
    );
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) {
    let body: Partial<ErrorResponse> = {};
    try {
      body = (await res.json()) as ErrorResponse;
    } catch {
      /* non-JSON error */
    }
    const err = body.error;
    throw new ApiError(
      err?.message ?? `Request failed (${res.status}).`,
      err?.code ?? "http_error",
      res.status,
      err?.request_id ?? null,
      (err?.fields as { field: string; message: string }[] | null | undefined) ?? [],
    );
  }
  return (await res.json()) as T;
}

export const api = {
  ready: () => request<ReadyResponse>("/ready"),
  extract: (form: FormData, humanToken?: string) =>
    request<ExtractionDraft>("/api/v1/extractions", { method: "POST", body: form }, humanToken, SLOW_TIMEOUT_MS),
  demoScenarios: () => request<DemoScenarioInfo[]>("/api/v1/demo-scenarios"),
  analyze: (body: AnalysisRequest, humanToken?: string) =>
    request<AnalysisReport>("/api/v1/analyses", { method: "POST", body: JSON.stringify(body) }, humanToken, SLOW_TIMEOUT_MS),
  ask: (body: AssistantRequest, humanToken?: string) =>
    request<AssistantAnswer>("/api/v1/assistant", { method: "POST", body: JSON.stringify(body) }, humanToken, SLOW_TIMEOUT_MS),
};

/** Compact, user-owned report context for the assistant (reports are not stored server-side). */
export function reportContext(r: AnalysisReport): ReportContext {
  const c = r.checks;
  return {
    verdict: r.verdict,
    fired_rules: r.fired_rules.map((f) => f.id).slice(0, 20),
    checks: (["property", "landlord", "rent", "image", "conversation"] as const).map((k) => ({
      check: k,
      status: c[k].status,
      summary: c[k].summary.slice(0, 400),
    })),
  };
}
