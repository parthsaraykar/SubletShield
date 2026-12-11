# UI redesign inputs (2026-12-11)

- **Frontend inventory:** `docs/FRONTEND_INVENTORY.md`. It covers routes, components, the `data-testid`s and selectors the tests depend on, API dependencies, loading and error states, design tokens, accessibility issues and mobile constraints.
- **Current UI:** `docs/redesign/screenshots/`, captured from the deployed site (commit `f0923f8`) without AI. Each page is shown at desktop (1280 px) and mobile (Pixel 7):
  - landing;
  - analyze form;
  - demo report;
  - ask.
- **Must stay working:** see the feature matrix, `docs/PRODUCTION_FEATURE_MATRIX.md`.
- **Behaviour to preserve:**
  - the consent checkboxes;
  - the beta-code field;
  - the Turnstile containers;
  - the DEMONSTRATION and preview banners;
  - status wording ("Not verified", "not a probability");
  - the deterministic verdict display;
  - citations;
  - the assistant trace.
