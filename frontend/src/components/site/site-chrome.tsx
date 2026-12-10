import Link from "next/link";

export function SiteHeader() {
  return (
    <header className="border-b bg-white/80 backdrop-blur print:hidden">
      <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
        <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
          <span aria-hidden className="grid size-7 place-items-center rounded-md bg-primary text-sm text-primary-foreground">
            S
          </span>
          SubletShield
        </Link>
        <nav className="flex items-center gap-4 text-sm">
          <Link href="/#how" className="hidden text-muted-foreground hover:text-foreground sm:inline">
            How it works
          </Link>
          <Link href="/#privacy" className="hidden text-muted-foreground hover:text-foreground sm:inline">
            Privacy
          </Link>
          <Link href="/ask/" className="text-muted-foreground hover:text-foreground">
            Ask
          </Link>
          <Link
            href="/analyze/"
            className="rounded-md bg-primary px-3 py-1.5 font-medium text-primary-foreground hover:bg-primary/90"
          >
            Check a listing
          </Link>
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t bg-white print:hidden">
      <div className="mx-auto max-w-5xl space-y-2 px-4 py-6 text-xs text-muted-foreground">
        <p>
          SubletShield is an independent student project. It is not affiliated with the City of Boston, the FTC, HUD or
          any government agency, and it does not provide legal advice.
        </p>
        <p>No result guarantees that a listing is legitimate. A high-risk result is a risk assessment, not an accusation.</p>
      </div>
    </footer>
  );
}
