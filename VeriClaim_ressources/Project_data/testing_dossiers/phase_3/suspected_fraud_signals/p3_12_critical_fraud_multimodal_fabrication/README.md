# P3-12 — Critical Fraud: Multi-Modal Fabrication (`CLM-P3-012`)

- **Category:** `suspected_fraud_signals`
- **Tests:** Maximum multi-modal contradictions:
  1. `damage-intact-sedan.jpg` shows **zero visible damage** vs `9500 EUR` severe rear crash.
  2. `repair-estimate.pdf` is pre-dated `2026-12-02` (7 days before incident) for `2400 EUR` on **front hood**.
  3. `statement.mp3` claims `2026-12-04`, **front-right wall impact**, `6100 EUR`.
  4. `claim_history.json`: `4` prior claims in 12 months + `prior_fraud_flags: true`.
- **Consistency:** `inconsistent`
- **Fraud Level:** `high` / critical (`>= 0.85` -> `fraud_review`)
- **Clauses:** `C-01`, `C-04`
- **Expected:** `undetermined`, `fraud_review`.
