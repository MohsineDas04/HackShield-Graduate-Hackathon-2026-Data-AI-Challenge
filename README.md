# VeriClaim — Multimodal Insurance Claim Verification & Arbitration

**VeriClaim** is an AI engineering prototype for triaging and arbitrating automotive insurance claims. Given a claim dossier (structured form data, damage photos, repair estimates/documents, and optional audio), the system extracts structured findings into a typed `EvidenceStore`, cross-checks contract clauses and fraud signals, and produces a verifiable coverage decision, risk score, and settlement draft—or routes ambiguous/high-risk cases to human review.

> **Living Document Notice:** This `README.md` is the central entry point for the repository. As new phases, modules, tests, and docs are added, extend the relevant tables and sections below rather than duplicating detailed specs here.

---

## 1. Codebase Architecture (4-Pillar Workspace)

The repository is organized into **four top-level directories**, separating the core application, system architecture docs, standalone test scripts, and hackathon reference data:

```text
.
├── VeriClaim/                                  # Core application package (models -> tools -> middleware -> engine)
│   ├── models/                                 # Pydantic schemas (Claim, Policy, Classification, Specialist, Clause, EvidenceStore, Decision)
│   ├── tools/                                  # Bulletproof reusable I/O, BM25 RAG & LLM wrappers (TOOL_file_reader, TOOL_llm, TOOL_contract_rag)
│   ├── middleware/                             # Validation, linking & rules (MID_dossier_validator, MID_evidence_builder, MID_policy_gates, MID_fraud_rules, MID_consistency_checks, MID_arbitration_guardrails)
│   ├── engine/                                 # Pipeline phases 1–4 & main runner (PHASE_1_*, PHASE_2_*, PHASE_3_*, PHASE_4_*, ENGINE_runner)
│   ├── backend/                                # FastAPI REST server, upload/job manager & Uvicorn launcher (app, job_manager, schemas, run_server)
│   └── frontend/                               # Next.js + TailwindCSS web app (Upload -> 4-step Waiting -> Clean Results & localStorage Dashboard)
├── VeriClaim_architecture/                     # Architecture specs, data analysis & test docs
│   ├── data_demonstartion.md                   # Detailed breakdown of starter datasets, schemas & edge cases
│   ├── dirs_specifications.md                  # Folder specs & dependency rules inside VeriClaim/
│   ├── tests_demonstration.md                  # Phase-by-phase testing dossier guide (Phase 1, 2 & 3 suites)
│   └── projectArchitecture.tldr                # Visual architecture diagram
├── VeriClaim_implementation/                   # Standalone smoke & integration test scripts
│   └── TESTS/
│       ├── chatCompletion_TEST.py              # LiteLLM connectivity smoke test
│       ├── imageAnalysis_TEST.py               # Vision model structured damage test
│       ├── zeroshotClassifier_TEST.py          # Zero-shot classifier prototype test
│       ├── phaseingestionClassification_TEST.py# Full Phase 1 suite across all 16 healthy & corrupted dossiers
│       ├── filesAnalyses_TEST.py               # Phase 2 multimodal analyzer test script
│       ├── thirdphaseEvidence_TEST.py          # Full Phase 3 stress suite (12 dossiers + edge cases + schema validation)
│       └── fourthphaseDecision_TEST.py         # Full Phase 4 stress suite (12 dossiers + blind/citation/letter guards + bundles)
├── results/                                    # Generated per-claim bundles (evidence_store.json, decision.json, settlement_letter.txt, metrics.json)
├── VeriClaim_ressources/                       # Hackathon starter kit, contracts, datasets & evaluation rules
│   ├── Project_contracts/
│   │   └── evidence-store.schema.json
│   ├── Project_requirements/
│   │   ├── ARCHITECTURE.md
│   │   ├── BRIEF.md
│   │   ├── README.md                           # Original hackathon starter README
│   │   ├── RESULTS_EXPECTATIONS.md
│   │   └── Sinistres_Fraude_VeriClaim_Fiche_Projet_Hackathon 1 1.docx
│   └── Project_data/
│       ├── testing_dossiers/
│       │   ├── phase_1/                        # 8 healthy + 8 corrupted standardized test dossiers
│       │   ├── phase_2/                        # 12 multimodal test dossiers (images, PDFs/TXT, audio)
│       │   ├── phase_3/                        # 12 policy, coherence & fraud dossiers + auto-policy-extended.md
│       │   └── phase_4/                        # 12 blind arbitration, payout math & letter-drafting dossiers
│       ├── sample-claim/                       # CLM-DEMO-001 end-to-end synthetic dossier
│       ├── synthetic-dataset/                  # CLM-SYN-001..004 labeled test pack + policies + clauses
│       ├── vehide/                             # Download instructions for Kaggle VehiDE (~13.9k photos)
│       ├── COLLABORATION.md
│       ├── DATASETS.md
│       ├── EVALUATION.md
│       ├── EVALUATOR_GUIDE.md
│       └── SUBMISSION.md
├── .env.example                                # Environment variable template (LLM, Supabase, Langfuse)
├── .gitignore
├── Makefile                                    # One-command runner for install, full-stack dev, builds, tests & graphify
└── pyproject.toml                              # Python >=3.10 dependencies & project config
```

### Purpose of Each Directory & Scaling Rules

| Directory | Responsibility | What Goes Here as the Project Grows |
| :--- | :--- | :--- |
| **`VeriClaim/`** | **Core Application (`models` <-- `tools` <-- `middleware` <-- `engine`)** | All production Python modules following [`dirs_specifications.md`](VeriClaim_architecture/dirs_specifications.md): `MODEL_*.py`, `TOOL_*.py`, `MID_*.py`, `PHASE_*.py`, and `ENGINE_runner.py`. |
| **`VeriClaim_architecture/`** | **Design, Data & Test Specs** | Architecture diagrams, directory specs, data breakdowns, and phase test catalogs (`tests_demonstration.md`). |
| **`VeriClaim_implementation/`** | **Test Scripts & Prototypes** | `<feature>_TEST.py` validation scripts and integration test suites under `TESTS/`. |
| **`VeriClaim_ressources/`** | **Reference Kit & Test Data** | Official hackathon requirements, JSON contracts, evaluation rubrics, synthetic datasets, and phase-grouped `testing_dossiers/`. |

> **Scalability Convention:** Keep `VeriClaim/` strictly layered (`models/` <-- `tools/` <-- `middleware/` <-- `engine/`), communicate via Pydantic models aligned with [`evidence-store.schema.json`](VeriClaim_ressources/Project_contracts/evidence-store.schema.json), and add corresponding test dossiers under `testing_dossiers/phase_<n>/`.

---

## 2. System Pipeline Architecture

At runtime, VeriClaim follows a **deterministic orchestration + blind arbitrator** pattern (see [`VeriClaim_ressources/Project_requirements/ARCHITECTURE.md`](VeriClaim_ressources/Project_requirements/ARCHITECTURE.md)):

```mermaid
flowchart TD
    A["Incoming Claim Dossier (JSON + Attachments)"] --> B["Phase 1: Validation, Policy Link & Zero-Shot Classification"]
    B --> C["Deterministic Orchestrator (Code, not LLM)"]
    C --> D1["Form Specialist"]
    C --> D2["Vision Specialist"]
    C --> D3["Document / PDF Specialist"]
    C --> D4["Audio Specialist (optional)"]
    D1 & D2 & D3 & D4 --> E["Validated EvidenceStore (Typed Boundary)"]
    E --> F1["Contract Reasoner (RAG + Clause Citations)"]
    E --> F2["Fraud Aggregator (Explainable Signals)"]
    F1 & F2 --> G["Consistency Auditor"]
    G --> H["Blind Arbitrator (Reads EvidenceStore ONLY)"]
    H --> I{"Citation & Schema Validator"}
    I -- "Invalid ID" --> J["Reject & Regenerate / Flag citation_invalid"]
    I -- "Valid" --> K["Decision / Human Review / Fraud Review + Output Letter"]
```

### Non-Negotiable Architectural Principles
1. **Code-Driven Orchestration:** Control flow, retries, routing, and failure states are deterministic Python code—never delegated to an LLM.
2. **Strict `EvidenceStore` Boundary:** Specialists process raw files (`form`, `image`, `pdf`, `audio`, `contract`) and emit atomic `ev-*` claims into the `EvidenceStore`. **The Arbitrator never accesses raw files.**
3. **Zero Ungrounded Citations:** Every decision claim must cite an existing `evidence_id` (`^ev-[a-z0-9-]+$`) or contract clause ID (`C-01`..`C-05`). Invalid citations must fail loudly (`citation_invalid`).
4. **Explicit Failure & Routing States:** `invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, and `needs_human_review`.
5. **Human-in-the-Loop for Ambiguity & Fraud:** Missing evidence (`C-03`) routes to `human_review`; material contradictions (`C-04`) raise fraud signals and route to `fraud_review`—never an automatic accusation of fraud.

---

## 3. Getting Started

### Prerequisites
- **Python `>= 3.10`**
- [`uv`](https://docs.astral.sh/uv/) (recommended) or `pip`
- An API key for your configured LLM provider (LiteLLM compatible)

### Setup & Run

1. **Switch to your working branch** (do not push directly to `main`):
   ```bash
   git checkout -b <your-branch-name>
   ```

2. **Install dependencies:**
   ```bash
   uv sync
   ```

3. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Fill in `.env` (never commit `.env` to Git):
   - `LLM_API_KEY` — API key for the LLM provider
   - `LLM_MODEL` — LiteLLM model ID (defaults to `gemini/gemini-4-hydrogen`)
   - `SUPABASE_URL`, `SUPABASE_ANON_KEY` — *(optional)* persistence
   - `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` — *(optional)* LLMOps tracing

4. **Run everything with `Makefile` (recommended) or direct commands:**
   ```bash
   # See all available targets
   make help

   # Install both Python (uv) and Next.js (npm) dependencies
   make install

   # Start FastAPI (:8000) + Next.js (:3000) together (Upload at /, Dashboard at /dashboard)
   make dev

   # Or start backend & frontend separately
   make backend
   make frontend

   # Run a single dossier through the CLI pipeline (writes results/<claim_id>/)
   make run DOSSIER=VeriClaim_ressources/Project_data/testing_dossiers/phase_4/covered_settlement_letters/p4_01_standard_payout_settlement_en

   # Run Phase 1, 3 & 4 automated stress suites
   make test-p1
   make test-p3
   make test-p4
   ```

---

## 4. Roadmap & Component Registry

| Component | Location | Status | Notes |
| :--- | :--- | :--- | :--- |
| Data & Schema Analysis | [`VeriClaim_architecture/data_demonstartion.md`](VeriClaim_architecture/data_demonstartion.md) | Done | Starter datasets, schemas & edge cases |
| Directory & Layer Specs | [`VeriClaim_architecture/dirs_specifications.md`](VeriClaim_architecture/dirs_specifications.md) | Done | `models` / `tools` / `middleware` / `engine` conventions |
| Pydantic Data Models | [`VeriClaim/models/`](VeriClaim/models/) | Done | `Claim`, `Policy`, `DomainClassification`, `EvidenceStore`, `DecisionOutcome`, `Specialist`, `Clause` |
| Reusable File & LLM Tools | [`VeriClaim/tools/`](VeriClaim/tools/) | Done | Bulletproof file/JSON reader + LiteLLM JSON wrapper |
| Phase 1: Ingestion & Classification | [`PHASE_1_ingestion_classification.py`](VeriClaim/engine/PHASE_1_ingestion_classification.py) | Done | File/schema checks, policy link (`MID_dossier_validator`), zero-shot domain classification |
| Phase 2: Multimodal Specialists (Image, PDF, Audio) | [`PHASE_2_image_analysis.py`](VeriClaim/engine/PHASE_2_image_analysis.py), [`PHASE_2_pdf_extraction.py`](VeriClaim/engine/PHASE_2_pdf_extraction.py), [`PHASE_2_audio_analysis.py`](VeriClaim/engine/PHASE_2_audio_analysis.py) | Done | Objective vision (+ `.svg`->PNG), `pypdf`/`.txt` + scanned fallback, EN/FR audio + Python cross-check (`MID_evidence_builder`) |
| Phase 3: Contract RAG, Fraud & Consistency | [`PHASE_3_contract_reasoning.py`](VeriClaim/engine/PHASE_3_contract_reasoning.py), [`PHASE_3_fraud_scoring.py`](VeriClaim/engine/PHASE_3_fraud_scoring.py), [`PHASE_3_consistency_check.py`](VeriClaim/engine/PHASE_3_consistency_check.py) | Done | BM25 retrieval + `C-01`..`C-13` gates, weighted fraud scoring, cross-modal consistency & `evidence-store.schema.json` validation |
| Engine Runner | [`ENGINE_runner.py`](VeriClaim/engine/ENGINE_runner.py) | Done (Phases 1–4) | Deterministic CLI & pipeline entrypoint outputting `results/<claim_id>/` (`evidence_store.json`, `decision.json`, `settlement_letter.txt`, `metrics.json`) |
| Phase 1 Test Dossiers & Suite | [`phaseingestionClassification_TEST.py`](VeriClaim_implementation/TESTS/phaseingestionClassification_TEST.py) | Done (19/19 OK) | 8 healthy + 8 corrupted dossiers + extra edge cases ([`tests_demonstration.md`](VeriClaim_architecture/tests_demonstration.md)) |
| Phase 3 Test Dossiers & Suite | [`thirdphaseEvidence_TEST.py`](VeriClaim_implementation/TESTS/thirdphaseEvidence_TEST.py) | Done (15/15 OK) | 12 dossiers across 4 tiers + 3 schema/citation edge cases ([`tests_demonstration.md`](VeriClaim_architecture/tests_demonstration.md)) |
| Phase 4 Step 1: Blind Arbitration (`decision.json`) | [`PHASE_4_arbitration.py`](VeriClaim/engine/PHASE_4_arbitration.py) | Done | Strict `EvidenceStore` + `C-*` isolation, 2-retry `citation_invalid` guardrail, deterministic payout math |
| Phase 4 Step 2: Settlement / Review Letter Drafting | [`PHASE_4_letter_drafting.py`](VeriClaim/engine/PHASE_4_letter_drafting.py) | Done | Bilingual policyholder letter synchronized with verdict/payout & run bundle persistence |
| Phase 4 Test Dossiers & Suite | [`fourthphaseDecision_TEST.py`](VeriClaim_implementation/TESTS/fourthphaseDecision_TEST.py) | Done (16/16 OK) | 12 dossiers across 4 tiers + 4 guardrail/retry checks + `results/<claim_id>/` bundle verification ([`tests_demonstration.md`](VeriClaim_architecture/tests_demonstration.md)) |
| FastAPI Backend API Server | [`VeriClaim/backend/`](VeriClaim/backend/app.py) | Done | Upload/sample async jobs, live phase polling, media file serving, `results/` runs & human review endpoints |
| Next.js + TailwindCSS Frontend & Dashboard | [`VeriClaim/frontend/`](VeriClaim/frontend/src/app/page.tsx) | Done | Dual folder/file upload, 4-step waiting tracker, clean results page with image lightbox & report download, plus `localStorage` Dashboard (`/dashboard`) |
| Project Makefile | [`Makefile`](Makefile) | Done | Unified targets (`make install`, `make dev`, `make backend`, `make frontend`, `make run`, `make test-p1..p4`, `make build`, `make graph`) |

---

## 5. Key Documentation Index

- **Directory Specifications:** [`VeriClaim_architecture/dirs_specifications.md`](VeriClaim_architecture/dirs_specifications.md)
- **Test Dossiers Catalog:** [`VeriClaim_architecture/tests_demonstration.md`](VeriClaim_architecture/tests_demonstration.md)
- **Data & Edge-Case Analysis:** [`VeriClaim_architecture/data_demonstartion.md`](VeriClaim_architecture/data_demonstartion.md)
- **Project Brief & Ambition Levels:** [`VeriClaim_ressources/Project_requirements/BRIEF.md`](VeriClaim_ressources/Project_requirements/BRIEF.md)
- **Reference Pipeline Architecture:** [`VeriClaim_ressources/Project_requirements/ARCHITECTURE.md`](VeriClaim_ressources/Project_requirements/ARCHITECTURE.md)
- **EvidenceStore JSON Schema:** [`VeriClaim_ressources/Project_contracts/evidence-store.schema.json`](VeriClaim_ressources/Project_contracts/evidence-store.schema.json)
- **Expected Outputs & Metrics:** [`VeriClaim_ressources/Project_requirements/RESULTS_EXPECTATIONS.md`](VeriClaim_ressources/Project_requirements/RESULTS_EXPECTATIONS.md)
- **Evaluation Rubric & Protocol:** [`VeriClaim_ressources/Project_data/EVALUATION.md`](VeriClaim_ressources/Project_data/EVALUATION.md) & [`EVALUATOR_GUIDE.md`](VeriClaim_ressources/Project_data/EVALUATOR_GUIDE.md)
- **Datasets & Privacy Rules:** [`VeriClaim_ressources/Project_data/DATASETS.md`](VeriClaim_ressources/Project_data/DATASETS.md) & [`VeriClaim_ressources/Project_data/vehide/README.md`](VeriClaim_ressources/Project_data/vehide/README.md)
- **Submission & Git Workflow:** [`VeriClaim_ressources/Project_data/SUBMISSION.md`](VeriClaim_ressources/Project_data/SUBMISSION.md) & [`COLLABORATION.md`](VeriClaim_ressources/Project_data/COLLABORATION.md)

---

## 6. How to Update This README as You Develop

When adding a new phase, module, or test suite:
1. Place files in the appropriate layer (`VeriClaim/`, `VeriClaim_architecture/`, `VeriClaim_implementation/`, or `VeriClaim_ressources/`).
2. Update the **Directory Tree** (Section 1) only for major new modules/subdirectories.
3. Update the **Roadmap & Component Registry** (Section 4) with status and file links.
4. Keep detailed phase/test tables inside `VeriClaim_architecture/` and link them from Section 5.
