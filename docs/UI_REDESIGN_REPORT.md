# Pearl Glass UI redesign report (2026-12-11)

- **Branch:** `redesign/pearl-glass`.
- **Production rollback point:** `main`, Pages build `f0923f8`. The live production frontend was **not** replaced.
- **Backend, risk rules and API contracts:** unchanged.

## What changed
1. **Brand** (`BRAND_GUIDELINES.md`): the approved shield, home and doorway mark, a Manrope wordmark, monochrome marks, favicon, app icon, Apple touch icon and a 1200×630 social card.
2. **Design system** (`DESIGN_SYSTEM.md`): exact palette tokens, typography scale, glass surfaces with opaque fallbacks, semantic tints, motion tokens and print styles.
3. **Application shell:** CSS-only ambient light on every route, a floating glass navigation bar with an accessible mobile menu, a skip link and a concise footer.
4. **Report** (highest priority):
   - **Verdict header:** the backend's verdict and headline, the explanation's opening and the most important finding (both from typed indicators), and one action from `next_actions`.
   - **Then:** other findings, five compact check rows with expandable evidence, and a rent comparison with true-to-scale bars, drawn only when the backend actually compared.
   - **After that:** next steps and landlord questions, an honest coverage meter, and detailed evidence in disclosures.
   - No probabilities. Unavailable checks stay visible as "Not verified".
5. **Workspace:** "Check your rental. / Start with what you know.", four stages mapped to the real form:
   - listing details;
   - screenshots and messages, with upload zones and previews;
   - landlord and payment, optional, collapsed unless it holds values;
   - review and run, with consent, beta code, Turnstile and the acknowledgement unchanged.

   Conflicting extracted values are never auto-filled. Errors keep input.
6. **Home page:** an asymmetric editorial hero with the approved copy, a floating report preview **explicitly labelled as an illustration**, three ruled steps, an honest sources section (no endorsement implied), and methodology, privacy and limits as disclosures.
7. **Assistant:** a glass guidance panel. The answer is framed from the response's own fields: a checked answer ("N of M statements supported"), or source excerpts with the real reason (AI not requested / temporarily unavailable / not fully supported). Citations are numbered and linked.
8. **States:**
   - an honest indeterminate loader with a real elapsed-seconds counter (the API returns one response, so there are no fake stages);
   - a recoverable error;
   - a quota-exhausted banner;
   - an AI-unavailable notice.

## Before / after
| Page | Before (production `f0923f8`) | After |
|---|---|---|
| Home | `docs/redesign/screenshots/01-landing-{desktop,mobile}.png` | `docs/redesign/after/01-home-{hero,full}-{desktop,mobile}.png` |
| Workspace | `02-analyze-form-*` | `02-workspace-*` |
| Report | `03-report-*` | `05-report-likely-scam-{top,full}-*`, `06-report-caution-{top,full}-*` |
| Ask | `04-ask-*` | `07-ask-excerpts-*` |
| Loading / error | — | `03-loading-*`, `04-error-*` |

Self-critique applied after each render:
- weak ambient light → strengthened;
- step numbers too pale → full jade-2;
- verdict tint too weak → semantic wash;
- the first finding duplicated → "Also found";
- long contradiction list → moved into detailed evidence;
- optional stage too long → collapsible;
- Markdown marks in excerpts → stripped.

**Note on screenshots:** the ambient layer is fixed to the viewport, so stitched full-page screenshots show light only behind the first screen. This is a capture artifact, not visible in use.

## Functional verification (fixture and deterministic data only; no AI inference used)
- **Playwright 32/32** (desktop and mobile Chromium):
  - the 15 existing functional tests: 3 updated for approved copy and flow ("Home starts with trust", "Proceed with caution", examples behind the "Try an example" tab);
  - 17 redesign tests: rent values and ratio equal the API's numbers; no comparison when rent wasn't compared; single `h1`; focus moves to the verdict; keyboard tabs; mobile menu; reduced motion; no overflow at 6 widths; axe on 4 pages.
- **Preserved test IDs and behaviours:** demo, live listing, validation, network error, speaker attribution, screenshot consent and conflicts, guidance, provenance, trace, AI consent default-off, report export.
- **Not exercised in these tests:** live AI responses (beta + Turnstile, human-only; `MANUAL_AI_VERIFICATION.md`).

## Performance (local static build vs current production, home, Chromium 1440×900)
- **Transfer:** 225 KB vs 201 KB (+24 KB, mainly Manrope + Inter).
- **Main thread, 5 idle seconds with the ambient animation running:** 27–32 ms vs 19 ms; 4 style recalcs, 1 layout. The animation is transform-only on the compositor.
- **Not measured:** GPU cost of the large blurs. Mitigations: clamped layer sizes, 3 fields only, reduced-motion fallback.

## Remaining defects and limits
- The native file-picker button keeps platform styling.
- No screen-reader or real-device testing.
- Turnstile renders Cloudflare's own widget.
- The illustrative home preview is static by design.
- The workspace is still long on mobile when every stage is opened.

## Preview and release
- **Preview:** a Pages branch deployment (not production) at `https://redesign-pearl-glass.subletshield.pages.dev`, once the API allow-list includes that origin.
- **Local preview:**
  ```sh
  cd backend && uv run uvicorn app.main:app --port 8765
  cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8765 npm run build && npx serve out -l 3000
  ```
- **Release:** after owner visual review, merge `redesign/pearl-glass` into `main` and redeploy Pages from `main`. Rollback is a redeploy of `f0923f8`.
