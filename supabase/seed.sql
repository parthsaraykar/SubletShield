-- Reproducible seed: verified public guidance metadata only. No user data, no real rent values yet
-- (Phase 2 loads a HUD SAFMR snapshot via a script with provenance). Safe to re-run.
insert into public.knowledge_documents (source_key, title, publisher, url, accessed_on, verified, license_note)
values ('ftc_rental_listing_scams', 'Rental Listing Scams', 'U.S. Federal Trade Commission',
        'https://consumer.ftc.gov/articles/rental-listing-scams', date '2026-12-10', true,
        'U.S. federal government work; quoted fragments only, summaries are paraphrases.')
on conflict (source_key) do nothing;
