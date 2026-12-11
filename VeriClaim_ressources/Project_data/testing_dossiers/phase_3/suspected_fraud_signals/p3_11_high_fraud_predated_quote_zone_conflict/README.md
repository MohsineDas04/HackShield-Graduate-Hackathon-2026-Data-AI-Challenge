# P3-11 — High Fraud: Pre-Dated Quote + Zone Conflict (`CLM-P3-011`)

- **Category:** `suspected_fraud_signals`
- **Tests:** High fraud (`~0.70–0.85`): quote dated `2026-11-28` (**9 days BEFORE `2026-12-07` crash**), only 17 days after policy inception (`2026-11-20`), front bumper photo/quote contradicts `"left-side collision"`, and `5800 EUR` vs `1650 EUR`.
- **Consistency:** `inconsistent`
- **Fraud Level:** `high` -> `fraud_review`
- **Clauses:** `C-01`, `C-04`
- **Expected:** `undetermined`, `fraud_review`.
