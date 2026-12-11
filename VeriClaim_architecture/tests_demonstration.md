# Testing Dossiers Demonstration (`testing_dossiers/`)

Simple guide to the organized test dossiers inside `VeriClaim_ressources/Project_data/testing_dossiers/`.
Naming convention: `<case_type>_<healthy|corrupted>`. This file grows as new pipeline phases are implemented.

---

## Folder Structure

```text
VeriClaim_ressources/Project_data/testing_dossiers/
└── phase_1/
    ├── healthy_dossiers/      # 8 valid auto dossiers (varying difficulty & structure)
    └── corrupted_dossiers/    # 8 broken, invalid, mismatched, or adversarial dossiers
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
