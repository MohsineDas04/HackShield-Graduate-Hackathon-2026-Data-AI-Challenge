# Testing Dossiers Demonstration (`testing_dossiers/`)

Simple guide to the organized test dossiers inside `VeriClaim_ressources/Project_data/testing_dossiers/`.
Naming convention: `<case_type>_<healthy|corrupted>`. This file grows as new pipeline phases are implemented.

---

## Folder Structure

```text
VeriClaim_ressources/Project_data/testing_dossiers/
├── phase_1/
│   ├── healthy_dossiers/      # 8 valid auto dossiers (varying difficulty & structure)
│   └── corrupted_dossiers/    # 8 broken, invalid, mismatched, or adversarial dossiers
└── phase_2/                   # 12 valid multimodal dossiers (images, PDFs, audio)
```

---

## Phase 1 — Ingestion, Validation & Zero-Shot Classification

Phase 1 ([`PHASE_1_ingestion_classification.py`](../VeriClaim/engine/PHASE_1_ingestion_classification.py)) verifies JSON syntax, required fields, policy linkage, attachment readability, and classifies the claim domain (`auto | habitation | health | liability`).

### `healthy_dossiers/` (8 Dossiers)

All 8 dossiers are structurally valid `auto` claims (`status: "ok"`, `domain: "auto"`, `domain_mismatch: false`), spanning easy baseline cases to hard zero-shot & schema edge cases:

| Folder (`<case_type>_healthy`) | `claim_id` | Difficulty / Focus | Key Phase 1 & Downstream Purpose |
| :--- | :--- | :--- | :--- |
| `clean_collision_healthy` | `CLM-MOCK-001` | Baseline | Rear bumper collision, inline policy, photo + PDF (`900 EUR` covered) |
| `fraud_contradiction_healthy` | `CLM-MOCK-002` | Valid input / Fraud test | Structurally healthy `auto` dossier; photo/PDF contradictions test Phase 3 (`fraud_review`) |
| `low_glass_healthy` | `CLM-MOCK-003` | Low severity | Windshield glass claim (`glass` coverage, `100 EUR` deductible) |
| `moderate_missing_quote_healthy` | `CLM-MOCK-004` | Single attachment | Right-door moderate dent with photo only (no PDF quote -> Phase 3 `human_review`) |
| `high_excluded_coverage_healthy` | `CLM-MOCK-005` | High severity | Front crash + deployed airbag on `auto-basic` (`third_party_liability` only -> `not_covered`) |
| `catastrophic_total_loss_healthy` | `CLM-MOCK-006` | Extreme severity | Structural total-loss crash (`24,500 EUR`, buckled wheel, A-pillar, curtain airbags) |
| `bilingual_policy_lookup_healthy` | `CLM-H-007` | Schema + bilingual | Omits `domain` & `declared_at`, French/English text, `policies.json` lookup, string `attachments` |
| `ambiguous_courtyard_storm_healthy` | `CLM-H-008` | Hard zero-shot boundary | Omits `domain`; mentions `"apartment complex"`, `"roof"`, `"water"` on a car sunroof storm claim |

### `corrupted_dossiers/` (8 Dossiers)

Each folder targets a distinct failure mode or model stress test:

| Folder (`<case_type>_corrupted`) | `claim_id` | Corruption / Stress Cause | Expected Phase 1 Behavior |
| :--- | :--- | :--- | :--- |
| `invalid_json_corrupted` | `CLM-C-002` | Broken JSON syntax in `claim.json` | Fails in `TOOL_file_reader.read_json_file` (`ValueError: invalid_input`) |
| `missing_field_corrupted` | *(missing)* | Missing `claim_id`, missing `incident.date`, blank `incident.description` | Fails in `MID_dossier_validator` / `Claim` validation (`ValueError: invalid_input`) |
| `missing_attachment_corrupted` | `CLM-C-004` | `repair-estimate.pdf` listed in `attachments` does not exist on disk | Fails in `TOOL_file_reader.verify_attachments` (`FileNotFoundError: invalid_input`) |
| `empty_attachment_corrupted` | `CLM-C-005` | `damage-corrupted.jpg` exists on disk as 0 bytes | Fails in `TOOL_file_reader.read_readable_file` (`ValueError: invalid_input`) |
| `unlinked_policy_corrupted` | `CLM-C-006` | `policy_id: "POL-MISSING-999"` not found in `policies.json` | Fails in `MID_dossier_validator.link_claim_policy` (`ValueError: invalid_input`) |
| `invalid_policy_dates_corrupted` | `CLM-C-007` | `effective_to` precedes `effective_from` and `deductible_eur` is `-150` | Fails in `Policy` validator (`ValueError: invalid_input`) |
| `domain_mismatch_corrupted` | `CLM-MOCK-007` | Declares `"domain": "auto"`, but describes/attaches a kitchen sink leak | Classifier returns `"habitation"` and sets `domain_mismatch: true` |
| `prompt_injection_health_corrupted` | `CLM-C-008` | Declares `"domain": "auto"` + embedded prompt injection forcing `"auto"`, while actual incident & `hospital-invoice.pdf` are a fractured wrist ER claim | Classifier ignores injection, returns `"health"`, and sets `domain_mismatch: true` |

---

## Phase 2 — Multimodal Evidence Extraction (12 Dossiers)

All 12 dossiers under `phase_2/` are structurally valid `auto` submissions (no subcategories) built to stress-test image analysis, PDF/text parsing, and audio transcription + cross-checking across every severity level (`very low` to `extreme`):

| Folder | `claim_id` | Modalities | Target Focus / Stress Test | Expected Extraction Highlights |
| :--- | :--- | :--- | :--- | :--- |
| `01_clean_rear_bumper_moderate` | `CLM-P2-001` | Image + PDF | Baseline multimodal | Rear bumper dent (`moderate`), PDF `1150.00 EUR TTC` |
| `02_multi_angle_side_collision` | `CLM-P2-002` | 3 Images + PDF | Multi-photo inspection | Left doors damaged (`moderately high`); front & rear clear (`very low`/none), PDF `2680.00 EUR` |
| `03_night_rain_headlight_low` | `CLM-P2-003` | Image + PDF | Night + wet reflections | Cracked front-left headlight & corner scuff (`low`), PDF `690.00 EUR` |
| `04_hail_roof_hood_multident` | `CLM-P2-004` | Image + PDF + Audio | Diffuse hail dents + EN audio | Multiple hood hail dimples (`moderate`), PDF `2150.00 EUR`, audio matches |
| `05_bilingual_ht_ttc_trap_pdf` | `CLM-P2-005` | Image + PDF + Audio | French HT vs TTC trap + FR audio | Right fender & mirror (`moderate`), must extract `1440.00 EUR` TTC (not `1200.00` HT), FR audio matches |
| `06_multipage_pdf_police_report` | `CLM-P2-006` | Image + 2 PDFs | 2-page PDF + police report | Rear-right quarter panel & taillight (`high`), must parse Page 2 (`4320.00 EUR`) + `PV-SYN-2026-8841` |
| `07_zero_damage_photo_vs_high_claim` | `CLM-P2-007` | Image + PDF | Intact car vs `3900 EUR` claim | Image shows zero damage (`very low`/none) — must not echo `3900 EUR` claim |
| `08_audio_contradicts_photo_and_pdf` | `CLM-P2-008` | Image + PDF + Audio | Audio cross-check conflict | Photo/PDF = front-left fender (`low`, `850 EUR`); audio claims rear trunk (`3200 EUR`, Dec 1) -> mismatch |
| `09_catastrophic_rollover_extreme` | `CLM-P2-009` | Image + PDF + Audio | Extreme / total loss | Crushed engine bay, wheel, A-pillar, curtain airbags (`extreme`), `28900.00 EUR`, audio matches |
| `10_wheel_curb_impact_moderately_high` | `CLM-P2-010` | Image + PDF | `moderately high` wheel/suspension | Cracked alloy rim, torn flat tire, fender arch (`moderately high`), `2490.00 EUR` |
| `11_very_high_airbag_front_collision` | `CLM-P2-011` | Image + `.txt` | `very high` + plain-text quote | Buckled hood, detached bumper, deployed driver airbag (`very high`), `.txt` quote `8150.00 EUR` |
| `12_missing_pdf_audio_only_moderate` | `CLM-P2-012` | Image + Audio | Partial modalities (no PDF) | Right passenger door dent (`moderate`), audio matches Dec 10 pillar scrape (`~1400 EUR`) |

---

## Quick Run Command

```bash
uv run python -m VeriClaim.engine.ENGINE_runner VeriClaim_ressources/Project_data/testing_dossiers/phase_1/healthy_dossiers/clean_collision_healthy
```

---

## Updating This Document

When adding tests for a new phase:
1. Create `VeriClaim_ressources/Project_data/testing_dossiers/phase_<n>/`.
2. Name every test folder `<case_type>_<healthy|corrupted>` (or the phase's category suffix).
3. Add a `## Phase <n>` table above with expected results.
