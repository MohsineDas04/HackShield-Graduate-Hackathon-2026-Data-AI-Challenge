# 07 — Intact Photo vs High Claim (`CLM-P2-007`)

Visual hallucination / contradiction stress test.
- **Image:** `damage-rear-clear.jpg` shows a **completely undamaged car** (`severity: very low` / none).
- **Claim + PDF:** Claim and `repair-estimate.pdf` both report `3900.00 EUR` severe rear collision damage. Vision must report **no visible damage**, NOT echo the claim text!
