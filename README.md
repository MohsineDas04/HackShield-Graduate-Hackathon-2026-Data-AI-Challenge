# VeriClaim — Multimodal Insurance Claim Verification & Arbitration

**VeriClaim** is an AI engineering prototype for triaging and arbitrating automotive insurance claims. Given a claim dossier (structured form data, damage photos, repair estimates/documents, and optional audio), the system extracts structured findings into a typed `EvidenceStore`, cross-checks contract clauses and fraud signals, and produces a verifiable coverage decision, risk score, and settlement draft—or routes ambiguous/high-risk cases to human review.

> **Living Document Notice:** This `README.md` is the central entry point for the repository. As new modules, agents, evaluations, and docs are added, extend the relevant tables and sections below rather than duplicating detailed specs here.

---

## 1. Codebase Architecture (4-Pillar Workspace)

The repository is organized into **four top-level directories**, separating reference materials, system design, active engineering, and the core application so the codebase scales cleanly as the team iterates:

```text
.
├── VeriClaim/                        # Core product / runnable application package (in progress)
├── VeriClaim_architecture/           # Architecture specs, data analysis & design docs
│   └── data_demonstartion.md         # Detailed breakdown of all datasets, schemas & edge cases
├── VeriClaim_implementation/         # Active development, prototypes, experiments & tests
│   └── TESTS/
│       └── ApiCall_TEST.py           # LLM API connectivity smoke test (google-genai)
├── VeriClaim_ressources/             # Hackathon starter kit, contracts, datasets & evaluation rules
│   ├── Project_contracts/
│   │   └── evidence-store.schema.json
│   ├── Project_requirements/
│   │   ├── ARCHITECTURE.md
│   │   ├── BRIEF.md
│   │   ├── RESULTS_EXPECTATIONS.md
│   │   └── Sinistres_Fraude_VeriClaim_Fiche_Projet_Hackathon 1 1.docx
│   ├── Project_data/
│   │   ├── sample-claim/             # CLM-DEMO-001 end-to-end synthetic dossier
│   │   ├── synthetic-dataset/        # CLM-SYN-001..004 labeled test pack + policies + clauses
│   │   ├── vehide/                   # Download instructions for Kaggle VehiDE (~13.9k photos)
│   │   ├── COLLABORATION.md
│   │   ├── DATASETS.md
│   │   ├── EVALUATION.md
│   │   ├── EVALUATOR_GUIDE.md
│   │   └── SUBMISSION.md
│   └── README.md                     # Original hackathon starter README
├── .env.example                      # Environment variable template (LLM, Supabase, Langfuse)
├── .gitignore
└── pyproject.toml                    # Python >=3.10 dependencies & project config
```

### Purpose of Each Directory & Scaling Rules

| Directory | Responsibility | What Goes Here as the Project Grows |
| :--- | :--- | :--- |
| **`VeriClaim/`** | **Production / Core App Boundary** | Finalized application entry points, API/UI servers, packaged modules, and deployable deliverables once components graduate from experiments. |
| **`VeriClaim_architecture/`** | **Design & Analysis Hub** | System diagrams, data breakdowns, ADR/design decisions, schema mappings, latency/cost analyses, and evaluation protocols. |
| **`VeriClaim_implementation/`** | **Active Code & Testing** | Feature subdirectories (e.g., `ingestion/`, `specialists/`, `rag/`, `arbitrator/`, `fraud/`, `evals/`, `TESTS/`). Keep each concern decoupled behind typed contracts. |
| **`VeriClaim_ressources/`** | **Immutable Reference & Data** | Official hackathon requirements, JSON contracts, evaluation rubrics, synthetic datasets, and external dataset download instructions (do not mix source code here). |

> **Scalability Convention:** Every new capability added under `VeriClaim_implementation/` (or promoted to `VeriClaim/`) should be self-contained, communicate strictly via Pydantic/JSON schemas derived from [`evidence-store.schema.json`](VeriClaim_ressources/Project_contracts/evidence-store.schema.json), and ship with matching tests in `VeriClaim_implementation/TESTS/`.

---

## 2. System Pipeline Architecture

At runtime, VeriClaim follows a **deterministic orchestration + blind arbitrator** pattern (see [`VeriClaim_ressources/Project_requirements/ARCHITECTURE.md`](VeriClaim_ressources/Project_requirements/ARCHITECTURE.md)):

```mermaid
flowchart TD
    A["Incoming Claim Dossier (JSON + Attachments)"] --> B["Ingestion & Schema Normalization"]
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
- An API key for your configured LLM provider (or a local model setup)

### Setup

1. **Clone and switch to your working branch** (do not push directly to `main`):
   ```bash
   git checkout -b <your-branch-name>
   ```

2. **Install dependencies:**
   ```bash
   uv sync
   ```
   *(Or create a virtual environment and install from `pyproject.toml`.)*

3. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Fill in `.env` (never commit `.env` to Git):
   - `LLM_API_KEY` — API key for the LLM provider
   - `LLM_MODEL` — Model name (defaults to `gemini-4-hydrogen` in the current smoke test)
   - `SUPABASE_URL`, `SUPABASE_ANON_KEY` — *(optional)* persistence
   - `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` — *(optional)* LLMOps tracing

4. **Run the API connectivity smoke test:**
   ```bash
   uv run python VeriClaim_implementation/TESTS/ApiCall_TEST.py
   ```

---

## 4. Roadmap & Component Registry

Use this table to track active modules as they are built and integrated:

| Component | Target Location | Status | Notes |
| :--- | :--- | :--- | :--- |
| Data & Schema Analysis | [`VeriClaim_architecture/data_demonstartion.md`](VeriClaim_architecture/data_demonstartion.md) | Done | Covers `CLM-DEMO-001`, `CLM-SYN-001..004`, VehiDE, and schema quirks |
| LLM API Smoke Test | [`VeriClaim_implementation/TESTS/ApiCall_TEST.py`](VeriClaim_implementation/TESTS/ApiCall_TEST.py) | Done | Verifies `google-genai` + `.env` setup |
| Ingestion & Unified Claim Schema | `VeriClaim_implementation/` | Planned | Must normalize both `sample-claim/claim.json` and `synthetic-dataset/claims.json` |
| Specialist Extractors (Form, Doc, Vision) | `VeriClaim_implementation/` | Planned | Emit `EvidenceStore`-compliant `ev-*` entries |
| Contract RAG & Citation Validator | `VeriClaim_implementation/` | Planned | Grounded citations (`ev-*` + `C-01..C-05`) |
| Fraud Aggregator & Consistency Auditor | `VeriClaim_implementation/` | Planned | Explainable signals, exclusion-first checks |
| Blind Arbitrator & Orchestrator | `VeriClaim_implementation/` / `VeriClaim/` | Planned | End-to-end deterministic graph + error states |
| Evaluation & Perturbation Suite | `VeriClaim_implementation/TESTS/` | Planned | Clean 4-case suite + perturbed cases + metrics |

---

## 5. Key Documentation Index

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

When adding a new feature, dataset, or test suite:
1. Place files in the appropriate pillar (`VeriClaim_architecture/`, `VeriClaim_implementation/`, or `VeriClaim/`).
2. Update the **Directory Tree** (Section 1) only for major new modules/subdirectories.
3. Update the **Component Registry** (Section 4) with status and file links.
4. Keep detailed design notes, benchmark tables, and experiments inside `VeriClaim_architecture/` and link them from Section 5.
