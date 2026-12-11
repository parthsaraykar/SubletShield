# Frontend inventory for the UI redesign (2026-12-11, read-only survey; no redesign implemented)

Paths are relative to `frontend/`. Stack: Next.js App Router, static export (`trailingSlash`), Tailwind v4 configured in CSS only, shadcn/ui primitives (`radix-nova`).

## Routes
| Route | File | Contents |
|---|---|---|
| `/` | `src/app/page.tsx` | Hero + CTAs, "Early preview" note, five check cards, verdict explainers, privacy and official resources. Static |
| `/analyze/` | `src/app/analyze/page.tsx` | `AnalysisPanel` (demo / listing tabs, report) |
| `/ask/` | `src/app/ask/page.tsx` | `AssistantPanel` without report context |
| all | `src/app/layout.tsx` | Geist fonts, `SiteHeader`, `main.max-w-5xl`, `SiteFooter`; `themeColor #0f766e` |

## Components and functional contracts to preserve
- **`components/site/site-chrome.tsx`:** header nav and footer disclaimer. Both `print:hidden`. e2e checks "not affiliated with the City of Boston".
- **`components/analyze/analysis-panel.tsx`:** tablist (demo / listing), demo radios, `Availability` details, loading / error / report. Test IDs: `run-demo`, `availability`, `loading`, `error`.
- **`components/analyze/listing-form.tsx`:** `ScreenshotImport` and `ListingForm`.
  - Test IDs: `screenshot-import`, `read-screenshots`, `extraction-draft`, `extraction-conflicts` (P-9), `apply-extraction`, `human-check-screenshots`, `ai-consent-box`, `ai-consent`, `beta-code-analysis`, `beta-code-screenshots`, `human-check-analysis`, `error`, `run-listing`.
- **`components/report/report-view.tsx`:**
  - Test IDs: `report`, `demo-banner`, `preview-banner`, `quota-banner`, `ai-unavailable`, `verdict`, `verdict-label`, `verdict-headline`, `explanation-source`, `completeness`, `check-{PROPERTY|LANDLORD|RENT|IMAGE|CONVERSATION}`, `status-badge`, `provenance`, `user-reported`, `turns`, `contradictions`, `questions`, `next-actions`, `missing`, `fired-rules`, `citations`, `guidance`, `trace`, `limitations`, `download-report`.
- **`components/assistant/assistant-panel.tsx`:** optional `report` prop. Test IDs: `assistant`, `assistant-question`, `assistant-consent`, `beta-code-assistant`, `human-check-assistant`, `assistant-ask`, `assistant-answer`, `assistant-mode`, `assistant-verified`, `assistant-citations`, `assistant-trace`.
- **`components/site/beta-code-field.tsx`** (P-4): shown next to each AI consent when built with `NEXT_PUBLIC_AI_BETA=1`.
- **`lib/presentation.ts`:** `STATUS` / `VERDICT` maps (label, icon, class). Keep the wording "Not verified" and the "not a probability" note.
- **e2e selectors the tests rely on:**
  - the tab /Check a listing/;
  - radios /Overseas 'owner'/, /Summer room sublet/, /Verified owner/ (titles come from the backend);
  - labels "Address", "Messages from the landlord", "Who wrote these messages?", "Listing link", "Listing screenshots";
  - checkboxes /limited preview/ and /send these images to Cloudflare/;
  - `[data-slot=card-title]` on the landing page.

## API dependencies (`src/lib/api.ts`)
- Base URL: `NEXT_PUBLIC_API_BASE_URL`.
- Timeouts: 90 s by default, 170 s for analyze / extract / ask.
- Headers: `x-turnstile-token` (one per request), `x-beta-access` (sessionStorage).
- Calls:
  - `GET /ready`
  - `GET /api/v1/demo-scenarios`
  - `POST /api/v1/extractions` (FormData)
  - `POST /api/v1/analyses`
  - `POST /api/v1/assistant`
- Types: generated `src/lib/api-types.ts`.
- Errors: `ApiError{code,status,requestId,fields}`.
- Turnstile: `src/lib/turnstile.ts` (`useHumanCheck`: explicit render, single-use `consume()`, `failed` if the script cannot load).

## Loading and error states
- **Real request states:**
  - analysis `loading` (button text and a `role=status` line; the wake-up hint is static text);
  - screenshot `busy`;
  - assistant `busy`;
  - the error Alert with field list and request ID.
- **Client checks:** empty listing and the human check, in the same `error` Alert, now titled "Check the form" (P-13).
- **Silent cases:** if `/ready` fails, the availability panel is just hidden. Turnstile-load and screenshot errors are plain `<p>` without `role=alert`.
- **Progress:** there is no per-stage progress UI. A redesign must not invent one; if added, it must use real stage events.

## Design tokens
- `src/app/globals.css`: oklch CSS variables (`--primary` teal, navy foreground, off-white background, destructive, charts).
- Radius: `--radius: 0.625rem` with derived sizes.
- Fonts: Geist / Geist Mono.
- A `dark` variant is declared but there is no dark palette.
- Status colours are hard-coded Tailwind classes (emerald / amber / red / slate / violet / sky), not tokens.

## Accessibility issues to fix in the redesign
1. Tablist without `aria-controls` / tabpanel or arrow-key handling.
2. Two `h1` elements after a report (`verdict-headline`).
3. Card titles are `div`s.
4. Focus is not moved to the result or the error (scroll only).
5. Field hints are not linked with `aria-describedby`; no `aria-invalid`.
6. Some error text has no `role=alert`.
7. No skip link.
8. "How it works" / "Privacy" nav links are hidden on mobile.
9. `target=_blank` links without a cue.
10. Possible low contrast with `opacity-70/80` text on verdict backgrounds (unverified).

## Mobile constraints
- Grids collapse below `md`.
- The header has no `flex-wrap`.
- `whitespace-nowrap` on Button / Badge risks clipping long labels.
- Long URLs, excerpts and `code` have no `break-words`.
- Fixed `h-9` selects.
- The production check found no horizontal overflow on the demo report (Pixel 7).
