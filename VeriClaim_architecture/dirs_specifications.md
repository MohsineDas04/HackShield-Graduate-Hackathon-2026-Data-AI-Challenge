# `VeriClaim/` Directory Specifications

Simple guide for what goes where inside `VeriClaim/`. Keep it KISS: small files, clear roles, no duplicate logic.

---

## Dependency Order (No Circular Imports)

```text
models/  <--  tools/  <--  middleware/  <--  engine/
```

- `models/` imports nothing from the other folders.
- `tools/` can use `models/`.
- `middleware/` can use `models/` and `tools/`.
- `engine/` orchestrates everything using `models/`, `tools/`, and `middleware/`.

---

## 1. `VeriClaim/models/`

**Purpose:** Single source of truth for all data structures, schemas, and contracts (Pydantic `BaseModel`s).

**Rules:**
- Pure data definitions and lightweight field/model validators only — no file I/O, no API calls, no business orchestration.
- Naming convention: `MODEL_<name>.py`.

**Current files:**
- `MODEL_claim.py` — `Claim`, `Incident`, `Attachment`
- `MODEL_policy.py` — `Policy`
- `MODEL_classification.py` — zero-shot domain classification output
- `MODEL_specialist.py` — `ImageAnalysis`, `DocumentAnalysis` (`RepairEstimate` alias), `AudioExtraction`, `AudioCrossCheck`, `AudioAnalysis`
- `MODEL_clause.py` — `ContractClause`, `RetrievedClause`, `PolicyChecks`, `ContractReasoningResult`
- `MODEL_evidence_store.py` — `EvidenceStore`, `EvidenceItem`, `FraudSummary`, `FraudSignalDetail`, `FraudAnalysis`, `ConsistencyIssue`, `ConsistencySummary`, `ConsistencyAnalysis`
- `MODEL_decision.py` — `DecisionOutcome`, `ArbitratorLLMProposal`, `SettlementLetter` (arbitration verdict, guardrail proposal & formatted letter schema)

---

## 2. `VeriClaim/tools/`

**Purpose:** Bulletproof, reusable utility functions that perform concrete actions (mostly I/O, parsing, loading, encoding) and can be called from anywhere at any time.

**What belongs here:**
- Reading files from a path and returning clean content (JSON reader, text/PDF extractor, image loader + base64 encoder).
- Safe LLM client / API call wrappers.
- Contract/policy loaders.

**Specification & Rules:**
- **Bulletproof by default:** Always check path existence, file type, non-empty content, encoding/JSON/PDF validity before returning. Fail with clear, explicit errors (`FileNotFoundError`, `ValueError`, etc.) instead of silent crashes.
- **Stateless & single-purpose:** Take inputs, do the job safely, return raw or typed data. Do not hardcode pipeline decisions inside a tool.
- Naming convention: `TOOL_<name>.py`.

**Current files:**
- `TOOL_file_reader.py` — `resolve_dossier_paths`, `read_readable_file`, `read_text_file`, `read_json_file`, `write_json_file`, `write_text_file`, `verify_attachments`, `encode_image_data_uri`, `extract_pdf_text` (`pypdf`), `render_pdf_pages_as_png_uris` (`pypdfium2`), `read_document_content`, `encode_audio_input`
- `TOOL_llm.py` — `get_llm_config`, `call_llm_json` (env check + text/multimodal LiteLLM JSON call + Pydantic validation)
- `TOOL_contract_rag.py` — `parse_contract_clauses`, `retrieve_clauses_bm25` (markdown clause chunker + local `rank_bm25` & rule-trigger retrieval)

---

## 3. `VeriClaim/middleware/`

**Purpose:** The glue and validation layer. Any function that **links two components/sources together** or **verifies validity** of data, config, or outputs lives here.

**What belongs here:**
- Linking a `Claim` to its `Policy` (inline or resolving `policy_id` against `policies.json`).
- Checking `.env` / API keys (`LLM_API_KEY`, `LLM_MODEL`) before running phases.
- Validating `EvidenceStore` integrity and checking that every decision citation (`ev-*`, `C-*`) actually exists (preventing hallucinations / `citation_invalid`).
- Consistency checks, cross-modal validation, and normalization helpers used across multiple places.

**Specification & Rules:**
- **Use it everywhere a check or link repeats:** Whenever validation or linking logic starts getting reused (or clutters a phase file), extract it into a small, clear function in `middleware/`.
- **Why:** Keeps `engine/` super readable (step 1 -> step 2 -> step 3) and makes every rule easy to explain, test, and swap out as the codebase grows.
- Naming convention: `MID_<name>.py`.

**Current files:**
- `MID_dossier_validator.py` — `link_claim_policy` (inline or `policies.json` lookup), `validate_and_load_dossier` (schema + required fields + attachment checks)
- `MID_evidence_builder.py` — `get_*_attachments`, `detect_exclusion_keywords`, `expand_compatible_zones`, `cross_check_audio_claims`, `build_*_evidence` (`ev-form-*`, `ev-policy-*`, `ev-image-*`, `ev-doc-*`, `ev-audio-*`, `ev-contract-*`)
- `MID_policy_gates.py` — `detect_declared_peril`, `is_peril_covered`, `check_coverage_date_window`, `check_exclusions`, `check_proof_sufficiency`, `detect_rule_trigger_clauses`, `verify_contract_citations`
- `MID_fraud_rules.py` — `check_pre_incident_quote`, `check_amount_inflation`, `check_zone_contradiction`, `check_unrelated_or_stock_media`, `check_narrative_audio_conflict`, `check_repeat_claim_history`, `classify_fraud_risk_level`, `requires_fraud_review`
- `MID_consistency_checks.py` — `check_temporal_alignment`, `check_spatial_and_severity_alignment`, `check_financial_alignment`, `check_completeness_and_media_quality`, `classify_consistency_status`, `assemble_and_validate_evidence_store`
- `MID_arbitration_guardrails.py` — `build_blind_arbitration_context`, `validate_decision_citations`, `select_fallback_citations`, `compute_deterministic_routing`, `extract_payout_breakdown`, `calculate_eligible_amount_eur`, `infer_decision_fraud_risk`, `expected_letter_type`, `validate_settlement_letter`, `persist_run_bundle`

---

## 4. `VeriClaim/engine/`

**Purpose:** The pipeline runner. Holds the execution flow of VeriClaim, split cleanly with **one file per phase** plus the main orchestrator that runs them end-to-end.

**What belongs here:**
- One file per pipeline phase (e.g., ingestion/validation, zero-shot classification, specialist extractors, contract RAG, fraud & consistency, blind arbitrator, output letter).
- The main runner / orchestrator that executes phases deterministically in sequence (or parallel where independent), handles error states (`invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, `needs_human_review`), and returns the final result.

**Specification & Rules:**
- **Phase files stay focused on logic & flow:** Delegate file/PDF/image reading to `tools/`, delegate linking/checks to `middleware/`, and pass typed `models/` objects between phases.
- **Blind arbitrator boundary:** The arbitration phase receives **only** the validated `EvidenceStore` (and retrieved clauses) — never raw dossier files.
- Naming convention: `PHASE_<n>_<name>.py` for phases, `ENGINE_runner.py` for the main pipeline runner.

**Current files:**
- `PHASE_1_ingestion_classification.py` — `classify_domain`, `run_phase_1` (Phase 1: file/schema validation, policy link, attachment checks, zero-shot domain classification, domain mismatch flag)
- `PHASE_2_image_analysis.py` — `analyze_single_image`, `run_image_analysis` (Phase 2 Step 1: objective per-image analysis without claim/quote leakage -> `ev-image-*` items)
- `PHASE_2_pdf_extraction.py` — `analyze_single_document`, `run_document_analysis` (Phase 2 Step 2: `pypdf` / `.txt` text extraction + scanned-PDF PNG fallback -> `ev-doc-*` items)
- `PHASE_2_audio_analysis.py` — `extract_audio_claims`, `analyze_single_audio`, `run_audio_analysis` (Phase 2 Step 3: `input_audio` EN/FR transcription + Python cross-check vs form/docs/images -> `ev-audio-*` items)
- `PHASE_3_contract_reasoning.py` — `run_contract_reasoning` (Phase 3 Step 1: BM25 contract retrieval, deterministic policy gates `C-01`..`C-05`/`C-13`, citation verification)
- `PHASE_3_fraud_scoring.py` — `run_fraud_scoring` (Phase 3 Step 2: weighted deterministic fraud scoring aligned with `C-04` and `EvidenceStore.fraud` projection)
- `PHASE_3_consistency_check.py` — `run_consistency_check`, `build_validated_evidence_store` (Phase 3 Step 3: global cross-modal audit, `EvidenceStore.consistency` projection, and JSON Schema validation against `evidence-store.schema.json`)
- `PHASE_4_arbitration.py` — `run_arbitration_decision` (Phase 4 Step 1: strict blind arbitration on `EvidenceStore` + `C-*` only, 2-retry `citation_invalid` guardrail, deterministic routing & payout math -> `decision.json`)
- `PHASE_4_letter_drafting.py` — `build_letter_claim_metadata`, `run_letter_drafting` (Phase 4 Step 2: bilingual settlement/denial/review letter drafting + payout & `C-*` consistency check)
- `ENGINE_runner.py` — `run_pipeline` (main deterministic runner + CLI entry point + `results/<claim_id>/` bundle writer)

---

## 5. `VeriClaim/backend/`

**Purpose:** FastAPI HTTP API exposing the deterministic Phases 1–4 pipeline for folder/file uploads, asynchronous job polling, sample dossier inspection, persisted run bundles, and human review updates.

**Current files:**
- `schemas.py` — Pydantic API schemas (`HealthResponse`, `DossierAnalyzeRequest`, `DossierSampleInfo`, `MediaFileRef`, `JobStatusResponse`, `RunBundleSummary`, `RunBundleDetail`, `HumanReviewRequest`)
- `job_manager.py` — thread-safe `BackendJobManager` handling `webkitdirectory` uploads, safe file serving, background job stages, sample dossiers, and `results/<claim_id>/` reads/reviews
- `app.py` — `create_app`, CORS setup (`localhost:3000`), and `/api/health`, `/api/contract`, `/api/dossiers`, `/api/analyze/*`, `/api/jobs/*`, `/api/runs/*` routes
- `run_server.py` — Uvicorn launcher (`uv run python -m VeriClaim.backend.run_server`)

---

## 6. `VeriClaim/frontend/`

**Purpose:** Next.js (App Router) + TypeScript + TailwindCSS web interface connected directly to `VeriClaim/backend/`.

**Current structure:**
- `src/lib/types.ts`, `src/lib/api.ts` & `src/lib/historyStore.ts` — typed API client, downloadable report builder & `localStorage` dashboard store
- `src/components/UploadWorkspace.tsx` — dual upload flow (`Full folder` auto-submitting directly to waiting vs `File by file` staging list with `Add more files` + `Submit & Analyze`) plus sample dossier & recent results drawers
- `src/components/WaitingView.tsx` — 4-step live pipeline progress screen (`Validation` -> `Analyzation` -> `Arbitration` -> `Preparing results`) synced with `/api/jobs/{jobId}`
- `src/components/ResultsView.tsx` — clean results report page with `Download report`, written decision, image gallery + Prev/Next lightbox navigation, grounded `ev-*` proofs, cited `C-*` clauses, policyholder letter preview, and adjuster review form
- `src/components/DashboardView.tsx` — `localStorage`-backed dossier dashboard (`/dashboard`) tracking all uploaded folders, shared files, outcomes, payouts, and saved backend runs
- `src/app/` — `/`, `/dashboard`, `/waiting/[jobId]`, `/results/[jobId]`, `/results/run/[claimId]`

---

## Quick Rule of Thumb ("Where does this new function go?")

- Is it a **data shape / schema**? -> `models/` (or `backend/schemas.py` for HTTP payloads)
- Does it **read, parse, encode, or fetch** something safely? -> `tools/`
- Does it **validate something or connect two pieces together**? -> `middleware/`
- Is it a **pipeline step or the main runner**? -> `engine/`
- Is it an **HTTP route, CORS/upload handler, or job API**? -> `backend/`
- Is it a **UI view, interactive upload, or client page**? -> `frontend/`
