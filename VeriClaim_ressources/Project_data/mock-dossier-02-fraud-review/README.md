# Mock Dossier 02 — Contradictory / Fraud-Review Claim (`CLM-MOCK-002`)

A realistic, synthetic **suspicious** dossier with clear cross-modal contradictions to test your fraud signals, consistency auditor, and `fraud_review` routing.

## Files

- `claim.json` — Claim declaration (`2026-12-05`, severe rear-end collision on highway, trunk & rear bumper crushed, `4800 EUR` claimed).
- `damage-front-left.jpg` — Photo showing only a light surface scratch on the front-left fender (contradicts rear-end severe crash).
- `repair-estimate.pdf` — Searchable repair quote (`EST-MOCK-2026-089`, dated `2026-12-01`, front-left fender polish, `650.00 EUR TTC`).

## Contradictions Built Into This Dossier

1. **Pre-dated estimate:** Quote is dated `2026-12-01`, 4 days **before** the declared `2026-12-05` incident.
2. **Amount mismatch:** Claimed `4800 EUR` vs. repair quote `650 EUR TTC`.
3. **Damage zone & severity mismatch:** Claim describes severe rear-end damage, while both the photo and quote show a minor front-left fender scratch.

## Expected Pipeline Result

- **Decision:** `undetermined` *(fraud signals are NOT automatic proof of fraud)*
- **Route:** `fraud_review`
- **Fraud Risk:** `high`
- **Clauses:** `C-01`, `C-04`
