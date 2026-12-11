# Pearl Glass accessibility review (target WCAG 2.2 AA; 2026-12-11)

## Automated
- **axe-core 4 (`@axe-core/playwright`, dev-only)** with tags wcag2a/2aa/21a/21aa/22aa:
  - **0 serious or critical violations** on the home page, workspace, Ask, and a full demo report with a check expanded (`e2e/redesign.spec.ts`).
  - One violation found and fixed: invalid `<dl>` children in the rent comparison.

## Contrast (computed, WCAG relative luminance)
Worst case for glass = the surface composited over the darkest ambient light (mist `#B4CCE9`).

| Text / surface | Ratio | Result |
|---|---|---|
| Ink `#192A30` on any glass / bare background | 12.4–13.9 / 9.0 | AAA |
| Secondary `#53666A` on glass (.62 / .74 / .86) | 5.06 / 5.36 / 5.66 | AA |
| Secondary `#53666A` directly on the ambient background | **3.67** | **fail → fixed:** bare-background secondary text uses `#43555A` (4.75) |
| Small secondary text on the "Likely scam" verdict wash | 4.21 with `#53666A` | fixed with `#43555A` (5.45) |
| Jade link `#244D46` on glass / bare | 7.9 / 5.7 | AA |
| Status texts on semantic glass (risk / caution / passed / unknown) | 7.07 / 6.67 / 7.85 / 8.07 | AA |
| White on jade button | 9.44 | AAA |
| Step numbers (44 px bold) `#356B60` on bare background | 3.73 | AA large text (was 2.07 at 60% opacity: fixed) |

## Manual / scripted checks
| Area | Status | Evidence |
|---|---|---|
| Colour not the only signal | ✅ | every status has text and a distinct icon shape |
| Semantic headings | ✅ | one `h1` per page (the report verdict is an `h2`, which was a pre-existing two-`h1` issue); test |
| Keyboard: navigation, tabs, disclosures | ✅ | skip link; tabs with roving tabindex and arrow keys (test); native `<details>/<summary>` |
| Mobile menu | ✅ | button with `aria-expanded` / `aria-controls`, Escape closes (test) |
| Focus visible | ✅ | 2 px jade outline on `:focus-visible`; inputs add a sage ring |
| Focus management | ✅ | after a check finishes, focus moves to the verdict heading (test; this defect was found in review) |
| Status announcements | ✅ | loading `role=status` + `aria-live`, report `aria-live=polite`, errors `role=alert` |
| Form labels and hints | ✅ | every input labelled; hints linked with `aria-describedby`; optional fields marked "Optional" |
| Touch targets | ✅ | buttons and inputs ≥ 44 px; chips 40 px (WCAG 2.2 minimum 24 px) |
| Reduced motion | ✅ | ambient, float, entrance and indeterminate animations off (test) |
| Responsive (320/375/390/768/1024/1440) | ✅ | no horizontal overflow on home, workspace and report (6 tests) |
| New-tab links | ✅ | "(opens in a new tab)" for screen readers |

## Not verified
- A screen reader (VoiceOver or NVDA) was **not** used.
- Real devices were not tested (emulated viewports only).
- The Turnstile widget's own accessibility is Cloudflare's responsibility.
- Contrast is computed against the darkest ambient light, but the real background shifts slowly, and stitched full-page screenshots do not show every light position.
