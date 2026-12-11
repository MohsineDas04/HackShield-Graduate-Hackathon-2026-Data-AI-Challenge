# P3-08 — Unusable Blurry/Dark Photo (`CLM-P3-008`)

- **Category:** `ambiguous_human_review`
- **Tests:** `image_quality == "low_quality"` triggers `ambiguous` consistency and `C-12` (`human_review`), NOT false fraud.
- **Consistency:** `ambiguous`
- **Fraud Level:** `low` / `unknown` (`<= 0.25`)
- **Clauses:** `C-03`, `C-12`
- **Expected:** `undetermined`, `human_review`.
