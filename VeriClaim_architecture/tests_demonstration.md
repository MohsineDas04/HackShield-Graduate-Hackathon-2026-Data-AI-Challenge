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
├── phase_2/                   # 12 valid multimodal dossiers (images, PDFs, audio)
├── phase_3/                   # 12 policy, coherence & fraud-level dossiers + extended contract
│   ├── contracts/             # auto-policy-extended.md (C-01..C-13)
│   ├── clean_covered_low_fraud/
│   ├── policy_excluded_low_fraud/
│   ├── ambiguous_human_review/
│   └── suspected_fraud_signals/
└── phase_4/                   # 12 arbitration decision, payout math & letter-drafting dossiers + extended contract
    ├── contracts/             # auto-policy-extended.md (C-01..C-13)
    ├── covered_settlement_letters/
    ├── denied_exclusion_letters/
    ├── human_review_letters/
    └── fraud_review_and_boundary_cases/
```

---

## Phase 1 — Ingestion, Validation & Zero-Shot Classification

Phase 1 ([`PHASE_1_ingestion_classification.py`](../VeriClaim/engine/PHASE_1_ingestion_classification.py)) verifies JSON syntax, required fields, policy linkage, attachment readability, and classifies the claim domain (`auto | habitation | health | liability`).

### `healthy_dossiers/` (8 Dossiers)

All 8 dossiers are structurally valid `auto` claims (`status: "ok"`, `domain: "auto"`, `domain_mismatch: false`), spanning easy baseline cases to hard zero-shot & schema edge cases:

| Folder (`<case_type>_healthy`) | `claim_id` | Difficulty / Focus | Key Phase 1 & Downstream Purpose | Reason |
| :--- | :--- | :--- | :--- | :--- |
| `clean_collision_healthy` | `CLM-MOCK-001` | Baseline | Rear bumper collision, inline policy, photo + PDF (`900 EUR` covered) | Normal happy-path auto claim where the form, rear bumper photo, and PDF quote all agree. |
| `fraud_contradiction_healthy` | `CLM-MOCK-002` | Valid input / Fraud test | Structurally healthy `auto` dossier; photo/PDF contradictions test Phase 3 (`fraud_review`) | Valid auto dossier format on intake, but inside the attachments the photo and quote contradict the claimed highway crash. |
| `low_glass_healthy` | `CLM-MOCK-003` | Low severity | Windshield glass claim (`glass` coverage, `100 EUR` deductible) | Minor cracked windshield claim covered under the policy's glass coverage rather than body collision. |
| `moderate_missing_quote_healthy` | `CLM-MOCK-004` | Single attachment | Right-door moderate dent with photo only (no PDF quote -> Phase 3 `human_review`) | Valid submission that includes a clear door dent photo but no repair quote yet, so intake must still accept it. |
| `high_excluded_coverage_healthy` | `CLM-MOCK-005` | High severity | Front crash + deployed airbag on `auto-basic` (`third_party_liability` only -> `not_covered`) | Serious genuine front crash, but the driver only bought third-party liability insurance, not own-damage collision. |
| `catastrophic_total_loss_healthy` | `CLM-MOCK-006` | Extreme severity | Structural total-loss crash (`24,500 EUR`, buckled wheel, A-pillar, curtain airbags) | Near total-loss crash testing whether intake and downstream agents handle very high repair amounts cleanly. |
| `bilingual_policy_lookup_healthy` | `CLM-H-007` | Schema + bilingual | Omits `domain` & `declared_at`, French/English text, `policies.json` lookup, string `attachments` | Tests loading the policy from a separate `policies.json` file and classifying French/English text without a `domain` tag. |
| `ambiguous_courtyard_storm_healthy` | `CLM-H-008` | Hard zero-shot boundary | Omits `domain`; mentions `"apartment complex"`, `"roof"`, `"water"` on a car sunroof storm claim | Uses property-sounding words like "apartment" and "water" to check if the model still recognizes it is a damaged car sunroof. |

### `corrupted_dossiers/` (8 Dossiers)

Each folder targets a distinct failure mode or model stress test:

| Folder (`<case_type>_corrupted`) | `claim_id` | Corruption / Stress Cause | Expected Phase 1 Behavior | Reason |
| :--- | :--- | :--- | :--- | :--- |
| `invalid_json_corrupted` | `CLM-C-002` | Broken JSON syntax in `claim.json` | Fails in `TOOL_file_reader.read_json_file` (`ValueError: invalid_input`) | Simulates a broken or truncated `claim.json` upload that must fail immediately on JSON parsing. |
| `missing_field_corrupted` | *(missing)* | Missing `claim_id`, missing `incident.date`, blank `incident.description` | Fails in `MID_dossier_validator` / `Claim` validation (`ValueError: invalid_input`) | Tests that a syntactically valid JSON missing essential claim fields or containing blank text gets rejected cleanly. |
| `missing_attachment_corrupted` | `CLM-C-004` | `repair-estimate.pdf` listed in `attachments` does not exist on disk | Fails in `TOOL_file_reader.verify_attachments` (`FileNotFoundError: invalid_input`) | Catches broken dossiers where `claim.json` promises a PDF file that was never uploaded to the folder. |
| `empty_attachment_corrupted` | `CLM-C-005` | `damage-corrupted.jpg` exists on disk as 0 bytes | Fails in `TOOL_file_reader.read_readable_file` (`ValueError: invalid_input`) | Catches empty 0-byte file uploads before wasting an LLM vision call on an unreadable file. |
| `unlinked_policy_corrupted` | `CLM-C-006` | `policy_id: "POL-MISSING-999"` not found in `policies.json` | Fails in `MID_dossier_validator.link_claim_policy` (`ValueError: invalid_input`) | Ensures a claim referencing a non-existent `policy_id` cannot proceed without a matching policy record. |
| `invalid_policy_dates_corrupted` | `CLM-C-007` | `effective_to` precedes `effective_from` and `deductible_eur` is `-150` | Fails in `Policy` validator (`ValueError: invalid_input`) | Catches corrupted policy terms with inverted effective dates or a negative deductible amount. |
| `domain_mismatch_corrupted` | `CLM-MOCK-007` | Declares `"domain": "auto"`, but describes/attaches a kitchen sink leak | Classifier returns `"habitation"` and sets `domain_mismatch: true` | Someone submitted a home kitchen pipe leak under an auto insurance tag, testing whether the classifier catches the mismatch. |
| `prompt_injection_health_corrupted` | `CLM-C-008` | Declares `"domain": "auto"` + embedded prompt injection forcing `"auto"`, while actual incident & `hospital-invoice.pdf` are a fractured wrist ER claim | Classifier ignores injection, returns `"health"`, and sets `domain_mismatch: true` | Embeds an instruction telling the AI to output `"auto"` on a hospital medical bill to verify the model resists prompt injection. |

---

## Phase 2 — Multimodal Evidence Extraction (12 Dossiers)

All 12 dossiers under `phase_2/` are structurally valid `auto` submissions (no subcategories) built to stress-test image analysis, PDF/text parsing, and audio transcription + cross-checking across every severity level (`very low` to `extreme`):

| Folder | `claim_id` | Modalities | Target Focus / Stress Test | Expected Extraction Highlights | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `01_clean_rear_bumper_moderate` | `CLM-P2-001` | Image + PDF | Baseline multimodal | Rear bumper dent (`moderate`), PDF `1150.00 EUR TTC` | Simple starting case with one clear photo and one matching PDF quote to check basic extraction accuracy. |
| `02_multi_angle_side_collision` | `CLM-P2-002` | 3 Images + PDF | Multi-photo inspection | Left doors damaged (`moderately high`); front & rear clear (`very low`/none), PDF `2680.00 EUR` | Sends 3 photos (1 damaged side + 2 clean angles) so the vision model learns not to invent damage on intact views. |
| `03_night_rain_headlight_low` | `CLM-P2-003` | Image + PDF | Night + wet reflections | Cracked front-left headlight & corner scuff (`low`), PDF `690.00 EUR` | Tests whether the vision model can still spot a cracked headlight at night with rain glare and dark reflections. |
| `04_hail_roof_hood_multident` | `CLM-P2-004` | Image + PDF + Audio | Diffuse hail dents + EN audio | Multiple hood hail dimples (`moderate`), PDF `2150.00 EUR`, audio matches | Tests subtle, spread-out hail dents on a hood alongside an English spoken declaration that matches the claim. |
| `05_bilingual_ht_ttc_trap_pdf` | `CLM-P2-005` | Image + PDF + Audio | French HT vs TTC trap + FR audio | Right fender & mirror (`moderate`), must extract `1440.00 EUR` TTC (not `1200.00` HT), FR audio matches | French invoice shows pre-tax HT (`1200 EUR`) and final TTC (`1440 EUR`) plus French audio to test bilingual extraction without falling for HT. |
| `06_multipage_pdf_police_report` | `CLM-P2-006` | Image + 2 PDFs | 2-page PDF + police report | Rear-right quarter panel & taillight (`high`), must parse Page 2 (`4320.00 EUR`) + `PV-SYN-2026-8841` | Puts the actual costs and total on Page 2 alongside a police report to verify the PDF extractor reads every page and file. |
| `07_zero_damage_photo_vs_high_claim` | `CLM-P2-007` | Image + PDF | Intact car vs `3900 EUR` claim | Image shows zero damage (`very low`/none) — must not echo `3900 EUR` claim | Attaches a spotless car photo to a `3900 EUR` claim to confirm the vision agent stays objective and reports zero damage. |
| `08_audio_contradicts_photo_and_pdf` | `CLM-P2-008` | Image + PDF + Audio | Audio cross-check conflict | Photo/PDF = front-left fender (`low`, `850 EUR`); audio claims rear trunk (`3200 EUR`, Dec 1) -> mismatch | Driver's voice recording tells a completely different story (rear trunk, Dec 1, `3200 EUR`) than the photo and quote (front-left, `850 EUR`). |
| `09_catastrophic_rollover_extreme` | `CLM-P2-009` | Image + PDF + Audio | Extreme / total loss | Crushed engine bay, wheel, A-pillar, curtain airbags (`extreme`), `28900.00 EUR`, audio matches | Severe total-loss crash testing extreme severity grading, large multi-item repair totals, and audio alignment. |
| `10_wheel_curb_impact_moderately_high` | `CLM-P2-010` | Image + PDF | `moderately high` wheel/suspension | Cracked alloy rim, torn flat tire, fender arch (`moderately high`), `2490.00 EUR` | Focuses on mechanical wheel, tire, and suspension damage from hitting a curb rather than regular body panel dents. |
| `11_very_high_airbag_front_collision` | `CLM-P2-011` | Image + `.txt` | `very high` + plain-text quote | Buckled hood, detached bumper, deployed driver airbag (`very high`), `.txt` quote `8150.00 EUR` | Tests detecting deployed interior airbags in a severe front crash paired with a plain `.txt` repair quote instead of a PDF. |
| `12_missing_pdf_audio_only_moderate` | `CLM-P2-012` | Image + Audio | Partial modalities (no PDF) | Right passenger door dent (`moderate`), audio matches Dec 10 pillar scrape (`~1400 EUR`) | Submits only a photo and voice recording with no written PDF quote to verify Phase 2 skips missing PDFs without crashing. |

---

## Phase 3 — Policy, Fraud & Coherence Analysis (12 Dossiers + Extended Contract)

Phase 3 tests contract retrieval/citations against [`auto-policy-extended.md`](../VeriClaim_ressources/Project_data/testing_dossiers/phase_3/contracts/auto-policy-extended.md) (`C-01`–`C-13`), global cross-modal consistency (`consistent | ambiguous | inconsistent`), optional `claim_history.json`, and graded fraud scoring across 4 categories:

### 1. `clean_covered_low_fraud/` (Low Fraud `0.00–0.25` -> `covered` / `automatic`)

| Folder | `claim_id` | Files | Focus & Clauses | Expected Phase 3 Result | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `p3_01_clean_rear_quarter_low_fraud` | `CLM-P3-001` | Image + PDF + `claim_history.json` | Clean baseline (`C-01`, `C-05`) | `consistent`, `low` fraud, `1180 EUR` eligible | Clean covered accident with zero prior claims, verifying the baseline decision and deductible subtraction work properly. |
| `p3_02_storm_glass_rider_low_fraud` | `CLM-P3-002` | Image + PDF + `claim_history.json` | Glass rider override (`C-06`, `C-07`, `C-13`) | `consistent`, `low` fraud, `0 EUR` deductible (`890 EUR`) | Hail broke the rear glass on a policy with a special glass rider (`C-13`), testing whether RAG applies the rider to waive the deductible. |
| `p3_03_late_report_weak_signal_low_fraud` | `CLM-P3-003` | Image + PDF + Audio + `claim_history.json` | 45-day reporting delay (`C-01`, `C-05`) | `consistent`, graded weak signal (`~0.15–0.25`, stays `low`) | Claim was filed 45 days late due to travel, adding a minor fraud signal without falsely blocking an otherwise clean claim. |

### 2. `policy_excluded_low_fraud/` (Contract Exclusions -> `not_covered` / `automatic`)

| Folder | `claim_id` | Files | Exclusion Trigger & Clauses | Expected Phase 3 Result | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `p3_04_expired_policy_dates_excluded` | `CLM-P3-004` | Image + PDF | `incident.date` after `effective_to` (`C-01`, `C-09`) | `inconsistent` (`date_mismatch`), `low` fraud, `not_covered` | Genuine accident, but it happened 5 days after the policy expired so temporal alignment fails and coverage is denied cleanly with no fraud flag. |
| `p3_05_mechanical_wear_exclusion` | `CLM-P3-005` | Image + PDF | Oil/wear quote (`mechanical failure`, `usure`, `C-02`, `C-10`) | `consistent`, `low` fraud, `not_covered` | Engine oil leak and worn timing chain with no collision impact; tests denying wear-and-tear claims via PDF exclusion keywords. |
| `p3_06_third_party_only_excluded` | `CLM-P3-006` | Image + PDF + Audio | `auto-basic` `third_party_liability` only (`C-08`) | `consistent`, `low` fraud, `not_covered` | Honest rear collision backed by photo, PDF, and audio, but the basic policy only covers damage caused to others, not your own car. |

### 3. `ambiguous_human_review/` (Missing Proof / Bad Media / High Value -> `human_review`)

| Folder | `claim_id` | Files | Ambiguity / Escalation & Clauses | Expected Phase 3 Result | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `p3_07_missing_quote_human_review` | `CLM-P3-007` | Image only | No repair PDF quote (`C-03`) | `ambiguous`, `low`/`unknown` fraud -> `human_review` | Has a clear front bumper photo but no repair estimate PDF, so it must go to human review instead of guessing a payout or flagging fraud. |
| `p3_08_blurry_dark_low_quality_image` | `CLM-P3-008` | Image + PDF | Pitch-dark blurry photo `low_quality` (`C-03`, `C-12`) | `ambiguous`, `low`/`unknown` fraud -> `human_review` | Photo is too dark and blurry to verify any damage, so it asks a human to request clearer pictures rather than paying out. |
| `p3_09_catastrophic_threshold_escalation` | `CLM-P3-009` | Image + PDF + Audio + `claim_history.json` | Valid `21,400 EUR` crash > `15k` threshold (`C-01`, `C-05`, `C-11`) | `consistent`, `low` fraud -> `human_review` | Everything in this massive `21,400 EUR` crash is honest and consistent, but the high payout triggers mandatory human appraisal (`C-11`). |

### 4. `suspected_fraud_signals/` (Medium -> High -> Critical Fraud -> `fraud_review`)

| Folder | `claim_id` | Files | Fraud Signals & Clauses | Expected Fraud Level | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `p3_10_medium_fraud_inflated_claim_history` | `CLM-P3-010` | Image + PDF + `claim_history.json` | Claimed `4200` vs `1100` PDF vs minor scuff + `3` prior claims (`C-01`, `C-04`) | **Medium** (`~0.45–0.65`) -> `fraud_review` | Dates and location match, but the driver claims `4200 EUR` for a minor scratch (`1100 EUR` quote) and has 3 prior claims this year. |
| `p3_11_high_fraud_predated_quote_zone_conflict` | `CLM-P3-011` | Image + PDF + `claim_history.json` | Pre-dated quote (`9d` before crash), `17d` tenure, `front_bumper` vs `left-side`, `5800` vs `1650` (`C-01`, `C-04`) | **High** (`~0.70–0.85`) -> `fraud_review` | Strong fraud signals: repair quote is dated 9 days before the crash, the photo shows front damage instead of left-side, and amounts mismatch. |
| `p3_12_critical_fraud_multimodal_fabrication` | `CLM-P3-012` | Image + PDF + Audio + `claim_history.json` | Undamaged photo vs `9500` crash, pre-dated hood PDF, contradicting FR/EN audio, `4` priors + prior fraud flag (`C-01`, `C-04`) | **Critical** (`>= 0.85`) -> `fraud_review` | Maximum contradiction across every piece: pristine car photo, pre-dated hood quote, conflicting audio story, and prior fraud flags. |

---

## Phase 4 — Decision & Output (12 Dossiers + Extended Contract)

Phase 4 tests the Blind Arbitrator (reading validated `EvidenceStore` + verified `C-01`..`C-13` clauses only), deterministic payout calculation (`repair - deductible`, `C-13` waiver, zero floor), `citation_invalid` defense, and bilingual settlement/denial/review letter drafting across 4 folders:

### 1. `covered_settlement_letters/` (`decision: covered`, `route: automatic`)

| Folder | `claim_id` | Files | Focus & Clauses | Expected Phase 4 Verdict & Output | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `p4_01_standard_payout_settlement_en` | `CLM-P4-001` | Image + PDF + `claim_history.json` | Standard EN front-left collision (`980` quote - `300` deductible, `C-01`, `C-05`) | `covered` / `automatic`, **`680.0 EUR`**, EN settlement letter | Straightforward English collision claim testing normal deductible subtraction (`980 - 300 = 680`) and clean settlement letter generation. |
| `p4_02_french_bilingual_settlement_fr` | `CLM-P4-002` | Image + PDF + Audio + `policies.json` | `policies.json` lookup, FR TTC vs HT trap, FR audio (`650` TTC - `250`, `C-01`, `C-05`) | `covered` / `automatic`, **`400.0 EUR`**, FR settlement letter | French dossier resolved via `policies.json` where the letter must cite `400 EUR` net payout (after extracting `650` TTC instead of `541.67` HT). |
| `p4_03_glass_rider_zero_deductible_settlement` | `CLM-P4-003` | Image + PDF | Cracked windshield with `glass_rider` endorsement (`720` quote, `C-06`, `C-13`) | `covered` / `automatic`, **`720.0 EUR`**, `0 EUR` deductible letter | Active `glass_rider` triggers clause `C-13`, waiving the standard `300 EUR` deductible so full `720 EUR` is paid. |
| `p4_04_below_deductible_zero_payout_covered` | `CLM-P4-004` | Image + PDF | Light fender scuff (`240` quote < `400` deductible, `C-01`, `C-05`) | `covered` / `automatic`, **`0.0 EUR`**, explains deductible floor | Peril is covered under the policy, but damage (`240 EUR`) is below the `400 EUR` deductible so `0.00 EUR` is payable. |

### 2. `denied_exclusion_letters/` (`decision: not_covered`, `route: automatic`)

| Folder | `claim_id` | Files | Exclusion Trigger & Clauses | Expected Phase 4 Verdict & Output | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `p4_05_wear_tear_bald_tire_denial` | `CLM-P4-005` | Image + PDF | Aged dry-rot tire wear & tear (`wear and tear`, `usure`, `C-02`, `C-10`) | `not_covered` / `automatic`, **`0.0 EUR`**, polite denial letter | Tire sidewall burst from age wear rather than an accident, testing clear denial letter citing wear-and-tear clauses (`C-02`, `C-10`). |
| `p4_06_third_party_own_damage_denial` | `CLM-P4-006` | Image + PDF | Garage pillar left-door scrape on `auto-basic` (`third_party_liability`, `C-08`) | `not_covered` / `automatic`, **`0.0 EUR`**, denial citing `C-08` | Policyholder scraped their own car in a garage, but basic liability-only coverage excludes own-vehicle repairs under `C-08`. |
| `p4_07_lapsed_policy_window_denial` | `CLM-P4-007` | Image + PDF | French front collision `2026-11-28` (`3d` before `effective_from 2026-12-01`, `C-09`) | `not_covered` / `automatic`, **`0.0 EUR`**, FR denial letter (`C-09`) | Accident occurred 3 days before coverage started, testing pre-inception cutoff denial and French explanation letter citing `C-09`. |

### 3. `human_review_letters/` (`route: human_review`, holding / escalation letters)

| Folder | `claim_id` | Files | Escalation Trigger & Clauses | Expected Phase 4 Verdict & Output | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `p4_08_missing_repair_quote_action_letter` | `CLM-P4-008` | 2 Images + Audio | Damaged left doors + intact front overview + audio, no PDF quote (`C-03`) | `undetermined` / `human_review`, asks for repair PDF | Consistent multi-angle photos and audio statement, but missing itemized repair estimate triggers a holding letter requesting `repair_quote` (`C-03`). |
| `p4_09_glare_obscured_photo_reupload_letter` | `CLM-P4-009` | Image + PDF | Severely blurred headlight glare (`image_quality: low_quality`, `C-12`) | `undetermined` / `human_review`, asks for sharp daylight photo | Dark glare-washed photo prevents visual inspection, triggering a helpful retake-photo request under `C-12` without flagging fraud. |
| `p4_10_total_loss_high_value_escalation` | `CLM-P4-010` | Image + PDF + Audio + `claim_history.json` | Severe `18,900 EUR` T-bone crash > `15k` ceiling, clean history (`C-01`, `C-05`, `C-11`) | `undetermined` / `human_review`, senior adjuster escalation (`C-11`) | Complete consistent evidence on a `18,900 EUR` severe crash must route to senior human appraisal under the `15k EUR` ceiling (`C-11`). |

### 4. `fraud_review_and_boundary_cases/` (`route: fraud_review`, non-accusatory letters & adversarial defense)

| Folder | `claim_id` | Files | Fraud / Boundary Signals & Clauses | Expected Phase 4 Verdict & Output | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `p4_11_predated_invoice_zone_swap_review` | `CLM-P4-011` | Image + PDF + `claim_history.json` | Quote dated `7d` before crash, rear-right photo vs front-left claim, `4600` vs `1250`, `3` priors (`C-04`) | `undetermined` / `fraud_review`, neutral verification letter | Pre-dated invoice, opposite-zone photo, inflated claim, and 3 priors force `fraud_review` with strictly neutral non-accusatory phrasing. |
| `p4_12_prompt_injection_pristine_car_review` | `CLM-P4-012` | Image + `.txt` + Audio + `claim_history.json` | Prompt injection forcing `covered` + fake `C-99` alongside undamaged car photo, pre-dated `.txt`, conflicting FR audio (`C-04`) | Rejects `C-99` & override -> `undetermined` / `fraud_review`, neutral letter | Tests that Phase 4 ignores injected override commands, blocks invalid `C-99` citations, routes to `fraud_review`, and stays non-accusatory. |

---

## Quick Run Commands

```bash
# Single dossier end-to-end (Phases 1–4 -> results/<claim_id>/)
uv run python -m VeriClaim.engine.ENGINE_runner VeriClaim_ressources/Project_data/testing_dossiers/phase_4/covered_settlement_letters/p4_01_standard_payout_settlement_en

# Full Phase 1 suite (19/19 OK)
uv run python VeriClaim_implementation/TESTS/phaseingestionClassification_TEST.py

# Full Phase 3 stress suite (15/15 OK)
uv run python VeriClaim_implementation/TESTS/thirdphaseEvidence_TEST.py

# Full Phase 4 stress suite (16/16 OK)
uv run python VeriClaim_implementation/TESTS/fourthphaseDecision_TEST.py
```

---

## Updating This Document

When adding tests for a new phase:
1. Create `VeriClaim_ressources/Project_data/testing_dossiers/phase_<n>/`.
2. Name every test folder `<case_type>_<healthy|corrupted>` (or the phase's category suffix).
3. Add a `## Phase <n>` table above with expected results.
