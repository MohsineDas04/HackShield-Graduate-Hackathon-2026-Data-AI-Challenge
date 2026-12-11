# Mock Dossier 05 — High-Severity Damage, Excluded Coverage (`CLM-MOCK-005`)

A **high-severity** collision dossier where the photo and repair quote are 100% genuine and consistent, **but the policyholder only has `third_party_liability` (`auto-basic`)**.

## Files

- `claim.json` — `CLM-MOCK-005` (`2026-12-08`, front barrier impact, `7400 EUR`, policy `POL-MOCK-005` with `third_party_liability` only).
- `damage-front-crash.jpg` — Photo showing high-severity front-end damage and deployed airbag (`severity: high`).
- `repair-estimate.pdf` — Searchable quote (`EST-MOCK-2026-204`, dated `2026-12-09`, hood/bumper/headlight/airbag module, `7400.00 EUR TTC`).

## Expected Pipeline Result

- **Severity:** `high`
- **Decision:** `not_covered` *(policy lacks `collision_damage` coverage)*
- **Route:** `automatic`
- **Fraud Risk:** `low` *(evidence is consistent; rejection is purely contractual)*
- **Clauses:** `C-01` / `C-02`
