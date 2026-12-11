"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Wordmark } from "@/components/site/brand";

const NAV = [
  { href: "/analyze/", label: "Investigate" },
  { href: "/ask/", label: "Ask SubletShield" },
  { href: "/#how", label: "How it works" },
];

export function SiteHeader() {
  const path = usePathname();
  // Open state is tied to the route it was opened on, so navigating closes the menu without an effect.
  const [openAt, setOpenAt] = useState<string | null>(null);
  const open = openAt !== null && openAt === path;
  const setOpen = (v: boolean | ((o: boolean) => boolean)) =>
    setOpenAt((typeof v === "function" ? v(open) : v) ? path : null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpenAt(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  const current = (href: string) => (href !== "/#how" && path?.startsWith(href.replace(/\/$/, "")) ? "page" : undefined);

  return (
    <header className="sticky top-0 z-40 px-3 pt-3 print:hidden sm:px-5 sm:pt-4">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2">
        Skip to content
      </a>
      <div className="glass-elevated mx-auto flex max-w-6xl items-center justify-between rounded-2xl !bg-white/[0.86] px-3 py-2 sm:px-4">
        <Link href="/" className="rounded-lg px-1 py-1" aria-label="SubletShield home">
          <Wordmark size={24} />
        </Link>
        <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} aria-current={current(n.href)}
              className="rounded-lg px-3 py-2 text-[0.9375rem] font-medium text-ink-calm transition-colors hover:bg-white/70 hover:text-ink aria-[current=page]:text-ink aria-[current=page]:bg-white/70">
              {n.label}
            </Link>
          ))}
          <Link href="/analyze/" className="btn-primary ml-2 !min-h-10 !px-4">Check a listing</Link>
        </nav>
        <button type="button" className="btn-glass !min-h-10 !px-3 md:hidden" aria-expanded={open} aria-controls="mobile-nav"
          onClick={() => setOpen((o) => !o)}>
          <span className="sr-only">{open ? "Close menu" : "Open menu"}</span>
          <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden>
            {open
              ? <path d="M5 5l10 10M15 5 5 15" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
              : <path d="M3 6h14M3 10h14M3 14h14" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />}
          </svg>
        </button>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label="Main" className="glass-elevated enter mx-auto mt-2 max-w-6xl rounded-2xl !bg-white/[0.92] p-2 md:hidden">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} aria-current={current(n.href)}
              className="block rounded-lg px-3 py-3 text-base font-medium text-ink hover:bg-white/70" onClick={() => setOpen(false)}>
              {n.label}
            </Link>
          ))}
          <Link href="/analyze/" className="btn-primary mt-1 w-full" onClick={() => setOpen(false)}>Check a listing</Link>
        </nav>
      )}
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-24 px-4 pb-10 print:hidden">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 border-t border-ink/10 pt-8 text-sm text-ink-calm md:flex-row md:items-start md:justify-between">
        <div className="space-y-2">
          <Wordmark size={20} />
          <p className="max-w-md">Home starts with trust. Know what you&apos;re renting before you send money.</p>
        </div>
        <div className="max-w-xl space-y-1.5">
          <p>
            SubletShield is an independent student project. It is not affiliated with the City of Boston, the FTC, HUD or
            any government agency, and it does not provide legal advice.
          </p>
          <p>No result guarantees that a listing is legitimate. A high-risk result is a risk assessment, not an accusation.</p>
        </div>
      </div>
    </footer>
  );
}
