"use client";

import { useState } from "react";
import { BetaCodeField } from "@/components/site/beta-code-field";
import { useHumanCheck } from "@/lib/turnstile";
import { ApiError, api, type ExtractionDraft, type ListingInput } from "@/lib/api";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const selectClass =
  "h-9 w-full rounded-md border border-input bg-white px-3 text-sm shadow-xs focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50";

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

function Field({ id, label, children, hint }: { id: string; label: string; children: React.ReactNode; hint?: string }) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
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
    <div className="space-y-3 rounded-lg border bg-white p-4" data-testid="screenshot-import">
      <p className="font-medium">Optional: read details from screenshots</p>
      <form onSubmit={read} className="space-y-3">
        <div className="grid gap-3 md:grid-cols-3">
          <Field id="ls" label="Listing screenshots"><input id="ls" name="listing_screenshots" type="file" accept="image/png,image/jpeg,image/webp" multiple className="text-sm" /></Field>
          <Field id="cs" label="Chat screenshots"><input id="cs" name="chat_screenshots" type="file" accept="image/png,image/jpeg,image/webp" multiple className="text-sm" /></Field>
          <Field id="ph" label="Listing photos"><input id="ph" name="photos" type="file" accept="image/png,image/jpeg,image/webp" multiple className="text-sm" /></Field>
        </div>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1" />
          <span>
            I agree to send these images to Cloudflare Workers AI to read the text. Images are cleaned of metadata,
            processed in memory and not stored. Cover personal details (names, phone numbers, IDs) first.
          </span>
        </label>
        {consent && <BetaCodeField testId="beta-code-screenshots" />}
        {humanOn && <div ref={humanAttach} data-testid="human-check-screenshots" />}
        {humanFailed && <p className="text-xs text-red-700">The verification check could not load. Untick AI reading or try again later.</p>}
        <Button type="submit" variant="outline" disabled={busy} data-testid="read-screenshots">
          {busy ? "Reading…" : "Read screenshots"}
        </Button>
      </form>
      {err && <p className="text-sm text-red-700">{err}</p>}
      {draft && (
        <div className="space-y-2 text-sm" data-testid="extraction-draft">
          <p>
            <strong>Status:</strong> {draft.status.replaceAll("_", " ").toLowerCase()} · {draft.images_processed} of{" "}
            {draft.images_received} image(s) read{draft.dropped_fields ? ` · ${draft.dropped_fields} unsupported value(s) discarded` : ""}
          </p>
          {draft.rejected_images.length > 0 && <p className="text-amber-800">Rejected: {draft.rejected_images.join("; ")}</p>}
          {draft.fields.length > 0 && (
            <ul className="space-y-1">
              {draft.fields.map((f, i) => (
                <li key={i}>
                  <strong>{f.name.replaceAll("_", " ")}:</strong> {String(f.value)}{" "}
                  <span className="text-muted-foreground">(from {f.source_ref}: “{f.source_text}” — unconfirmed)</span>
                </li>
              ))}
            </ul>
          )}
          {conflicts.length > 0 && (
            <p className="text-amber-800" role="status" data-testid="extraction-conflicts">
              The screenshots disagree on: {conflicts.map((n) => n.replaceAll("_", " ")).join(", ")}. These are not filled
              in automatically; choose the right value in the form.
            </p>
          )}
          {draft.conversation_turns.length > 0 && (
            <div className="space-y-1">
              <p className="font-medium">Messages read from chat screenshots — check who wrote each one:</p>
              {draft.conversation_turns.map((t, i) => (
                <div key={t.id} className="flex items-start gap-2">
                  <select aria-label={`Speaker of message ${i + 1}`} className="h-8 rounded border px-2 text-xs" value={turnRoles[i]}
                    onChange={(e) => setTurnRoles((r) => r.map((x, j) => (j === i ? e.target.value : x)))}>
                    <option value="LANDLORD">Landlord</option><option value="STUDENT">Me</option><option value="UNKNOWN">Not sure</option>
                  </select>
                  <span>{t.content} <span className="text-xs text-muted-foreground">(model guess: {t.speaker.toLowerCase()})</span></span>
                </div>
              ))}
            </div>
          )}
          <ul className="list-disc pl-5 text-muted-foreground">{draft.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
          {(draft.fields.length > 0 || draft.conversation_turns.length > 0) && (
            <Button type="button" onClick={apply} data-testid="apply-extraction">Use these values (you can still edit them)</Button>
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
      <ScreenshotImport onApply={(patch) => setF((s) => ({ ...s, ...patch }))} />
      <form onSubmit={submit} className="space-y-5">
        <div className="grid gap-4 md:grid-cols-2">
          <div className="md:col-span-2">
            <Field id="listing_url" label="Listing link" hint="Saved as text only — we do not open the link.">
              <Input id="listing_url" type="url" maxLength={2048} placeholder="https://…" value={f.listing_url} onChange={set("listing_url")} />
            </Field>
          </div>
          <Field id="address" label="Address" hint="Include the ZIP code or neighborhood; only City of Boston records are checked.">
            <Input id="address" maxLength={200} placeholder="123 Example St, Boston, MA 02115" value={f.address} onChange={set("address")} />
          </Field>
          <Field id="zip_code" label="ZIP code"><Input id="zip_code" inputMode="numeric" pattern="\d{5}" maxLength={5} value={f.zip_code} onChange={set("zip_code")} /></Field>
          <Field id="rent" label="Monthly rent (USD)"><Input id="rent" type="number" min={1} max={100000} value={f.rent} onChange={set("rent")} /></Field>
          <Field id="utilities" label="Utilities included in the rent?">
            <select id="utilities" className={selectClass} value={f.utilities} onChange={set("utilities")}>
              <option value="">Not sure</option><option value="yes">Yes</option><option value="no">No</option>
            </select>
          </Field>
          <Field id="bedrooms" label="Bedrooms in the unit"><Input id="bedrooms" type="number" min={0} max={10} value={f.bedrooms} onChange={set("bedrooms")} /></Field>
          <Field id="rental_type" label="Rental type">
            <select id="rental_type" className={selectClass} value={f.rental_type} onChange={set("rental_type")}>
              {RENTAL_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>
          <Field id="landlord_name" label="Landlord or agent name"><Input id="landlord_name" maxLength={120} value={f.landlord_name} onChange={set("landlord_name")} /></Field>
          <Field id="claimed_role" label="They say they are the…">
            <select id="claimed_role" className={selectClass} value={f.claimed_role} onChange={set("claimed_role")}>
              {ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>
          <div className="space-y-1.5 md:col-span-2">
            <Label htmlFor="messages_text">Messages from the landlord</Label>
            <Textarea id="messages_text" rows={6} maxLength={20000} value={f.messages_text} onChange={set("messages_text")}
              placeholder={"Landlord: The apartment is available…\nMe: Can I see it first?"} />
            <p className="text-xs text-muted-foreground">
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
          <Field id="deposit" label="Deposit asked (USD)"><Input id="deposit" type="number" min={0} max={100000} value={f.deposit} onChange={set("deposit")} /></Field>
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
          <Field id="confirmed" label="Confirmed with the owner/manager using contact details you found yourself?"
            hint="We record your answer, but SubletShield cannot verify it.">
            <select id="confirmed" className={selectClass} value={f.confirmed} onChange={set("confirmed")}>
              <option value="">Not yet / not sure</option><option value="yes">Yes</option><option value="no">No</option>
            </select>
          </Field>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.no_photos} onChange={set("no_photos")} /> The listing has no photos</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.not_contacted} onChange={set("not_contacted")} /> I haven&apos;t contacted the landlord yet</label>
        </div>
        <div className="rounded-md border border-sky-200 bg-sky-50/60 p-3 text-sm" data-testid="ai-consent-box">
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-1" checked={f.ai_consent} onChange={set("ai_consent")} data-testid="ai-consent" />
            <span>
              <strong>Optional AI check:</strong> send the pasted messages to <strong>Cloudflare Workers AI</strong> (an
              external provider) for a contextual review of warning signs. Emails, phone numbers, ID and account numbers
              are removed automatically first, but this removal is not perfect. Nothing is stored by SubletShield.
              Without this, only rule-based checks run and the conversation result stays “Not verified”.
            </span>
          </label>
          {f.ai_consent && <BetaCodeField testId="beta-code-analysis" />}
          {humanOn && <div ref={humanAttach} className="mt-2" data-testid="human-check-analysis" />}
          {humanFailed && <p className="mt-1 text-xs text-red-700">The verification check could not load. Untick the AI check or try again later.</p>}
        </div>
        <div className="rounded-md border bg-muted/40 p-3 text-sm">
          <p><strong>Privacy:</strong> your input is analysed in memory and not stored. Results are an automated risk screening, not legal advice or a verdict about any person.</p>
          <label className="mt-2 flex items-start gap-2">
            <input type="checkbox" required className="mt-1" checked={f.ack} onChange={set("ack")} />
            <span>I understand this is a limited preview and that no result guarantees a listing is safe.</span>
          </label>
        </div>
        {clientError && (
          <Alert variant="destructive" data-testid="error"><AlertTitle>Analysis failed</AlertTitle><AlertDescription>{clientError}</AlertDescription></Alert>
        )}
        <Button type="submit" disabled={loading} data-testid="run-listing">{loading ? "Analyzing…" : "Check this listing"}</Button>
      </form>
    </div>
  );
}
