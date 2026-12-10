"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, api, type AnalysisReport, type DemoScenarioInfo, type ListingInput } from "@/lib/api";
import { ReportView } from "@/components/report/report-view";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

type Mode = "demo" | "listing";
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

function triState(v: FormDataEntryValue | null): boolean | null {
  return v === "yes" ? true : v === "no" ? false : null;
}

function buildListing(fd: FormData): ListingInput {
  const str = (k: string) => {
    const v = String(fd.get(k) ?? "").trim();
    return v === "" ? null : v;
  };
  const num = (k: string) => (str(k) === null ? null : Number(str(k)));
  const method = str("payment_method");
  return {
    listing_url: str("listing_url"),
    address: str("address"),
    zip_code: str("zip_code"),
    advertised_rent_usd: num("rent"),
    rental_type: (str("rental_type") ?? "UNSPECIFIED") as ListingInput["rental_type"],
    bedrooms: num("bedrooms"),
    landlord_name: str("landlord_name"),
    claimed_role: (str("claimed_role") ?? "UNKNOWN") as ListingInput["claimed_role"],
    messages_text: str("messages_text"),
    payment_requests: method
      ? [
          {
            method: method as NonNullable<ListingInput["payment_requests"]>[number]["method"],
            purpose: "OTHER",
            requested_before_viewing: triState(fd.get("before_viewing")),
          },
        ]
      : [],
    listing_has_photos: fd.get("no_photos") === "on" ? false : null,
    landlord_contacted: fd.get("not_contacted") === "on" ? false : null,
    verification_steps: {
      toured_in_person: triState(fd.get("toured")),
      owner_confirmed_independently: triState(fd.get("confirmed")),
    },
  };
}

export function AnalysisPanel() {
  const [mode, setMode] = useState<Mode>("demo");
  const [scenarios, setScenarios] = useState<DemoScenarioInfo[] | null>(null);
  const [scenarioError, setScenarioError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [report, setReport] = useState<AnalysisReport | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api
      .demoScenarios()
      .then((s) => {
        setScenarios(s);
        if (s.length) setSelected(s[0].id);
      })
      .catch((e: ApiError) => setScenarioError(e.message));
  }, []);

  async function run(body: Parameters<typeof api.analyze>[0]) {
    setLoading(true);
    setError(null);
    setReport(null);
    try {
      const r = await api.analyze(body);
      setReport(r);
      setTimeout(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError("Unexpected error.", "client_error", null));
    } finally {
      setLoading(false);
    }
  }

  function onListingSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const listing = buildListing(fd);
    const hasContent =
      listing.listing_url || listing.address || listing.advertised_rent_usd || listing.landlord_name ||
      listing.messages_text || (listing.payment_requests?.length ?? 0) > 0;
    if (!hasContent) {
      setError(
        new ApiError(
          "Add at least one of: listing link, address, rent, landlord name, messages or a payment request.",
          "client_validation",
          null,
        ),
      );
      return;
    }
    void run({ listing });
  }

  return (
    <div className="space-y-8">
      <div role="tablist" aria-label="Analysis type" className="inline-flex rounded-lg border bg-white p-1">
        {(
          [
            ["demo", "Try a demo scenario"],
            ["listing", "Check a listing (limited preview)"],
          ] as const
        ).map(([m, label]) => (
          <button
            key={m}
            role="tab"
            type="button"
            aria-selected={mode === m}
            onClick={() => setMode(m)}
            className={cn(
              "rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
              mode === m ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {mode === "demo" ? (
        <Card>
          <CardHeader>
            <CardTitle>Demonstration scenarios</CardTitle>
            <CardDescription>
              Each scenario uses fictional, pre-built data to show how a report works. Nothing real is checked.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {scenarioError && (
              <Alert variant="destructive">
                <AlertTitle>Could not load demo scenarios</AlertTitle>
                <AlertDescription>{scenarioError}</AlertDescription>
              </Alert>
            )}
            {scenarios === null && !scenarioError && <p className="text-sm text-muted-foreground">Loading scenarios…</p>}
            <fieldset className="space-y-2">
              <legend className="sr-only">Choose a scenario</legend>
              {scenarios?.map((s) => (
                <label
                  key={s.id}
                  className={cn(
                    "flex cursor-pointer gap-3 rounded-lg border bg-white p-3 text-sm",
                    selected === s.id && "border-primary ring-2 ring-primary/20",
                  )}
                >
                  <input
                    type="radio"
                    name="scenario"
                    value={s.id}
                    checked={selected === s.id}
                    onChange={() => setSelected(s.id)}
                    className="mt-1 accent-[var(--primary)]"
                  />
                  <span>
                    <span className="block font-medium">{s.title}</span>
                    <span className="text-muted-foreground">{s.description}</span>
                  </span>
                </label>
              ))}
            </fieldset>
            <Button
              onClick={() => void run({ demo_scenario: selected })}
              disabled={!selected || loading}
              data-testid="run-demo"
            >
              {loading ? "Analyzing…" : "Run demo analysis"}
            </Button>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Check a listing</CardTitle>
            <CardDescription>
              Limited preview: today only the conversation check and your own answers about the landlord are used.
              Property records, rent benchmarks and photo search are not connected yet and will show as “Not
              verified”. Fill in whatever
              you have — every field is optional.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={onListingSubmit} className="space-y-5" noValidate={false}>
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-1.5 md:col-span-2">
                  <Label htmlFor="listing_url">Listing link</Label>
                  <Input id="listing_url" name="listing_url" type="url" maxLength={2048} placeholder="https://…" />
                  <p className="text-xs text-muted-foreground">Saved as text only — we do not open the link yet.</p>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="address">Address</Label>
                  <Input id="address" name="address" maxLength={200} placeholder="123 Example St, Boston, MA" />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="zip_code">ZIP code</Label>
                  <Input id="zip_code" name="zip_code" inputMode="numeric" pattern="\d{5}" maxLength={5} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="rent">Monthly rent (USD)</Label>
                  <Input id="rent" name="rent" type="number" min={1} max={100000} step="1" />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="bedrooms">Bedrooms in the unit</Label>
                  <Input id="bedrooms" name="bedrooms" type="number" min={0} max={10} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="rental_type">Rental type</Label>
                  <select id="rental_type" name="rental_type" className={selectClass} defaultValue="UNSPECIFIED">
                    {RENTAL_TYPES.map(([v, l]) => (
                      <option key={v} value={v}>
                        {l}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="landlord_name">Landlord or agent name</Label>
                  <Input id="landlord_name" name="landlord_name" maxLength={120} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="claimed_role">They say they are the…</Label>
                  <select id="claimed_role" name="claimed_role" className={selectClass} defaultValue="UNKNOWN">
                    {ROLES.map(([v, l]) => (
                      <option key={v} value={v}>
                        {l}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5 md:col-span-2">
                  <Label htmlFor="messages_text">Messages from the landlord</Label>
                  <Textarea
                    id="messages_text"
                    name="messages_text"
                    rows={6}
                    maxLength={20000}
                    placeholder="Paste the conversation. Remove passwords, full ID numbers or bank details first."
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="payment_method">Payment they asked for</Label>
                  <select id="payment_method" name="payment_method" className={selectClass} defaultValue="">
                    {PAY_METHODS.map(([v, l]) => (
                      <option key={v} value={v}>
                        {l}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="before_viewing">Before you could see the place?</Label>
                  <select id="before_viewing" name="before_viewing" className={selectClass} defaultValue="">
                    <option value="">Not sure</option>
                    <option value="yes">Yes</option>
                    <option value="no">No</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="toured">Have you toured it in person?</Label>
                  <select id="toured" name="toured" className={selectClass} defaultValue="">
                    <option value="">Not yet / not sure</option>
                    <option value="yes">Yes</option>
                    <option value="no">No</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="confirmed">Confirmed with the owner/manager using contact details you found yourself?</Label>
                  <select id="confirmed" name="confirmed" className={selectClass} defaultValue="">
                    <option value="">Not yet / not sure</option>
                    <option value="yes">Yes</option>
                    <option value="no">No</option>
                  </select>
                </div>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" name="no_photos" /> The listing has no photos
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" name="not_contacted" /> I haven&apos;t contacted the landlord yet
                </label>
              </div>
              <div className="rounded-md border bg-muted/40 p-3 text-sm">
                <p>
                  <strong>Privacy:</strong> your input is analysed in memory and not stored. Results are an automated
                  risk screening, not legal advice or a verdict about any person.
                </p>
                <label className="mt-2 flex items-start gap-2">
                  <input type="checkbox" name="ack" required className="mt-1" />
                  <span>I understand this is a limited preview and that no result guarantees a listing is safe.</span>
                </label>
              </div>
              <Button type="submit" disabled={loading} data-testid="run-listing">
                {loading ? "Analyzing…" : "Check this listing"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {loading && (
        <p role="status" className="text-sm text-muted-foreground" data-testid="loading">
          Analyzing… (the first request after a quiet period can take up to a minute while the server wakes up)
        </p>
      )}
      {error && (
        <Alert variant="destructive" data-testid="error">
          <AlertTitle>Analysis failed</AlertTitle>
          <AlertDescription>
            <p>{error.message}</p>
            {error.fields.length > 0 && (
              <ul className="mt-1 list-disc pl-5">
                {error.fields.map((f, i) => (
                  <li key={i}>
                    {f.field || "request"}: {f.message}
                  </li>
                ))}
              </ul>
            )}
            {error.requestId && <p className="mt-1 text-xs">Reference: {error.requestId}</p>}
          </AlertDescription>
        </Alert>
      )}
      <div ref={resultRef}>{report && <ReportView report={report} />}</div>
    </div>
  );
}
