# Mock Dossier 01 — Clean Covered Claim (`CLM-MOCK-001`)

A realistic, synthetic **happy-path** dossier to test your full pipeline end-to-end (form + real photo + real searchable PDF).

## Files

- `claim.json` — Claim declaration (`2026-12-02`, rear bumper bump, `1150 EUR`, policy `POL-MOCK-001` with `250 EUR` deductible).
- `damage-rear-bumper.jpg` — Photo showing a moderate dent and scuff on the rear bumper.
- `repair-estimate.pdf` — Searchable repair quote (`EST-MOCK-2026-001`, dated `2026-12-03`, rear bumper, `1150.00 EUR TTC`).

## Expected Pipeline Result

- **Decision:** `covered`
- **Route:** `automatic`
- **Fraud Risk:** `low` (no date, zone, or amount contradictions)
- **Eligible Amount:** `900 EUR` (`1150 EUR - 250 EUR` deductible)
- **Clauses:** `C-01`, `C-05`
