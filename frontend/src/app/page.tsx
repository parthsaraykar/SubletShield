import Link from "next/link";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const CHECKS = [
  {
    title: "Property records",
    body: "Does the address exist in Boston property records? Housing-code records are shown separately — they are about the building, not fraud.",
  },
  {
    title: "Landlord authorization",
    body: "Is the person's role consistent with ownership records? A matching name alone never counts as proof, because scammers copy names from public records.",
  },
  {
    title: "Rent comparison",
    body: "Is the rent far below a comparable benchmark for the same type of rental? Low rent is a warning sign, never proof.",
  },
  {
    title: "Photo reuse",
    body: "Do the listing photos appear elsewhere with a different address? If photo search is unavailable, we say so instead of guessing.",
  },
  {
    title: "Conversation red flags",
    body: "Requests for gift cards, crypto or wire transfers, payment before a viewing, keys by mail, no lease — explained with official consumer guidance.",
  },
];

export default function Home() {
  return (
    <div className="space-y-16">
      <section className="space-y-5 pt-6">
        <p className="text-sm font-semibold uppercase tracking-wider text-primary">Check Before You Rent</p>
        <h1 className="max-w-3xl text-4xl font-bold tracking-tight md:text-5xl">
          Spot rental scams before you send a deposit.
        </h1>
        <p className="max-w-2xl text-lg text-muted-foreground">
          SubletShield screens a Boston listing — the address, the rent, the photos and what the landlord is saying —
          and tells you which warning signs it found, what it could not check, and what to ask next.
        </p>
        <div className="flex flex-wrap gap-3">
          <Link
            href="/analyze/"
            className="rounded-md bg-primary px-5 py-2.5 font-medium text-primary-foreground hover:bg-primary/90"
          >
            Check a listing
          </Link>
          <Link href="/analyze/" className="rounded-md border bg-white px-5 py-2.5 font-medium hover:bg-muted">
            See an example report
          </Link>
          <Link href="/ask/" className="rounded-md border bg-white px-5 py-2.5 font-medium hover:bg-muted">
            Ask a rental question
          </Link>
        </div>
        <p className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-950">
          Early preview: Boston property and housing-condition records, HUD rent benchmarks and the conversation
          rules run on real data. AI screenshot reading and message analysis run only with your consent. Photo
          reverse-search is not available yet and shows as “Not verified”.
        </p>
      </section>

      <section id="how" className="space-y-5">
        <h2 className="text-2xl font-bold tracking-tight">Five checks, one clear report</h2>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {CHECKS.map((c, i) => (
            <Card key={c.title}>
              <CardHeader>
                <CardTitle className="text-base">
                  <span className="mr-2 text-primary">{i + 1}.</span>
                  {c.title}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">{c.body}</CardContent>
            </Card>
          ))}
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {[
            ["Checks passed", "No warning signs in the checks we could run — still view in person and sign a lease first.", "border-emerald-300 bg-emerald-50"],
            ["Caution", "Warning signs, or important things we could not verify. Get answers before paying.", "border-amber-300 bg-amber-50"],
            ["Likely scam", "Strong scam warning signs. Do not send money. This is a risk assessment, not an accusation.", "border-red-300 bg-red-50"],
          ].map(([t, b, cls]) => (
            <div key={t} className={`rounded-lg border-2 p-4 text-sm ${cls}`}>
              <p className="font-semibold">{t}</p>
              <p className="mt-1">{b}</p>
            </div>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">
          Verdicts come from fixed, published rules applied to the evidence — not from an AI&apos;s opinion. Missing or
          failed checks are always shown as “Not verified”, never as passed.
        </p>
      </section>

      <section id="privacy" className="space-y-3">
        <h2 className="text-2xl font-bold tracking-tight">Privacy</h2>
        <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
          <li>You can use SubletShield without an account.</li>
          <li>What you paste is analysed in memory and is not stored.</li>
          <li>Please remove passwords, full ID numbers and bank details before pasting messages.</li>
        </ul>
      </section>

      <section className="space-y-3">
        <h2 className="text-2xl font-bold tracking-tight">Official resources</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <a className="underline" href="https://consumer.ftc.gov/articles/rental-listing-scams" target="_blank" rel="noreferrer noopener">
              FTC: Rental Listing Scams
            </a>
          </li>
          <li>
            Report fraud to the FTC at{" "}
            <a className="underline" href="https://reportfraud.ftc.gov/" target="_blank" rel="noreferrer noopener">
              ReportFraud.ftc.gov
            </a>
          </li>
          <li>
            <a className="underline" href="https://data.boston.gov/" target="_blank" rel="noreferrer noopener">
              Analyze Boston (City of Boston open data)
            </a>
          </li>
        </ul>
      </section>
    </div>
  );
}
