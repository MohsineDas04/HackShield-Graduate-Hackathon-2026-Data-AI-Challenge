# P3-09 — Catastrophic High-Value Escalation (`CLM-P3-009`)

- **Category:** `ambiguous_human_review`
- **Tests:** All modalities match (`21,400 EUR`, `0` prior claims, low fraud), **but exceeds 15,000 EUR threshold (`C-11`)** -> mandatory `human_review`.
- **Consistency:** `consistent`
- **Fraud Level:** `low` (`<= 0.15`)
- **Clauses:** `C-01`, `C-05`, `C-11`
- **Expected:** `covered` (escalated to `human_review`).
