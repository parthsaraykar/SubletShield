/**
 * SubletShield brand mark: a shield outline enclosing a home with a doorway (approved geometry, docs/BRAND_GUIDELINES.md).
 * Optical refinements: the strokes are centred on a 32x36 grid, round caps and joins throughout, and the doorway sits on
 * the house baseline so the mark reads at favicon size. `currentColor` lets one component serve the jade, ink and
 * monochrome (white / black) versions.
 */
export function BrandMark({ size = 28, title }: { size?: number; title?: string }) {
  return (
    <svg
      width={(size * 32) / 36}
      height={size}
      viewBox="0 0 32 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
    >
      <path
        d="M16 2.2 28.8 8.1v9.7c0 7-5.8 11.9-12.8 15.9C9 29.7 3.2 24.8 3.2 17.8V8.1Z"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinejoin="round"
      />
      <path
        d="m8.6 17.2 7.4-6.4 7.4 6.4M11.2 15.2v10.6h9.6V15.2M14.4 25.8v-6.1h3.2v6.1"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Primary horizontal lockup: mark + Manrope wordmark (tight, -0.02em tracking, semibold "Sublet" + bold "Shield"). */
export function Wordmark({ size = 26, className = "" }: { size?: number; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2.5 text-jade ${className}`}>
      <BrandMark size={size} />
      <span
        className="font-display text-[1.1875rem] leading-none text-ink"
        style={{ letterSpacing: "-0.022em", fontWeight: 600 }}
      >
        Sublet<span style={{ fontWeight: 800 }}>Shield</span>
      </span>
    </span>
  );
}
