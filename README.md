# VeriClaim — Multimodal Insurance Claim Verification & Arbitration

**VeriClaim** is an end-to-end AI system for triaging, verifying, and arbitrating automotive insurance claim dossiers. Given a claim folder (`claim.json`, damage photos, repair estimates/documents, and optional voice statements), VeriClaim extracts structured multimodal evidence into a typed `EvidenceStore`, cross-checks policy clauses and fraud signals, and produces a fully cited coverage decision and policyholder letter—or routes ambiguous and high-risk dossiers to specialist review.

---

## 1. How It Works (4-Phase Pipeline)

VeriClaim uses **deterministic Python orchestration** paired with a **Blind Arbitrator**: specialists extract atomic `ev-*` evidence from raw attachments, while the final arbitration stage reads only the audited `EvidenceStore` and retrieved policy clauses (`C-*`)—never raw files.

```mermaid
flowchart TD
    A["Incoming Claim Dossier (claim.json + Photos + PDF/TXT + Audio)"] --> B["Phase 1: Validation, Policy Link & Domain Classification"]
    B --> C["Phase 2: Multimodal Specialists (Vision, Document/PDF, Audio)"]
    C --> D["Phase 3: Policy Clause RAG (C-01..C-13), Fraud Scoring & Cross-Modal Consistency"]
    D --> E["Validated EvidenceStore (Typed Boundary)"]
    E --> F["Phase 4: Blind Arbitrator (Reads EvidenceStore & C-* Clauses ONLY)"]
    F --> G{"Citation & Payout Guardrail"}
    G -- "Ungrounded ID" --> H["Auto-Retry (x2) / Fallback to Human Review"]
    G -- "Verified" --> I["decision.json + settlement_letter.txt + metrics.json"]
```

### Pipeline Stages
1. **Phase 1 — Ingestion & Classification:** Validates `claim.json` syntax, required fields, attachment accessibility, and policy lookup (inline `policy` or `policies.json`), then classifies the claim domain (`auto`, `habitation`, `health`, `liability`) with zero-shot reasoning.
2. **Phase 2 — Multimodal Evidence Extraction:**
   - **Vision (`ev-image-*`):** Analyzes each damage photo (`.jpg`, `.jpeg`, `.png`, `.svg` rasterized to PNG) objectively—without seeing the claimed amount—to identify damaged zones, severity, visual cost estimate, and image quality.
   - **Documents (`ev-doc-*`):** Extracts structured fields from PDFs (`pypdf`, with scanned-page vision fallback) and `.txt` quotes (issuer, quote date, damaged zones, total EUR amount, exclusion keywords).
   - **Audio (`ev-audio-*`, optional):** Transcribes French/English claimant statements and cross-checks spoken dates, zones, causes, and amounts against the form, documents, and photos.
3. **Phase 3 — Policy, Fraud & Consistency:**
   - **Contract Retrieval & Gates:** Retrieves relevant policy clauses (`C-01`–`C-05` core and `C-06`–`C-13` extended) via local BM25 + deterministic rules and checks coverage dates, perils, exclusions, and proof sufficiency.
   - **Explainable Fraud Scoring:** Computes a transparent `0.0–1.0` risk score across weighted anomaly rules (pre-incident quote, amount inflation, zone contradiction, stock/intact media, audio narrative conflict).
   - **Global Consistency Audit:** Classifies the dossier as `consistent`, `ambiguous`, or `inconsistent` and validates the full `EvidenceStore` against [`evidence-store.schema.json`](VeriClaim_ressources/Project_contracts/evidence-store.schema.json).
4. **Phase 4 — Blind Arbitration & Settlement Letter:**
   - **Traceable Decision (`decision.json`):** Issues `covered`, `not_covered`, or `undetermined` with routing (`automatic`, `human_review`, `fraud_review`), deterministic C-05 deductible math, and strict `ev-*` / `C-*` citation guardrails (up to 2 retries before `citation_invalid` fallback).
   - **Policyholder Letter (`settlement_letter.txt`):** Drafts a tailored approval, denial, or pending-review letter (omitting internal fraud labels when routed to `fraud_review`) verified against `decision.json`.

---

## 2. Quick Start — Run End-to-End

### Prerequisites
- **Python `>= 3.10`** and [`uv`](https://docs.astral.sh/uv/)
- **Node.js `>= 20`** and `npm`
- **`make`** (GNU Make)
- An API key for a LiteLLM-compatible multimodal model (default: Gemini)

### Step 1 — Install Dependencies
Install both Python backend/pipeline packages and Next.js frontend packages in one command:

```bash
make install
```

### Step 2 — Configure Environment Variables
Create your local `.env` from the template:

```bash
cp .env.example .env
```

Open `.env` and set your LLM credentials:

```env
LLM_API_KEY=your_api_key_here
LLM_MODEL=gemini/gemini-4-hydrogen
```

> `LLM_MODEL` is optional and defaults to `gemini/gemini-4-hydrogen`. `SUPABASE_*` and `LANGFUSE_*` in `.env.example` are optional.
> The frontend automatically connects to `http://localhost:8000` (override with `NEXT_PUBLIC_API_URL` inside `VeriClaim/frontend/.env.local` if needed).

### Step 3 — Launch the Full Application (Backend + Frontend)
Start the FastAPI server (`:8000`) and the Next.js web interface (`:3000`) together:

```bash
make dev
```

Once running, open:
- **Web App (Upload & Verification):** `http://localhost:3000`
- **Dossier Dashboard (`localStorage` + Saved Runs):** `http://localhost:3000/dashboard`
- **FastAPI Interactive API Docs (Swagger):** `http://localhost:8000/docs`

Press `Ctrl+C` in the terminal to stop both servers cleanly.

---

## 3. Using the Web Application End-to-End

1. **Upload a Claim Dossier (`/`):**
   - **Folder Upload:** Drop or select an entire claim folder (`claim.json` + attachments) — analysis starts immediately.
   - **File-by-File Upload:** Add files one at a time (`claim.json`, photos, repair quote PDF/TXT, optional audio), review the staged list, add more files if needed, and click **Analyze dossier**.
   - **Sample Dossiers:** Click **Try sample dossier** to run any of the built-in test dossiers with one click.
2. **Live 4-Stage Progress (`/waiting/<jobId>`):**
   - Tracks real-time pipeline execution through **Validation → Analyzing → Arbitration → Preparing Results**, then automatically opens the results report.
3. **Verification Report (`/results/<jobId>`):**
   - Displays the coverage verdict (`covered`, `not_covered`, `undetermined`), routing (`automatic`, `human_review`, `fraud_review`), payout calculation, fraud score & signals, consistency checks, and cited evidence (`ev-*`) and clauses (`C-*`).
   - Browse attached damage photos (with full-screen lightbox), repair quotes, and audio files directly in the page.
   - Read or download the generated **Settlement / Review Letter** and the full structured report (`decision.json`, `evidence_store.json`, `settlement_letter.txt`, `metrics.json`).
   - Submit an optional **Human Adjuster Sign-Off** (`approve`, `deny`, or `escalate_fraud`) for cases under review.
4. **Dossier Dashboard (`/dashboard`):**
   - Displays all dossiers you uploaded (stored in browser `localStorage` with shared file lists and outcomes) alongside completed backend runs, with KPI summary cards, search, filters, and direct links back to each report.

---

## 4. Running via CLI & Testing Suites

### Run a Single Dossier from the Command Line
Execute all 4 phases directly on any dossier folder and write the output bundle to `results/<claim_id>/`:

```bash
make run DOSSIER=VeriClaim_ressources/Project_data/testing_dossiers/phase_4/covered_settlement_letters/p4_01_standard_payout_settlement_en
```

You can also pass a custom policy contract markdown file:

```bash
make run DOSSIER=<path/to/dossier> CONTRACT=<path/to/policy.md>
```

Each completed run saves four files under `results/<claim_id>/`:
- `evidence_store.json` — Validated multimodal `EvidenceStore` (Phases 1–3)
- `decision.json` — Traceable blind arbitration verdict, routing, payout, and citations (Phase 4)
- `settlement_letter.txt` — Ready-to-send policyholder communication (Phase 4)
- `metrics.json` — Execution summary, latency, routing, and guardrail telemetry

### Run the Automated Test Suites
```bash
make test-p1     # Phase 1: Ingestion & zero-shot classification (19 checks)
make test-p2     # Phase 2: Multimodal vision, PDF & audio extraction
make test-p3     # Phase 3: Contract RAG, fraud scoring & consistency (15 checks)
make test-p4     # Phase 4: Blind arbitration, guardrails & letter drafting (16 checks)
make test-all    # Run Phase 1, Phase 3 & Phase 4 suites sequentially
```

### All Available `Makefile` Commands
| Command | Description |
| :--- | :--- |
| `make help` | List all available commands |
| `make install` | Install Python (`uv sync`) and frontend (`npm install`) dependencies |
| `make dev` | Start FastAPI (`:8000`) and Next.js (`:3000`) together |
| `make backend` | Start FastAPI server only on `http://localhost:8000` |
| `make frontend` | Start Next.js dev server only on `http://localhost:3000` |
| `make build` | Build the production Next.js frontend bundle |
| `make lint` | Run ESLint on the Next.js frontend |
| `make run DOSSIER=<path>` | Run the full 4-phase CLI pipeline on a dossier |
| `make test-p1` / `test-p2` / `test-p3` / `test-p4` | Run individual phase test suites |
| `make test-all` | Run Phase 1, Phase 3, and Phase 4 suites sequentially |
| `make clean` | Clear Next.js build cache, Python caches, and generated `results/` runs |

---

## 5. REST API Overview (`http://localhost:8000`)

| Method & Endpoint | Description |
| :--- | :--- |
| `GET /api/health` | Service health and LLM configuration status |
| `GET /api/contract` | Active policy contract clauses (`C-*`) |
| `GET /api/dossiers` | Available sample/test dossiers |
| `POST /api/analyze/upload` | Upload a dossier folder or individual files (`multipart/form-data`) and start analysis |
| `POST /api/analyze/dossier` | Analyze an existing local dossier by path |
| `GET /api/jobs/{job_id}` | Poll live job stage, progress, and final result |
| `GET /api/jobs/{job_id}/files/{file_path}` | Serve or download an uploaded dossier attachment |
| `GET /api/runs` | List saved result bundles in `results/` |
| `GET /api/runs/{claim_id}` | Load a saved claim bundle (`evidence_store`, `decision`, `letter`, `metrics`) |
| `GET /api/runs/{claim_id}/files/{scope}/{file_path}` | Serve or download source or generated bundle files |
| `POST /api/runs/{claim_id}/review` | Record a human adjuster review override (`approve`, `deny`, `escalate_fraud`) |

---

## 6. Repository Structure & Documentation

```text
.
├── VeriClaim/                              # Core application (backend, frontend & 4-phase AI engine)
│   ├── models/                             # Pydantic data contracts (Claim, Policy, EvidenceStore, Decision)
│   ├── tools/                              # File I/O, LiteLLM wrapper & BM25 contract clause retrieval
│   ├── middleware/                         # Validation, evidence builder, policy gates, fraud rules & guardrails
│   ├── engine/                             # Phases 1–4 modules & deterministic ENGINE_runner
│   ├── backend/                            # FastAPI server, async job manager & Uvicorn entrypoint
│   └── frontend/                           # Next.js + TailwindCSS web app (Upload, Waiting, Results, Dashboard)
├── VeriClaim_architecture/                 # Architecture specs, data analysis & test catalogs
│   ├── dirs_specifications.md              # Detailed breakdown of every VeriClaim/ module
│   ├── tests_demonstration.md              # Catalog of all Phase 1–4 testing dossiers & expected outcomes
│   ├── data_demonstartion.md               # Starter datasets, schemas & edge-case notes
│   └── projectArchitecture.tldr            # Visual architecture diagram
├── VeriClaim_implementation/TESTS/         # Automated test scripts for Phases 1–4 & smoke tests
├── VeriClaim_ressources/                   # Hackathon brief, JSON contract schema & test dossiers (Phases 1–4)
├── results/                                # Runtime output bundles per claim (starts empty)
├── Makefile                                # Single command entrypoint for setup, run, build & tests
├── pyproject.toml                          # Python dependencies (>=3.10)
└── .env.example                            # Environment variable template
```

### Reference Documents
- **Module Specifications:** [`VeriClaim_architecture/dirs_specifications.md`](VeriClaim_architecture/dirs_specifications.md)
- **Test Dossiers Catalog (Phases 1–4):** [`VeriClaim_architecture/tests_demonstration.md`](VeriClaim_architecture/tests_demonstration.md)
- **Dataset & Schema Analysis:** [`VeriClaim_architecture/data_demonstartion.md`](VeriClaim_architecture/data_demonstartion.md)
- **EvidenceStore JSON Schema:** [`VeriClaim_ressources/Project_contracts/evidence-store.schema.json`](VeriClaim_ressources/Project_contracts/evidence-store.schema.json)
- **Project Brief & Architecture:** [`VeriClaim_ressources/Project_requirements/BRIEF.md`](VeriClaim_ressources/Project_requirements/BRIEF.md) & [`ARCHITECTURE.md`](VeriClaim_ressources/Project_requirements/ARCHITECTURE.md)
