# P3-04 — Expired Policy Dates (`CLM-P3-004`)

- **Category:** `policy_excluded_low_fraud`
- **Tests:** Date-window enforcement (`incident.date: 2026-12-05` is after `effective_to: 2026-11-30`).
- **Consistency:** `consistent` (photo & quote match)
- **Fraud Level:** `low` (`~0.10`)
- **Clauses:** `C-01`, `C-09`
- **Expected:** `not_covered`, `automatic`.
