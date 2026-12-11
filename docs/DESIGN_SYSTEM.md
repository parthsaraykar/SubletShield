# Pearl Glass design system

Everything lives in `frontend/src/app/globals.css` (Tailwind v4, CSS-first) plus a few components. Light only.

## Tokens
| Group | Tokens |
|---|---|
| Colour | `--color-pearl, sage, mist, sand, ink, ink-2, ink-calm, jade, jade-2, passed, caution, risk, unknown` (Tailwind: `text-ink`, `bg-jade`, …). shadcn variables (`--primary`, `--border`, …) are mapped onto them |
| Typography | `--font-manrope` (display), `--font-inter` (body). Classes: `.t-hero`, `.t-title`, `.t-section`, `.t-lead`, `.t-body`, `.t-support`, `.tnum` |
| Radius | 8 / 10 (buttons, inputs) / 12 / 16 (panels) / 18 / 22 (verdict) / 28 px |
| Shadow | `--shadow-soft`, `--shadow-lift`, `--glass-highlight` (inner top highlight) |
| Glass | `--glass-bg` .62, `--glass-bg-elevated` .74, `--glass-bg-data` .86, `--glass-blur` 24 px, `--glass-border` |
| Motion | `--ease-out` cubic-bezier(.22,1,.36,1); `--dur-fast` 180 ms; `--dur-med` 260 ms; ambient 19–25 s |

## Surfaces
| Class | Use |
|---|---|
| `.glass` | Standard frosted panel (white 62%, 24 px blur, white border, inner highlight, soft shadow) |
| `.glass-elevated` | Forms, navigation, verdict, assistant (74%, lifted shadow) |
| `.glass-data` | Dense evidence: check rows, rent comparison, detailed evidence (86%) |
| `.glass-inset` | Recessed inputs |
| `.tint-passed / caution / risk / unknown / na` | Semantic glass (pale tint, strong text, border) |
| `.verdict-passed / caution / risk` | Verdict header wash over glass |

No `backdrop-filter`: all surfaces fall back to opaque white (`@supports`). Print: opaque white, no blur or shadows, all `<details>` opened before printing.

## Ambient environment
`AmbientBackground` (`src/components/site/ambient.tsx`):
- a pearl base;
- three blurred radial light fields (sage, mist, sand) drifting with transform-only keyframes (22 / 25 / 19 s, alternate);
- a veil and very faint SVG grain.

It sits fixed behind all routes and ignores pointer events. It is static under `prefers-reduced-motion` and hidden in print. Field sizes are clamped (`clamp(…, vmax, …)`) so tall or wide screens do not create giant layers.

## Components
| Component | File | Notes |
|---|---|---|
| `BrandMark`, `Wordmark` | `components/site/brand.tsx` | `currentColor` mark: jade, ink or mono |
| `SiteHeader`, `SiteFooter` | `components/site/site-chrome.tsx` | Floating glass nav. The mobile menu is a button disclosure (`aria-expanded`, `aria-controls`, Escape, closes on navigation); skip link; `aria-current` |
| `AmbientBackground` | `components/site/ambient.tsx` | see above |
| `StatusIcon` | `components/report/status-icon.tsx` | Shape-coded icons: check circle, triangle, octagon, dashed-circle question, dashed-circle dash |
| `ReportView` | `components/report/report-view.tsx` | Verdict header → other findings → five check rows → rent comparison → next steps and landlord questions → coverage → detailed evidence → actions |
| `AnalysisPanel`, `ListingForm` | `components/analyze/` | Tabs (arrow keys), 4 stages, `UploadZone` previews, honest `Loading` |
| `AssistantPanel` | `components/assistant/assistant-panel.tsx` | Answer framing from response fields |
| `BetaCodeField` | `components/site/beta-code-field.tsx` | Shown only after AI consent, when built with `NEXT_PUBLIC_AI_BETA=1` |
| Buttons | `.btn-primary`, `.btn-glass` (44 px targets); shadcn `Button` re-skinned | |
| Inputs | shadcn `Input` / `Textarea` re-skinned to `.glass-inset` (44 px) | |

## Status presentation (`lib/presentation.ts`)
| Status | Label | Icon | Tint |
|---|---|---|---|
| PASSED | Passed | check circle | passed |
| WARNING | Warning | triangle | caution |
| HIGH_RISK | High risk | octagon | risk |
| UNKNOWN | Not verified | dashed-circle "?" | unknown |
| NOT_APPLICABLE | Not applicable | dashed-circle "–" | neutral, dashed |

Verdicts: CHECKS_PASSED → "Checks passed", CAUTION → "Proceed with caution", LIKELY_SCAM → "Likely scam". These are wordings of the backend verdict, never new verdicts.
