"use client";

import { useEffect, useId, useState } from "react";
import { BetaCodeField } from "@/components/site/beta-code-field";
import { useHumanCheck } from "@/lib/turnstile";
import { ApiError, api, type ExtractionDraft, type ListingInput } from "@/lib/api";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

const selectClass =
  "glass-inset h-11 w-full rounded-[10px] px-3 text-[0.9375rem] text-ink outline-none focus-visible:border-jade-2 focus-visible:bg-white focus-visible:ring-3 focus-visible:ring-sage/70";

const RENTAL_TYPES = [
  ["UNSPECIFIED", "Not sure"],
  ["ENTIRE_UNIT", "Entire apartment"],
  ["PRIVATE_ROOM", "Private room"],
  ["SHARED_ROOM", "Shared room"],
  ["SHORT_TERM_SUBLET", "Short-term sublet"],
] as const;
const ROLES = [
  ["UNKNOWN", "Not sure"],
  ["OWNER", "Owner"],
  ["BROKER", "Broker / agent"],
  ["PROPERTY_MANAGER", "Property manager"],
  ["TENANT", "Current tenant"],
  ["SUBLETTER", "Subletter"],
] as const;
const PAY_METHODS = [
  ["", "No payment requested yet"],
  ["ZELLE", "Zelle"],
  ["VENMO", "Venmo"],
  ["CASH_APP", "Cash App"],
  ["PAYPAL", "PayPal"],
  ["WIRE_TRANSFER", "Wire transfer"],
  ["GIFT_CARD", "Gift cards"],
  ["CRYPTOCURRENCY", "Cryptocurrency"],
  ["CHECK", "Check"],
  ["CASH", "Cash"],
  ["RENTAL_PLATFORM", "Rental platform / portal"],
  ["OTHER", "Other"],
] as const;

export type FormState = {
  listing_url: string; address: string; zip_code: string; rent: string; bedrooms: string; rental_type: string;
  landlord_name: string; claimed_role: string; messages_text: string; messages_source: string; payment_method: string;
  before_viewing: string; toured: string; confirmed: string; utilities: string; deposit: string;
  no_photos: boolean; not_contacted: boolean; ack: boolean; ai_consent: boolean;
};
export const EMPTY: FormState = {
  listing_url: "", address: "", zip_code: "", rent: "", bedrooms: "", rental_type: "UNSPECIFIED", landlord_name: "",
  claimed_role: "UNKNOWN", messages_text: "", messages_source: "UNKNOWN", payment_method: "", before_viewing: "",
  toured: "", confirmed: "", utilities: "", deposit: "", no_photos: false, not_contacted: false, ack: false,
  ai_consent: false,
};

const tri = (v: string) => (v === "yes" ? true : v === "no" ? false : null);
const strOrNull = (v: string) => (v.trim() === "" ? null : v.trim());
const numOrNull = (v: string) => (v.trim() === "" ? null : Number(v));

export function toListing(f: FormState): ListingInput {
  return {
    listing_url: strOrNull(f.listing_url), address: strOrNull(f.address), zip_code: strOrNull(f.zip_code),
    advertised_rent_usd: numOrNull(f.rent), bedrooms: numOrNull(f.bedrooms),
    rental_type: f.rental_type as ListingInput["rental_type"], landlord_name: strOrNull(f.landlord_name),
    claimed_role: f.claimed_role as ListingInput["claimed_role"], messages_text: strOrNull(f.messages_text),
    messages_source: f.messages_source as ListingInput["messages_source"],
    utilities_included: tri(f.utilities), deposit_usd: numOrNull(f.deposit),
    payment_requests: f.payment_method
      ? [{ method: f.payment_method as NonNullable<ListingInput["payment_requests"]>[number]["method"], purpose: "OTHER",
          amount_usd: null, requested_before_viewing: tri(f.before_viewing) }]
      : [],
    listing_has_photos: f.no_photos ? false : null, landlord_contacted: f.not_contacted ? false : null,
    verification_steps: { toured_in_person: tri(f.toured), owner_confirmed_independently: tri(f.confirmed) },
    consent_external_ai: f.ai_consent,
  };
}

function Field({ id, label, children, hint, optional, className }: {
  id: string; label: string; children: React.ReactNode; hint?: string; optional?: boolean; className?: string;
}) {
  return (
    <div className={cn("space-y-1.5", className)}>
      <label htmlFor={id} className="flex items-baseline gap-2 text-[0.9375rem] font-semibold text-ink">
        {label}
        {optional && <span className="text-[0.8125rem] font-normal text-ink-2">Optional</span>}
      </label>
      {children}
      {hint && <p id={`${id}-hint`} className="text-[0.8125rem] leading-snug text-ink-2">{hint}</p>}
    </div>
  );
}

function Step({ n, title, lead, optional, children, id }: {
  n: number; title: string; lead?: string; optional?: boolean; children: React.ReactNode; id: string;
}) {
  return (
    <section className="glass-elevated rounded-3xl p-5 sm:p-7" aria-labelledby={`${id}-h`}>
      <div className="mb-5 flex items-start gap-3.5">
        <span className="tnum grid size-8 shrink-0 place-items-center rounded-full bg-jade font-display text-sm font-bold text-white">{n}</span>
        <div>
          <h2 id={`${id}-h`} className="t-section">{title}{optional && <span className="ml-2 align-middle text-[0.8125rem] font-medium text-ink-2">Optional</span>}</h2>
          {lead && <p className="t-support mt-0.5">{lead}</p>}
        </div>
      </div>
      {children}
    </section>
  );
}

function UploadZone({ id, name, label, hint }: { id: string; name: string; label: string; hint: string }) {
  const [previews, setPreviews] = useState<{ url: string; name: string }[]>([]);
  useEffect(() => () => previews.forEach((p) => URL.revokeObjectURL(p.url)), [previews]);
  return (
    <div className="space-y-2">
      <label htmlFor={id} className="block text-[0.9375rem] font-semibold text-ink">{label}</label>
      <div className="relative rounded-2xl border-2 border-dashed border-jade/25 bg-white/45 p-4 transition-colors focus-within:border-jade-2 hover:border-jade/45">
        <input id={id} name={name} type="file" accept="image/png,image/jpeg,image/webp" multiple aria-describedby={`${id}-hint`}
          className="block w-full text-[0.875rem] text-ink-2 file:mr-3 file:min-h-10 file:rounded-[10px] file:border-0 file:bg-white file:px-3.5 file:font-semibold file:text-ink file:shadow-sm"
          onChange={(e) => setPreviews(Array.from(e.target.files ?? []).slice(0, 4).map((f) => ({ url: URL.createObjectURL(f), name: f.name })))} />
        <p id={`${id}-hint`} className="mt-2 text-[0.8125rem] text-ink-2">{hint}</p>
        {previews.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-2" aria-label={`${label} selected`}>
            {previews.map((p) => (
              <li key={p.url} className="overflow-hidden rounded-lg border border-white/80 bg-white shadow-sm">
                {/* eslint-disable-next-line @next/next/no-img-element -- local object URL preview */}
                <img src={p.url} alt={`Preview of ${p.name}`} className="h-16 w-20 object-cover" />
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/** Screenshot upload -> reviewable draft. Nothing is applied until the user clicks "Use these values". */
function ScreenshotImport({ onApply }: { onApply: (patch: Partial<FormState>) => void }) {
  const [consent, setConsent] = useState(false);
  const { enabled: humanOn, attach: humanAttach, ready: humanReady, failed: humanFailed, consume: humanConsume } =
    useHumanCheck(consent);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState<ExtractionDraft | null>(null);
  const [turnRoles, setTurnRoles] = useState<string[]>([]);
  const [err, setErr] = useState<string | null>(null);

  async function read(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    fd.set("consent_external_ai", consent ? "true" : "false");
    for (const key of ["listing_screenshots", "chat_screenshots", "photos"]) {
      for (const f of fd.getAll(key)) if (f instanceof File && f.size === 0) fd.delete(key);
    }
    if (consent && !humanReady) {
      setErr("Please complete the verification check first.");
      return;
    }
    setBusy(true); setErr(null); setDraft(null);
    try {
      const d = await api.extract(fd, consent ? humanConsume() : undefined);
      setDraft(d);
      // Model speaker guesses are NOT pre-applied: every message starts as "Not sure" until the user chooses
      // (review M6 — otherwise a LOW-confidence guess would become a high-confidence "Landlord:" label).
      setTurnRoles(d.conversation_turns.map(() => "UNKNOWN"));
    } catch (x) {
      setErr(x instanceof ApiError ? x.message : "Could not read the screenshots.");
    } finally {
      setBusy(false);
    }
  }

  const conflicts = draft
    ? [...new Set(draft.fields.map((f) => f.name))].filter(
        (n) => new Set(draft.fields.filter((f) => f.name === n).map((f) => JSON.stringify(f.value))).size > 1,
      )
    : [];

  function apply() {
    if (!draft) return;
    const patch: Partial<FormState> = {};
    // Fields on which the screenshots disagree are NOT auto-filled (P-9): the user chooses them in the form.
    const val = (n: string) => (conflicts.includes(n) ? undefined : draft.fields.find((f) => f.name === n)?.value);
    const s = (v: unknown) => (v === undefined || v === null ? undefined : String(v));
    if (val("address")) patch.address = s(val("address"));
    if (val("rent_usd_per_month") !== undefined) patch.rent = s(val("rent_usd_per_month"));
    if (val("bedrooms") !== undefined) patch.bedrooms = s(val("bedrooms"));
    if (val("rental_type")) patch.rental_type = s(val("rental_type"));
    if (val("deposit_usd") !== undefined) patch.deposit = s(val("deposit_usd"));
    if (val("landlord_name")) patch.landlord_name = s(val("landlord_name"));
    if (val("landlord_role")) patch.claimed_role = s(val("landlord_role"));
    if (draft.conversation_turns.length) {
      const label = (r: string) => (r === "LANDLORD" ? "Landlord" : r === "STUDENT" ? "Me" : "Unknown");
      patch.messages_text = draft.conversation_turns.map((t, i) => `${label(turnRoles[i])}: ${t.content}`).join("\n");
      patch.messages_source = "FULL_CONVERSATION";
    }
    onApply(patch);
  }

  return (
    <div className="space-y-4" data-testid="screenshot-import">
      <form onSubmit={read} className="space-y-4">
        <div className="grid gap-4 md:grid-cols-3">
          <UploadZone id="ls" name="listing_screenshots" label="Listing screenshots" hint="The ad: price, address, details." />
          <UploadZone id="cs" name="chat_screenshots" label="Chat screenshots" hint="Messages with the landlord." />
          <UploadZone id="ph" name="photos" label="Listing photos" hint="Kept for your records; reverse search is not available." />
        </div>
        <div className="rounded-2xl border border-mist bg-mist/20 p-4">
          <label className="flex items-start gap-3 text-[0.9375rem] text-ink">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1 size-4 accent-jade" />
            <span>
              I agree to send these images to Cloudflare Workers AI to read the text. Images are cleaned of metadata,
              processed in memory and not stored. Cover personal details (names, phone numbers, IDs) first.
            </span>
          </label>
          {consent && <BetaCodeField testId="beta-code-screenshots" />}
          {humanOn && <div ref={humanAttach} className="mt-3" data-testid="human-check-screenshots" />}
          {humanFailed && <p role="alert" className="mt-2 text-[0.875rem] text-risk">The verification check could not load. Untick AI reading or try again later.</p>}
        </div>
        <button type="submit" className="btn-glass" disabled={busy} data-testid="read-screenshots">
          {busy ? "Reading…" : "Read screenshots"}
        </button>
      </form>
      {err && <p role="alert" className="text-[0.9375rem] text-risk">{err}</p>}
      {draft && (
        <div className="glass-data enter space-y-3 rounded-2xl p-4 text-[0.9375rem]" data-testid="extraction-draft">
          <p className="text-ink">
            <strong>Status:</strong> {draft.status.replaceAll("_", " ").toLowerCase()} · {draft.images_processed} of{" "}
            {draft.images_received} image(s) read{draft.dropped_fields ? ` · ${draft.dropped_fields} unsupported value(s) discarded` : ""}
          </p>
          {draft.rejected_images.length > 0 && <p className="text-caution">Rejected: {draft.rejected_images.join("; ")}</p>}
          {draft.fields.length > 0 && (
            <ul className="divide-y divide-ink/8 rounded-xl border border-ink/8 bg-white/70">
              {draft.fields.map((f, i) => (
                <li key={i} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 px-3.5 py-2.5">
                  <span><strong className="capitalize">{f.name.replaceAll("_", " ")}:</strong> {String(f.value)}</span>
                  <span className="text-[0.8125rem] text-ink-2">from {f.source_ref}: “{f.source_text}” — unconfirmed</span>
                </li>
              ))}
            </ul>
          )}
          {conflicts.length > 0 && (
            <p className="tint-caution rounded-xl border px-3.5 py-2.5" role="status" data-testid="extraction-conflicts">
              The screenshots disagree on: {conflicts.map((n) => n.replaceAll("_", " ")).join(", ")}. These are not filled
              in automatically; choose the right value in the form.
            </p>
          )}
          {draft.conversation_turns.length > 0 && (
            <div className="space-y-2">
              <p className="font-semibold text-ink">Messages read from chat screenshots — check who wrote each one:</p>
              {draft.conversation_turns.map((t, i) => (
                <div key={t.id} className="flex items-start gap-2.5">
                  <select aria-label={`Speaker of message ${i + 1}`} className={cn(selectClass, "h-9 w-auto shrink-0 text-[0.8125rem]")} value={turnRoles[i]}
                    onChange={(e) => setTurnRoles((r) => r.map((x, j) => (j === i ? e.target.value : x)))}>
                    <option value="LANDLORD">Landlord</option><option value="STUDENT">Me</option><option value="UNKNOWN">Not sure</option>
                  </select>
                  <span className="pt-1.5">{t.content} <span className="text-[0.8125rem] text-ink-2">(model guess: {t.speaker.toLowerCase()})</span></span>
                </div>
              ))}
            </div>
          )}
          <ul className="list-disc pl-5 text-[0.875rem] text-ink-2">{draft.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
          {(draft.fields.length > 0 || draft.conversation_turns.length > 0) && (
            <button type="button" className="btn-primary" onClick={apply} data-testid="apply-extraction">Use these values (you can still edit them)</button>
          )}
        </div>
      )}
    </div>
  );
}

export function ListingForm({ loading, onSubmit }: {
  loading: boolean;
  onSubmit: (l: ListingInput, humanToken?: string) => void;
}) {
  const [f, setF] = useState<FormState>(EMPTY);
  const [clientError, setClientError] = useState<string | null>(null);
  const { enabled: humanOn, attach: humanAttach, ready: humanReady, failed: humanFailed, consume: humanConsume } =
    useHumanCheck(f.ai_consent);
  const set = (k: keyof FormState) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setF((s) => ({ ...s, [k]: e.target instanceof HTMLInputElement && e.target.type === "checkbox" ? e.target.checked : e.target.value }));
  const uid = useId();
  // Step 3 is optional: collapsed by default, but opened whenever it holds values (e.g. applied from screenshots).
  const [step3Toggled, setStep3Open] = useState(false);
  const step3HasValues = !!(f.landlord_name || f.deposit || f.payment_method || f.claimed_role !== "UNKNOWN" ||
    f.before_viewing || f.toured || f.confirmed || f.no_photos || f.not_contacted);
  const step3Open = step3Toggled || step3HasValues;

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const l = toListing(f);
    const has = l.listing_url || l.address || l.advertised_rent_usd || l.landlord_name || l.messages_text ||
      (l.payment_requests?.length ?? 0) > 0;
    if (!has) {
      setClientError("Add at least one of: listing link, address, rent, landlord name, messages or a payment request.");
      return;
    }
    if (f.ai_consent && !humanReady) {
      setClientError("Please complete the verification check first, or untick the AI check.");
      return;
    }
    setClientError(null);
    onSubmit(l, f.ai_consent ? humanConsume() : undefined);
  }

  return (
    <div className="space-y-5">
      <Step n={1} id="s1" title="Listing details" lead="Whatever you have — every field is optional, but more details mean more checks.">
        <div className="grid gap-4 md:grid-cols-6">
          <Field id="address" label="Property address" className="md:col-span-4" hint="Include the ZIP code. Only City of Boston records are checked.">
            <Input id="address" maxLength={200} placeholder="123 Example St, Boston, MA 02115" value={f.address} onChange={set("address")} aria-describedby="address-hint" />
          </Field>
          <Field id="zip_code" label="ZIP code" className="md:col-span-2">
            <Input id="zip_code" inputMode="numeric" pattern="\d{5}" maxLength={5} value={f.zip_code} onChange={set("zip_code")} />
          </Field>
          <Field id="rent" label="Monthly rent" className="md:col-span-2" hint="In US dollars.">
            <Input id="rent" type="number" min={1} max={100000} className="tnum" value={f.rent} onChange={set("rent")} aria-describedby="rent-hint" />
          </Field>
          <Field id="rental_type" label="Rental type" className="md:col-span-2">
            <select id="rental_type" className={selectClass} value={f.rental_type} onChange={set("rental_type")}>
              {RENTAL_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>
          <Field id="bedrooms" label="Bedrooms" className="md:col-span-1">
            <Input id="bedrooms" type="number" min={0} max={10} value={f.bedrooms} onChange={set("bedrooms")} />
          </Field>
          <Field id="utilities" label="Utilities included?" className="md:col-span-1">
            <select id="utilities" className={selectClass} value={f.utilities} onChange={set("utilities")}>
              <option value="">Not sure</option><option value="yes">Yes</option><option value="no">No</option>
            </select>
          </Field>
          <Field id="listing_url" label="Listing link" optional className="md:col-span-6" hint="Saved as text only — we do not open the link.">
            <Input id="listing_url" type="url" maxLength={2048} placeholder="https://…" value={f.listing_url} onChange={set("listing_url")} aria-describedby="listing_url-hint" />
          </Field>
        </div>
      </Step>

      <Step n={2} id="s2" title="Screenshots and messages" lead="Paste the conversation, or let AI read screenshots (optional, with your consent).">
        <div className="space-y-6">
          <ScreenshotImport onApply={(patch) => setF((s) => ({ ...s, ...patch }))} />
          <div className="grid gap-4 md:grid-cols-3">
            <div className="space-y-1.5 md:col-span-2">
              <label htmlFor="messages_text" className="block text-[0.9375rem] font-semibold text-ink">Messages from the landlord</label>
              <Textarea id="messages_text" rows={6} maxLength={20000} value={f.messages_text} onChange={set("messages_text")}
                aria-describedby="messages-hint" placeholder={"Landlord: The apartment is available…\nMe: Can I see it first?"} />
              <p id="messages-hint" className="text-[0.8125rem] leading-snug text-ink-2">
                Start lines with “Landlord:” or “Me:” so your own messages are never mistaken for the landlord’s. Remove
                passwords, ID numbers and bank details first.
              </p>
            </div>
            <Field id="messages_source" label="Who wrote these messages?">
              <select id="messages_source" className={selectClass} value={f.messages_source} onChange={set("messages_source")}>
                <option value="UNKNOWN">Not sure / mixed without labels</option>
                <option value="LANDLORD_ONLY">Only the landlord</option>
                <option value="FULL_CONVERSATION">Both of us (lines are labelled)</option>
              </select>
            </Field>
          </div>
        </div>
      </Step>

      <details className="glass-elevated group rounded-3xl" open={step3Open} onToggle={(e) => setStep3Open((e.target as HTMLDetailsElement).open)}>
        <summary className="flex min-h-20 items-center gap-3.5 p-5 sm:px-7">
          <span className="tnum grid size-8 shrink-0 place-items-center rounded-full bg-jade font-display text-sm font-bold text-white">3</span>
          <span className="flex-1">
            <span className="t-section block">The landlord and payment <span className="ml-1 align-middle text-[0.8125rem] font-medium text-ink-2">Optional</span></span>
            <span className="t-support block">Who you are dealing with, what they asked for, and what you have already done.</span>
          </span>
          <svg className="chevron shrink-0 text-ink-2" width="18" height="18" viewBox="0 0 16 16" aria-hidden>
            <path d="m6 3.5 4.5 4.5L6 12.5" stroke="currentColor" strokeWidth="1.7" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </summary>
        <div className="grid gap-4 px-5 pb-6 sm:px-7 md:grid-cols-2">
          <Field id="landlord_name" label="Landlord or agent name"><Input id="landlord_name" maxLength={120} value={f.landlord_name} onChange={set("landlord_name")} /></Field>
          <Field id="claimed_role" label="They say they are the…">
            <select id="claimed_role" className={selectClass} value={f.claimed_role} onChange={set("claimed_role")}>
              {ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>
          <Field id="deposit" label="Deposit asked (USD)"><Input id="deposit" type="number" min={0} max={100000} className="tnum" value={f.deposit} onChange={set("deposit")} /></Field>
          <Field id="payment_method" label="Payment they asked for">
            <select id="payment_method" className={selectClass} value={f.payment_method} onChange={set("payment_method")}>
              {PAY_METHODS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>
          <Field id="before_viewing" label="Before you could see the place?">
            <select id="before_viewing" className={selectClass} value={f.before_viewing} onChange={set("before_viewing")}>
              <option value="">Not sure</option><option value="yes">Yes</option><option value="no">No</option>
            </select>
          </Field>
          <Field id="toured" label="Have you toured it in person?">
            <select id="toured" className={selectClass} value={f.toured} onChange={set("toured")}>
              <option value="">Not yet / not sure</option><option value="yes">Yes</option><option value="no">No</option>
            </select>
          </Field>
          <Field id="confirmed" label="Confirmed with the owner/manager using contact details you found yourself?" className="md:col-span-2"
            hint="We record your answer, but SubletShield cannot verify it.">
            <select id="confirmed" className={selectClass} value={f.confirmed} onChange={set("confirmed")} aria-describedby="confirmed-hint">
              <option value="">Not yet / not sure</option><option value="yes">Yes</option><option value="no">No</option>
            </select>
          </Field>
          <label className="flex min-h-11 items-center gap-3 text-[0.9375rem] text-ink"><input type="checkbox" className="size-4 accent-jade" checked={f.no_photos} onChange={set("no_photos")} /> The listing has no photos</label>
          <label className="flex min-h-11 items-center gap-3 text-[0.9375rem] text-ink"><input type="checkbox" className="size-4 accent-jade" checked={f.not_contacted} onChange={set("not_contacted")} /> I haven&apos;t contacted the landlord yet</label>
        </div>
      </details>

      <Step n={4} id="s4" title="Review and run the check">
        <form onSubmit={submit} className="space-y-4" aria-describedby={`${uid}-privacy`}>
          <div className="rounded-2xl border border-mist bg-mist/20 p-4 text-[0.9375rem] text-ink" data-testid="ai-consent-box">
            <label className="flex items-start gap-3">
              <input type="checkbox" className="mt-1 size-4 accent-jade" checked={f.ai_consent} onChange={set("ai_consent")} data-testid="ai-consent" />
              <span>
                <strong>Optional AI check:</strong> send the pasted messages to <strong>Cloudflare Workers AI</strong> (an
                external provider) for a contextual review of warning signs. Emails, phone numbers, ID and account numbers
                are removed automatically first, but this removal is not perfect. Nothing is stored by SubletShield.
                Without this, only rule-based checks run and the conversation result stays “Not verified”.
              </span>
            </label>
            {f.ai_consent && <BetaCodeField testId="beta-code-analysis" />}
            {humanOn && <div ref={humanAttach} className="mt-3" data-testid="human-check-analysis" />}
            {humanFailed && <p role="alert" className="mt-2 text-[0.875rem] text-risk">The verification check could not load. Untick the AI check or try again later.</p>}
          </div>
          <div className="rounded-2xl bg-white/55 p-4 text-[0.9375rem] text-ink" id={`${uid}-privacy`}>
            <p><strong>Privacy:</strong> your input is analysed in memory and not stored. Results are an automated risk screening, not legal advice or a verdict about any person.</p>
            <label className="mt-3 flex items-start gap-3">
              <input type="checkbox" required className="mt-1 size-4 accent-jade" checked={f.ack} onChange={set("ack")} />
              <span>I understand this is a limited preview and that no result guarantees a listing is safe.</span>
            </label>
          </div>
          {clientError && (
            <Alert variant="destructive" data-testid="error"><AlertTitle>Check the form</AlertTitle><AlertDescription>{clientError}</AlertDescription></Alert>
          )}
          <button type="submit" className="btn-primary w-full sm:w-auto sm:px-8" disabled={loading} data-testid="run-listing">
            {loading ? "Checking…" : "Check this listing"}
          </button>
        </form>
      </Step>
    </div>
  );
}
