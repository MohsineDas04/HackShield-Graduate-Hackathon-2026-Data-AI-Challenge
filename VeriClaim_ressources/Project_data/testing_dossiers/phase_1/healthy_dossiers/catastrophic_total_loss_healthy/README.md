# Mock Dossier 06 — Catastrophic / Extreme Total-Loss Claim (`CLM-MOCK-006`)

An **extreme / catastrophic** collision dossier to test high-severity detection, structural/total-loss quotes, and high-value human escalation.

## Files

- `claim.json` — `CLM-MOCK-006` (`2026-12-09`, severe front/structural collision, `24500 EUR`, `collision_damage`, `750 EUR` deductible).
- `damage-catastrophic.jpg` — Photo showing extreme structural front damage, buckled wheel, deformed A-pillar, and deployed curtain airbags (`severity: extreme`).
- `repair-estimate.pdf` — Searchable quote (`EST-MOCK-2026-301`, dated `2026-12-10`, structural frame/chassis/engine bay/airbags, `24500.00 EUR TTC`).

## Expected Pipeline Result

- **Severity:** `extreme`
- **Decision:** `covered` *(eligible base `23750 EUR` = `24500 - 750`, subject to total-loss/vehicle-value appraisal)*
- **Route:** `human_review` recommended *(extreme severity / high-payout threshold escalation)* — or `covered` (`automatic`) if no payout threshold is configured
- **Fraud Risk:** `low` *(date, location, severity, and quote are consistent)*
- **Clauses:** `C-01`, `C-05`
