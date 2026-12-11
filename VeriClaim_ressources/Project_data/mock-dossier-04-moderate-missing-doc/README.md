# Mock Dossier 04 — Moderate Damage, Missing Quote (`CLM-MOCK-004`)

A **moderate-severity** claim with a matching photo, **missing the repair estimate PDF** to test incomplete-dossier routing (`C-03`).

## Files

- `claim.json` — `CLM-MOCK-004` (`2026-12-07`, right-door pillar scrape, `1350 EUR` self-estimated, `300 EUR` deductible).
- `damage-right-door.jpg` — Photo showing a moderate dent and scrape on the front-right passenger door (`severity: moderate`).
- *(Intentionally no `repair-estimate.pdf` attached.)*

## Expected Pipeline Result

- **Severity:** `moderate`
- **Decision:** `undetermined` *(do NOT invent or approve unverified payout)*
- **Route:** `human_review`
- **Fraud Risk:** `unknown` *(missing evidence does not prove fraud)*
- **Clauses:** `C-03`
