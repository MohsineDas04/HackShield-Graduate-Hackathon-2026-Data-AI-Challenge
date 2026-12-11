# P3-03 — Late Declaration Weak Signal (`CLM-P3-003`)

- **Category:** `clean_covered_low_fraud`
- **Tests:** Graded fraud scoring — 45-day reporting delay (`2026-10-20` -> `2026-12-04`) produces 1 weak signal (`~0.15–0.25`), while photo, PDF, and audio all agree (`consistent`, NOT falsely sent to `fraud_review`).
- **Clauses:** `C-01`, `C-05`
- **Expected:** `covered`, `automatic`, `low` fraud risk.
