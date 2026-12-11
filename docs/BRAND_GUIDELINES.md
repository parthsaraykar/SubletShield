# SubletShield brand guidelines (Pearl Glass, approved 2026-12-11)

## Purpose and voice
- **Purpose:** help renters make informed decisions before sending money.
- **Primary tagline:** *Home starts with trust.*
- **Supporting line:** *Know what you're renting before you send money.*
- **Personality:** calm, protective, intelligent, approachable, credible, modern, consumer-friendly; premium without looking exclusive.
- **Avoid:**
  - cybersecurity drama and generic AI marketing;
  - "guaranteed safe" and "verified landlord";
  - fake numbers, testimonials, certifications or partner logos.
- **Always:** SubletShield does not certify landlords or guarantee safety. A high-risk result is a risk assessment, not an accusation.

## Logo
- **Mark:** a shield outline enclosing a home with a doorway (approved geometry).
  - Optical refinements: geometry centred on the 32×36 grid, a 1.9 stroke with round caps and joins, and the door centred on the house baseline so it reads at 16 px.
- **Wordmark:** Manrope, "Sublet" semibold 600 + "Shield" extra-bold 800, letter-spacing −0.022em, ink `#192A30`. The mark is in jade `#244D46`.

| Asset | File |
|---|---|
| Mark (jade) | `frontend/public/brand/mark.svg` |
| Monochrome marks | `mark-mono-black.svg`, `mark-mono-white.svg` |
| Primary horizontal wordmark | `wordmark.png` (rendered); in-app as the `Wordmark` component (`src/components/site/brand.tsx`) |
| App icon | `app-icon.svg`, `app-icon-512.png` |
| Favicon | `src/app/icon.svg` (SVG), `src/app/favicon.ico` (16/32/48) |
| Apple touch icon | `src/app/apple-icon.png` (180 px) |
| Social sharing graphic | `public/brand/og.png` (1200×630, set in Open Graph and Twitter metadata) |
| Report header mark | `BrandMark` at 16 px in the report header ("SubletShield report · rules …") |

- **Clear space:** at least the height of the house roof around the mark.
- **Minimum size:** mark 16 px; wordmark 18 px cap height.
- **Do not:** recolour outside the palette, add gradients or shadows to the mark, or substitute a generic shield icon or emoji.

## Colour (exact approved values)
| Role | Hex |
|---|---|
| Pearl background | `#EFF3F1` |
| Sage ambient light | `#B7CFC2` |
| Mist-blue ambient light | `#B4CCE9` |
| Sand ambient light | `#EADCC0` |
| Primary charcoal text | `#192A30` |
| Primary jade action | `#244D46` |
| Secondary text (on glass) | `#53666A` |
| Accent jade | `#356B60` |
| Passed | `#24674D` |
| Caution | `#88601F` |
| High risk | `#A63836` |
| Unknown (accessible slate) | `#4B5966` |

- **Secondary text placed directly on the moving background** uses `#43555A`; on that background `#53666A` falls to 3.7:1 (see `UI_ACCESSIBILITY_REVIEW.md`).
- **Red and amber** appear only for real findings.
- **No dark theme**, no large black or dark-green areas, no saturated purple, no blue-purple gradients.

## Typography
- **Display and headings:** Manrope (600–800).
- **Interface and body:** Inter.
- Both fonts are SIL Open Font License, self-hosted at build time by `next/font` (WOFF2).
- **Scale:**
  - hero 40–80 px fluid;
  - page titles 32–44 px;
  - section headings 20–24 px;
  - body 15.5–16 px;
  - supporting text 13–14 px.
- **Numbers:** tabular numerals for money and ratios.
- **Labels:** sentence case, no decorative tracking.
