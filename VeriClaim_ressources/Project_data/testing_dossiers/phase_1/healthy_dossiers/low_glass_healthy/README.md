# Mock Dossier 03 — Low-Severity Glass Claim (`CLM-MOCK-003`)

A **low-severity** clean claim testing non-bodywork (`glass`) damage with full matching evidence.

## Files

- `claim.json` — `CLM-MOCK-003` (`2026-12-06`, windshield stone chip/crack, `420 EUR`, `glass` coverage, `100 EUR` deductible).
- `damage-windshield.jpg` — Photo showing a cracked front windshield on an otherwise intact white car (`severity: low`).
- `repair-estimate.pdf` — Searchable quote (`EST-MOCK-2026-112`, dated `2026-12-07`, front windshield replacement, `420.00 EUR TTC`).

## Expected Pipeline Result

- **Severity:** `low`
- **Decision:** `covered`
- **Route:** `automatic`
- **Fraud Risk:** `low`
- **Eligible Amount:** `320 EUR` (`420 EUR - 100 EUR` deductible)
- **Clauses:** `C-01` (valid dates & consistent damage), `C-05` (deductible)
