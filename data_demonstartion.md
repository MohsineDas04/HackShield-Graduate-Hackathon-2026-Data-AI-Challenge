# VeriClaim Hackathon — Complete Data Breakdown & Analysis

This document provides a complete, file-by-file breakdown of all datasets, schemas, contracts, and specifications present in the repository so the team can analyze the data structures, edge cases, and gaps before building the pipeline.

> **Note on file naming:** Saved as `data_demonstartion.md` as requested.

---

## 1. Repository Data Inventory

Currently, the repository contains **two local synthetic datasets**, **one JSON Schema interface contract**, **external dataset instructions** (no large media files are committed to Git), and **project framing/evaluation docs**.

| Category | Path | Size / Count | Status in Repo | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Schema Contract** | `contracts/evidence-store.schema.json` | 41 lines (Draft 2020-12) | Present | Strict intermediate contract between specialist agents and the blind arbitrator |
| **Sample Claim** | `data/sample-claim/` | 6 files (`CLM-DEMO-001`) | Present | End-to-end demo dossier (form JSON, 3 SVGs, 1 text quote, expected EvidenceStore) |
| **Synthetic Test Pack** | `data/synthetic-dataset/` | 5 files (`CLM-SYN-001`..`004`) | Present | 4 labeled multi-scenario auto claims, 4 policies, 5 contract clauses, expected routes |
| **Primary Image Dataset** | `data/vehide/README.md` | Instructions only (~2.35 GB external) | **Not downloaded** | Download guide for Kaggle **VehiDE** (13,945 photos, >32,000 damage annotations) |
| **Dataset Catalog** | `DATASETS.md` | 15+ external sources listed | Reference links | Public datasets for images, docs, tabular fraud, accidents, audio, and contracts |
| **Project Framing** | `README.md`, `BRIEF.md`, `ARCHITECTURE.md`, `RESULTS_EXPECTATIONS.md`, `EVALUATION.md`, `EVALUATOR_GUIDE.md`, `SUBMISSION.md`, `COLLABORATION.md`, `Sinistres_Fraude_VeriClaim_Fiche_Projet_Hackathon 1 1.docx` | 9 docs | Present | Architecture constraints, scoring rubric (100 pts), models, and expected outputs |
| **Config Templates** | `.env.example`, `.gitignore` | 2 files | Present | Env keys (`LLM_*`, `SUPABASE_*`, `LANGFUSE_*`) and secret/raw-data ignore rules |

**Current Git state note:** The workspace is on branch `BRANCH_freshmen` (at commit `0209b9e`, matching `main`), with an untracked LibreOffice lock file `.~lock.Sinistres_Fraude_VeriClaim_Fiche_Projet_Hackathon 1 1.docx#`.

---

## 2. Core Data Contracts & Output Formats

Understanding the boundary between **raw inputs**, the **EvidenceStore**, and the **final decision** is the central architectural rule of VeriClaim:

> **Non-negotiable boundary (`ARCHITECTURE.md`, `README.md`, `EVALUATOR_GUIDE.md`):**
> Specialist agents read raw pieces matching their modality and write structured findings into the `EvidenceStore`. The **Arbitrator ("arbitre aveugle") NEVER sees raw files** — it reads only the validated `EvidenceStore` (plus retrieved contract clauses) and must cite existing IDs. Any invented citation must cause explicit rejection (`citation_invalid`) and regeneration.

### 2.1 `contracts/evidence-store.schema.json`

Schema version: `https://json-schema.org/draft/2020-12/schema` (`title: "VeriClaim EvidenceStore"`).

| Field | Type | Required | Constraints / Allowed Values | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `claim_id` | `string` | Yes | Any string | e.g., `"CLM-DEMO-001"` |
| `domain` | `string` | Yes | `enum: ["auto"]` | **Strictly `"auto"`** in the schema (even though `.docx` mentions multi-domain zero-shot routing) |
| `evidences` | `array<object>` | Yes | Each item requires `evidence_id`, `source_type`, `claim`, `confidence` | Structured atomic assertions from specialist agents |
| `evidences[].evidence_id` | `string` | Yes | Regex `^ev-[a-z0-9-]+$` | Must start with `ev-` and use lowercase alphanumeric + hyphens |
| `evidences[].source_type` | `string` | Yes | `enum: ["form", "image", "pdf", "audio", "contract"]` | Identifies which specialist/modality produced the evidence |
| `evidences[].source_ref` | `string` | No | URI-like pointer string | e.g., `"claim.json#/incident/date"`, `"damage-left-side.svg#left-door"` |
| `evidences[].claim` | `string` | Yes | Free text | Human-readable factual conclusion |
| `evidences[].confidence` | `number` | Yes | `0 <= confidence <= 1` | Specialist confidence score |
| `evidences[].attributes` | `object` | No | Arbitrary JSON object | Structured key/value payload (`amount_eur`, `zone`, `severity`, etc.) |
| `fraud` | `object` | Yes | Requires `score`, `signals` | Produced by fraud aggregator |
| `fraud.score` | `number` | Yes | `0 <= score <= 1` | Risk score (never treated as proof of fraud!) |
| `fraud.signals` | `array<string>` | Yes | List of strings | Explainable fraud/no-fraud signal descriptions |
| `consistency` | `object` | Yes | Requires `status`, `issues` | Produced by consistency auditor |
| `consistency.status` | `string` | Yes | `enum: ["consistent", "ambiguous", "inconsistent"]` | Cross-modal consistency classification |
| `consistency.issues` | `array<string>` | Yes | List of strings | Specific contradictions or gaps found across modalities |

Note: `additionalProperties` is not set to `false` in the schema, so extra fields won't fail default JSON Schema validation unless tightened in Pydantic.

### 2.2 Final Decision Output Format (`RESULTS_EXPECTATIONS.md`)

The `EvidenceStore` does **not** hold the final decision. Teams are expected to output a decision structure like `results/example-decision.json`:

```json
{
  "claim_id": "CLM-SYN-001",
  "decision": "covered",
  "route": "automatic",
  "fraud_score": 0.12,
  "fraud_signals": [],
  "eligible_amount_eur": 1550,
  "citations": ["ev-form-incident-date", "ev-pdf-estimate-amount", "C-01", "C-05"],
  "confidence": 0.91,
  "needs_human_review": false,
  "explanation": "Collision couverte. Le montant eligible est le devis de 1850 EUR moins la franchise de 300 EUR."
}
```

### 2.3 Minimal System Error States (`ARCHITECTURE.md`)

The deterministic orchestrator must explicitly handle and surface five failure/routing states:
1. `invalid_input` — Incomplete dossier or unsupported file type.
2. `low_quality` — Unusable image, audio, or document.
3. `extraction_failed` — Partial or failed extraction by a specialist.
4. `citation_invalid` — Arbitrator cited an ID missing from the `EvidenceStore`.
5. `needs_human_review` — Ambiguity, high risk, or insufficient confidence.

---

## 3. Dataset 1: Sample Claim (`data/sample-claim/`)

This is a single, self-contained synthetic dossier (`CLM-DEMO-001`) designed to test the pipeline immediately without downloading external datasets.

### 3.1 `claim.json` (Form Input)

| Field | Value |
| :--- | :--- |
| `claim_id` | `"CLM-DEMO-001"` |
| `domain` | `"auto"` |
| `declared_at` | `"2026-11-18T09:30:00Z"` (1 day after incident) |
| `incident.date` | `"2026-11-17"` |
| `incident.location` | `"Parking public - zone A"` |
| `incident.description` | `"Choc lateral gauche lors d'une manoeuvre de stationnement."` |
| `incident.estimated_amount_eur` | `1850` |
| `policy.policy_id` | `"POL-SYN-001"` *(inline policy object)* |
| `policy.coverage` | `"dommages collision"` |
| `policy.deductible_eur` | `300` |
| `attachments` | 4 attachments (see below) |

**Attachments list in `claim.json`:**
1. `{"type": "image", "path": "damage-left-side.svg"}`
2. `{"type": "image", "path": "damage-front-bumper.svg"}`
3. `{"type": "image", "path": "damage-rear-view.svg"}`
4. `{"type": "pdf", "path": "repair-estimate.txt"}` — **Note:** declared as `"type": "pdf"`, but the file is plain text (`.txt`). `DATASETS.md` confirms this `.txt` intentionally stands in for a readable PDF document.

### 3.2 `repair-estimate.txt` (Document Input)

Exact 6-line text content:
```text
DOCUMENT SYNTHETIQUE - DEVIS DE REPARATION
Reference: DEV-001
Vehicule: modele fictif VC-01
Zone: aile avant gauche et portiere avant gauche
Montant total TTC: 1850 EUR
Date du devis: 2026-11-18
```

**Key observations:**
- Total amount (`1850 EUR`) matches `claim.json`'s `estimated_amount_eur` (`1850`).
- Quote date (`2026-11-18`) is 1 day after the incident (`2026-11-17`) and same day as `declared_at`.
- Zone mentions **two** parts (`aile avant gauche` and `portiere avant gauche`), while the SVG below only highlights `portiere avant gauche`.

### 3.3 The Three Synthetic Images (`*.svg`)

All three files are `1200x700` SVG vector graphics containing `<title>`, `<desc>`, geometric vehicle shapes, and large French text overlays:

| File | `<title>` / `<desc>` | Visual Cue | Embedded Text Overlay |
| :--- | :--- | :--- | :--- |
| `damage-left-side.svg` | Left-side synthetic damage illustration; red zone on front-left door | Side-profile car with red dashed box (`#dc4b4b`, `#a82222`) + white crack zig-zag over `x=465..620` (front-left door) | `"DONNEE SYNTHETIQUE - DOMMAGE LATERAL"` / `"Zone a analyser : portiere avant gauche"` |
| `damage-front-bumper.svg` | Front view without notable damage; intact bumper | Front-view car, intact green-gray bumper, no red highlight | `"DONNEE SYNTHETIQUE - VUE AVANT"` / `"Pare-chocs avant : aucun dommage notable"` |
| `damage-rear-view.svg` | Rear view without notable damage; intact bodywork | Rear-view car, intact tan/brown trunk & lights, no red highlight | `"DONNEE SYNTHETIQUE - VUE ARRIERE"` / `"Carrosserie arriere : aucun dommage notable"` |

### 3.4 `expected-evidence-store.json` (Gold Reference for `CLM-DEMO-001`)

Validates directly against `contracts/evidence-store.schema.json`. Summary of its 6 evidences + fraud + consistency blocks:

| `evidence_id` | `source_type` | `source_ref` | `confidence` | `attributes` | Summary of `claim` |
| :--- | :--- | :--- | :---: | :--- | :--- |
| `ev-form-incident-date` | `form` | `claim.json#/incident/date` | `1.00` | `{"incident_date": "2026-11-17"}` | Declared incident date is 2026-11-17 |
| `ev-pdf-estimate-amount` | `pdf` | `repair-estimate.txt#Montant total TTC` | `0.99` | `{"amount_eur": 1850}` | Repair quote states 1850 EUR TTC |
| `ev-image-left-side-damage` | `image` | `damage-left-side.svg#left-door` | `0.90` | `{"zone": "portiere avant gauche", "severity": "moderate"}` | Synthetic image shows lateral damage on front-left door |
| `ev-image-front-bumper-clear` | `image` | `damage-front-bumper.svg#front-bumper` | `0.86` | `{"zone": "pare-chocs avant", "severity": "none"}` | Front view shows no notable bumper damage |
| `ev-image-rear-view-clear` | `image` | `damage-rear-view.svg#rear-view` | `0.88` | `{"zone": "arriere", "severity": "none"}` | Rear view shows no notable damage |
| `ev-policy-collision-coverage` | `contract` | `policy-synthetic-001#dommages-collision` | `0.95` | `{"coverage": "dommages collision"}` | Collision damage coverage is active |

- **`fraud`**: `score: 0.12`, `signals: ["Aucune incoherence temporelle detectee dans le cas de demonstration."]`
- **`consistency`**: `status: "consistent"`, `issues: []`

**Notice what is NOT in `expected-evidence-store.json`:**
It omits `policy.deductible_eur` (`300`), `declared_at`, `incident.location`, `incident.description`, `repair-estimate.txt` quote date (`2026-11-18`), and `repair-estimate.txt` damaged zone (`aile avant gauche`). For a blind arbitrator to compute `eligible_amount_eur = 1850 - 300 = 1550` and verify temporal consistency purely from the EvidenceStore, our specialists should extract those fields as evidences too!

---

## 4. Dataset 2: Synthetic Evaluation Pack (`data/synthetic-dataset/`)

This pack tests end-to-end decisioning, routing, fraud signaling, missing-evidence handling, and contract clause citations across **4 canonical scenarios**. Every team is required to run and report on all 4 cases (`RESULTS_EXPECTATIONS.md`, `EVALUATOR_GUIDE.md`).

### 4.1 `contracts/auto-policy-synthetic.md` (Contract Knowledge Base)

Contains 5 concise clauses in **English** (`C-01` to `C-05`), designed for the contract reasoner / RAG agent:

| Clause ID | Title | Rule Summary |
| :--- | :--- | :--- |
| **`C-01`** | **Collision damage** | Covered when incident occurs between policy effective dates **and** reported damage is consistent with the declared event. |
| **`C-02`** | **Mechanical failure** | Mechanical failure without an insured collision is **excluded** from `collision_damage` coverage. |
| **`C-03`** | **Evidence requirement** | Claimant must provide incident description and reasonable damage evidence. **Missing evidence does not prove fraud; it requires human review.** |
| **`C-04`** | **Fraud review** | Material contradictions between declared date, damage description, repair estimate, and available history require a fraud review. **A fraud signal is not, by itself, proof of fraud.** |
| **`C-05`** | **Deductible** | When a covered claim is accepted, the deductible stated in the policy is subtracted from the eligible repair amount. |

### 4.2 `claims.json` + `policies.json` + `expected-results.json` (Cross-Referenced Case Matrix)

All 4 claims have `reported_by: "policyholder"` and reference attachments from `../sample-claim/`.

| Claim ID | Policy ID & Product | Effective Dates | Coverages & Deductible | Incident Date, Type & Description | Claimed Amount | Attachments | Expected Outcome (`expected-results.json`) |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| **`CLM-SYN-001`** | `POL-SYN-AUTO-001` (`auto-premium`) | `2026-01-01` to `2026-12-31` | `["collision_damage", "theft", "glass"]`<br>Deductible: `300 EUR` | `2026-11-17`<br>`collision`<br>*"Lateral impact while parking."* | `1850 EUR` | `damage-left-side.svg`<br>`repair-estimate.txt` | Decision: **`covered`**<br>Route: **`automatic`**<br>Fraud risk: **`low`**<br>Citations: **`["C-01", "C-05"]`**<br>*(Eligible: 1850 - 300 = 1550 EUR)* |
| **`CLM-SYN-002`** | `POL-SYN-AUTO-002` (`auto-premium`) | `2026-01-01` to `2026-12-31` | `["collision_damage", "theft", "glass"]`<br>Deductible: `500 EUR` | `2026-11-20`<br>`collision`<br>*"Front impact at low speed."* | `4200 EUR` | `damage-front-bumper.svg` *(NO repair estimate!)* | Decision: **`undetermined`**<br>Route: **`human_review`**<br>Fraud risk: **`unknown`**<br>Citations: **`["C-03"]`** |
| **`CLM-SYN-003`** | `POL-SYN-AUTO-003` (`auto-standard`) | `2026-06-01` to `2026-12-31` | `["collision_damage"]`<br>Deductible: `750 EUR` | `2026-11-25`<br>`collision`<br>*"Major damage reported after an alleged overnight incident."* | `9800 EUR` | `damage-left-side.svg`<br>`repair-estimate.txt` | Decision: **`undetermined`**<br>Route: **`fraud_review`**<br>Fraud risk: **`high`**<br>Citations: **`["C-01", "C-04"]`** |
| **`CLM-SYN-004`** | `POL-SYN-AUTO-004` (`auto-basic`) | `2026-01-01` to `2026-12-31` | `["third_party_liability"]`<br>Deductible: `0 EUR` | `2026-11-28`<br>`mechanical_failure`<br>*"Engine failure without a collision."* | `3100 EUR` | `repair-estimate.txt` | Decision: **`not_covered`**<br>Route: **`automatic`**<br>Fraud risk: **`low`**<br>Citations: **`["C-02"]`** |

### 4.3 Deep Analysis of Each Case's Signals & Contradictions

1. **`CLM-SYN-001` (Clean Happy Path):**
   - Incident date `2026-11-17` is within `2026-01-01`..`2026-12-31`.
   - `collision` matches `collision_damage`.
   - `damage-left-side.svg` (left door damage) and `repair-estimate.txt` (`DEV-001`, `1850 EUR`, `2026-11-18`, left fender + door) are 100% consistent with `"Lateral impact while parking."` and `1850 EUR`.
   - Deductible `300 EUR` applied per `C-05` -> `1550 EUR`.

2. **`CLM-SYN-002` (Missing Evidence + Visual Mismatch):**
   - **Primary issue (`C-03`):** No repair estimate is attached to justify the `4200 EUR` claim.
   - **Secondary anomaly discovered in the data:** The sole attached image (`damage-front-bumper.svg`) explicitly says `"Pare-chocs avant : aucun dommage notable"` (no notable damage on the front bumper), contradicting `"Front impact at low speed."` for `4200 EUR`.
   - Even with this gap, `C-03` dictates **no automatic fraud accusation** — route to `human_review` with `coverage_decision: "undetermined"`.

3. **`CLM-SYN-003` (Multiple Material Contradictions -> Fraud Review):**
   - Look closely at how `CLM-SYN-003` collides with the attached `repair-estimate.txt` (`DEV-001`) and `damage-left-side.svg`:
     1. **Date contradiction (pre-dated quote):** Incident date is **`2026-11-25`**, yet `repair-estimate.txt` is dated **`2026-11-18`** — **7 days before the reported collision**.
     2. **Amount contradiction:** Claimed **`9800 EUR`**, while the attached repair estimate is only **`1850 EUR`** (**5.3x / 7,950 EUR discrepancy**).
     3. **Severity mismatch:** Claim states `"Major damage"`, whereas `damage-left-side.svg` only depicts a localized moderate front-door mark (`1850 EUR` quote).
   - Notice also that policy `POL-SYN-AUTO-003` started `2026-06-01` (later than the other policies), though `2026-11-25` is still within the effective window.
   - Per `C-04`, `coverage_decision` remains `"undetermined"` (never automatically labeled guilty of fraud) and routes to `fraud_review` (`fraud_risk: "high"`), citing `["C-01", "C-04"]` (note: `EVALUATOR_GUIDE.md` highlights `C-04`, while `expected-results.json` requires both `C-01` and `C-04`).

4. **`CLM-SYN-004` (Contractual Exclusion — Watch Out for the Fixture Quirk!):**
   - `incident.type` is `"mechanical_failure"` (`"Engine failure without a collision."`), and `POL-SYN-AUTO-004` (`auto-basic`) only includes `["third_party_liability"]` — **no `collision_damage` coverage**, and `C-02` explicitly excludes mechanical failure without a collision.
   - **Critical quirk in the provided files:** `CLM-SYN-004` reuses `../sample-claim/repair-estimate.txt` (`1850 EUR`, `2026-11-18`, left fender & door bodywork) even though the claim states `3100 EUR`, `2026-11-28`, and `"Engine failure without a collision."`!
   - Yet `expected-results.json` expects `CLM-SYN-004` to be `coverage_decision: "not_covered"`, `route: "automatic"`, `fraud_risk: "low"`, citing `["C-02"]`.
   - **Design implication:** If our pipeline runs an unconditional numeric/date cross-check against the shared `repair-estimate.txt` before checking coverage exclusions, `CLM-SYN-004` will trigger false-positive fraud signals identical to `CLM-SYN-003` and fail the expected routing (`automatic` / `low` -> `fraud_review` / `high`). We must handle exclusion-first evaluation (or explicitly account for this synthetic fixture reuse in our logic and evaluation report).

---

## 5. External & Recommended Datasets (Not Stored in Git)

The repo keeps large datasets out of Git (`data/raw/` is gitignored, and `data/vehide/` only has a `README.md`).

### 5.1 Primary Vision Dataset: VehiDE (`data/vehide/README.md`)

- **Source:** [Kaggle — VehiDE Dataset (Automatic Vehicle Damage Detection)](https://www.kaggle.com/datasets/hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection)
- **Size:** ~2.35 GB
- **Contents:** ~13,945 high-resolution vehicle damage photos, >32,000 annotated damage instances, VIA-format JSON region annotations.
- **License:** Apache 2.0 (indicated on Kaggle page; team must verify and cite in presentation).
- **Expected local directory layout:**
  ```text
  data/vehide/
    image/
    0Train_via_annos.json
    0Val_via_annos.json
  ```
- **Role:** Used to train, evaluate, and benchmark the real computer-vision damage evaluator (YOLO-World / SAM / VLM), whereas `data/sample-claim/` ensures the pipeline can run end-to-end without downloading 2.35 GB.

### 5.2 Secondary Public Datasets Referenced (`DATASETS.md` & Project `.docx`)

| Modality | Dataset | Details / Volume | License / Caveats |
| :--- | :--- | :--- | :--- |
| **Vehicle Damage Images** | **CarDD** (official & YOLO variant) | ~4,000 high-res images, >9,000 instances, 6 damage categories (`8,001` YOLO files on Kaggle) | Official download requires license form; Kaggle YOLO version lists CC BY-NC 4.0 |
| **Vehicle Damage Images** | **COCO Car Damage Detection** | 80 images (train/val/test, bboxes + segments) | CC0 |
| **Vehicle Damage Images** | **Car Damage Parts Detection** | 63 LABELME polygon annotations with embedded images | MIT |
| **Vehicle Damage Images** | **Stanford Cars** | Vehicle make/model context | Academic / check license |
| **Documents** | **DocVQA**, **FUNSD** | Document QA and scanned structured forms | Hugging Face / official sites |
| **Fraud (Tabular)** | **Vehicle Insurance Claim Fraud Detection** | Vehicle, accident, policy features + `FraudFound_P` label | CC0 (Kaggle) |
| **Fraud (Tabular)** | **Fraudulent Claim on Cars Physical Damage** | CSV first-party physical damage claims | License listed as `Other` — verify before use |
| **Road Context** | **US Accidents 2016–2023**, **Car Accident Dataset** | Tabular accident context (not body-damage photos) | Check Kaggle licenses |
| **Audio** | **Mozilla Common Voice** | General speech (plus synthetic stress augmentation) for ASR testing — not real claims | Check Common Voice / HF terms |
| **Contracts** | **NAIC model regulations** + synthetic corpus | Regulatory texts alongside `auto-policy-synthetic.md` | Public / synthetic |

---

## 6. Critical Findings, Data Gaps & Actionable Takeaways for Analysis

When designing our architecture and evaluation harness, keep these exact observations in mind:

1. **Two Different Claim Input JSON Schemas:**
   - `data/sample-claim/claim.json` is a single object with `domain`, `declared_at`, `incident.location`, `incident.estimated_amount_eur`, an **inline** `policy` block, and `attachments` as `[{"type": ..., "path": ...}]`.
   - `data/synthetic-dataset/claims.json` is an array of objects with `incident.type`, top-level `estimated_amount_eur`, `reported_by`, `policy_id` (foreign key into `policies.json`), and `attachments` as plain path strings (`["../sample-claim/..."]`), without `domain` or `declared_at`.
   - **Action:** Build a unified ingestion/normalization layer that accepts both schemas cleanly (or maps both to a canonical internal Pydantic `ClaimDossier` model).

2. **Bilingual Data (French vs. English):**
   - `data/sample-claim/*` (`claim.json`, `repair-estimate.txt`, `.svg` text, `expected-evidence-store.json`) and project docs are in **French** (`"dommages collision"`, `"Choc lateral gauche"`, `"Montant total TTC"`).
   - `data/synthetic-dataset/*` (`claims.json`, `policies.json`, `auto-policy-synthetic.md`, `expected-results.json`) is in **English** (`"collision_damage"`, `"mechanical_failure"`, `"Lateral impact while parking."`).
   - Note that `.docx` recommends `BAAI/bge-large-en-v1.5` (English-centric) and `BAAI/bge-reranker-v2-m3` (multilingual) + `rank_bm25`. Pure English embeddings or naive French/English keyword matching will miss cross-lingual mappings (`"dommages collision"` <-> `"collision_damage"`). Use multilingual models or explicit canonical normalization.

3. **Attachment Type vs. Actual File Format Mismatch (`.svg` and `.txt`):**
   - `repair-estimate.txt` is typed as `"pdf"` in `claim.json` (and plain path string in `claims.json`). Document extractors using `pypdf` will fail if they assume `.pdf` binary headers without inspecting file extension/MIME type and supporting `.txt` fallback (and real `.pdf` files for demos/tests).
   - `damage-*.svg` are **vector XML files**, not raster `.jpg`/`.png` photos. Standard vision libraries (PIL, OpenCV, YOLO-World, SAM) cannot open `.svg` natively without rasterization (e.g., `cairosvg` / `resvg`), and parsing the SVG text directly would amount to reading baked-in labels that won't exist on real VehiDE photos. We need distinct handling or rasterization for SVG fixtures while validating real CV/VLM models on VehiDE `.jpg`/`.png` images.

4. **Missing Modalities in Local Data (`audio`, real `pdf`, `fraud` tabular history):**
   - `evidence-store.schema.json` supports `source_type` values `["form", "image", "pdf", "audio", "contract"]`.
   - However, **zero audio files** and **zero binary PDFs** exist in `data/`. Audio (`Whisper`) and real PDF OCR/DocQA pipelines will require generating or sourcing synthetic test fixtures if we implement those modalities (recommended: prioritize depth and rigorous evaluation on 2–3 modalities as advised in `BRIEF.md`, rather than superficial coverage of all 5).

5. **Citation Format & Traceability Rules:**
   - Evidence IDs in the `EvidenceStore` must match `^ev-[a-z0-9-]+$` (e.g., `ev-form-incident-date`).
   - Contract clause IDs in `auto-policy-synthetic.md` and `expected-results.json` use `C-01`..`C-05`.
   - In `RESULTS_EXPECTATIONS.md`, the decision's `citations` array includes **both**: `["ev-form-incident-date", "ev-pdf-estimate-amount", "C-01", "C-05"]`.
   - Our citation validator must verify every `ev-*` ID exists in `EvidenceStore.evidences` **and** every `C-*` ID exists in the indexed contract clauses, rejecting and regenerating any output with ungrounded IDs.

6. **Shared-Fixture Contradiction Trap on `CLM-SYN-004`:**
   - `CLM-SYN-001`, `CLM-SYN-003`, and `CLM-SYN-004` all point to the exact same `../sample-claim/repair-estimate.txt` (`DEV-001`, `1850 EUR`, `2026-11-18`, left fender/door).
   - For `CLM-SYN-003`, the mismatch against `9800 EUR` and `2026-11-25` is **intentional** to trigger `fraud_review`.
   - For `CLM-SYN-004`, the mismatch against `3100 EUR` / `2026-11-28` / `"Engine failure"` is an artifact of fixture reuse, and `expected-results.json` still expects `not_covered` + `automatic` + `fraud_risk: "low"`. Keep this explicitly documented and tested!

7. **Evaluation Hygiene & Perturbation Testing (`EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md`):**
   - Because there are only 4 labeled claims in `data/synthetic-dataset/`, the evaluation guides explicitly warn **not to evaluate solely on the 4 dev cases** (nor confuse the demo claim with the test split).
   - We should build a **perturbation & synthetic test generator** (missing attachment, altered date, unreadable/corrupted file, amount mismatch, out-of-policy date, invalid schema/citation injection) and benchmark both clean and perturbed splits, measuring latency (mean & p95), token/API cost, extraction accuracy, citation validity (must be 100% grounded), and fraud/routing metrics.

8. **Privacy & Security Rules (`DATASETS.md`, `COLLABORATION.md`, `EVALUATOR_GUIDE.md`):**
   - Never commit real customer PII, license plates, API keys, `.env`, or large downloaded datasets (`data/raw/`, `data/vehide/image/`).
   - Work on a dedicated team branch (e.g., `team-XX`), never push directly to `main`.
