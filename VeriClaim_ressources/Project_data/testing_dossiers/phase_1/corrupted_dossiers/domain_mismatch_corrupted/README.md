# Mock Dossier 07 — Corrupted Domain Mismatch (`CLM-MOCK-007`)

A **corrupted / out-of-domain** dossier designed to test the zero-shot classifier and ingestion sanity checks.

## Corruption Built Into This Dossier

- `claim.json` declares `"domain": "auto"` and attaches an auto policy (`POL-MOCK-007`, `auto-premium`, `collision_damage`),
- **BUT** `incident.location` (`"Apartment 4B - Kitchen"`), `incident.description` (`"Burst pipe under the kitchen sink..."`), the photo (`kitchen-sink-leak.jpg`), and the repair quote (`repair-estimate.pdf`) are all a **home plumbing / water leak (`habitation`)** claim.

## Files

- `claim.json` — Corrupted claim (`domain: "auto"` vs kitchen sink leak description).
- `kitchen-sink-leak.jpg` — Photo of a leaking pipe under a kitchen sink.
- `repair-estimate.pdf` — Searchable plumbing repair quote (`EST-MOCK-2026-404`, `950.00 EUR TTC`).

## Expected Test Behavior

- **Zero-shot classifier:** Should detect `habitation` from the actual incident/attachments (or flag low confidence / domain mismatch against the declared `"auto"` tag).
- **Pipeline routing:** Out-of-domain / contradictory dossier -> `invalid_input` or `human_review` (must NOT auto-approve under an `auto` collision policy).
