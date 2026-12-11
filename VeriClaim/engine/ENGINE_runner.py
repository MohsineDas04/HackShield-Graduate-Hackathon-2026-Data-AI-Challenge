import json
import sys
import time
from pathlib import Path
from typing import Any, Callable
from VeriClaim.engine.PHASE_1_ingestion_classification import run_phase_1
from VeriClaim.engine.PHASE_2_audio_analysis import run_audio_analysis
from VeriClaim.engine.PHASE_2_image_analysis import run_image_analysis
from VeriClaim.engine.PHASE_2_pdf_extraction import run_document_analysis
from VeriClaim.engine.PHASE_3_consistency_check import (
    build_validated_evidence_store,
    run_consistency_check,
)
from VeriClaim.engine.PHASE_3_contract_reasoning import run_contract_reasoning
from VeriClaim.engine.PHASE_3_fraud_scoring import run_fraud_scoring
from VeriClaim.engine.PHASE_4_arbitration import run_arbitration_decision
from VeriClaim.engine.PHASE_4_letter_drafting import (
    build_letter_claim_metadata,
    run_letter_drafting,
)
from VeriClaim.middleware.MID_arbitration_guardrails import (
    extract_payout_breakdown,
    persist_run_bundle,
)
from VeriClaim.middleware.MID_consistency_checks import DEFAULT_EVIDENCE_STORE_SCHEMA_PATH
from VeriClaim.tools.TOOL_contract_rag import DEFAULT_CONTRACT_PATH
from VeriClaim.tools.TOOL_file_reader import read_json_file


def run_pipeline(
    input_path: str | Path,
    contract_path: str | Path = DEFAULT_CONTRACT_PATH,
    schema_path: str | Path = DEFAULT_EVIDENCE_STORE_SCHEMA_PATH,
    decision_output_path: str | Path | None = None,
    results_dir: str | Path | None = Path("results"),
    progress_callback: Callable[[str, int, str], None] | None = None,
) -> dict[str, Any]:
    """Main deterministic VeriClaim engine runner executing phases in order."""
    started = time.perf_counter()

    def _report(stage: str, pct: int, msg: str) -> None:
        if progress_callback is not None:
            progress_callback(stage, pct, msg)

    _report("phase_1", 10, "Validating dossier schema, policy link & claim domain...")
    phase_1_result = run_phase_1(input_path)
    claim = phase_1_result["claim"]
    policy = phase_1_result["policy"]
    classification = phase_1_result["classification"]

    image_evidences = []
    document_evidences = []
    audio_evidences = []
    phase_3_contract = None
    phase_3_fraud = None
    phase_3_consistency = None
    evidence_store_payload = None
    phase_4_decision = None
    phase_4_letter = None
    phase_4_metrics = None
    phase_4_bundle_paths = None

    if classification.domain == "auto" and not phase_1_result["domain_mismatch"]:
        _report("phase_2", 30, "Extracting multimodal evidence (images, documents, audio)...")
        image_evidences = run_image_analysis(claim, phase_1_result["attachment_paths"])
        document_evidences = run_document_analysis(claim, phase_1_result["attachment_paths"])
        audio_evidences = run_audio_analysis(
            claim, phase_1_result["attachment_paths"], image_evidences, document_evidences
        )
        _report("phase_3", 60, "Evaluating contract clauses, fraud score & global consistency...")
        phase_3_contract = run_contract_reasoning(
            claim=claim,
            policy=policy,
            image_evidences=image_evidences,
            doc_evidences=document_evidences,
            audio_evidences=audio_evidences,
            contract_path=contract_path,
        )
        history_path = Path(phase_1_result["claim_path"]).parent / "claim_history.json"
        claim_history = read_json_file(history_path) if history_path.exists() else None
        phase_3_fraud = run_fraud_scoring(
            claim=claim,
            image_evidences=image_evidences,
            doc_evidences=document_evidences,
            audio_evidences=audio_evidences,
            claim_history=claim_history,
        )
        phase_3_consistency = run_consistency_check(
            claim=claim,
            policy=policy,
            image_evidences=image_evidences,
            doc_evidences=document_evidences,
            audio_evidences=audio_evidences,
        )
        evidence_store, evidence_store_payload = build_validated_evidence_store(
            claim=claim,
            form_evidences=phase_3_contract["form_evidences"],
            policy_evidences=phase_3_contract["policy_evidences"],
            image_evidences=image_evidences,
            doc_evidences=document_evidences,
            audio_evidences=audio_evidences,
            contract_evidences=phase_3_contract["contract_evidences"],
            fraud_analysis=phase_3_fraud,
            consistency_analysis=phase_3_consistency,
            schema_path=schema_path,
        )
        _report("phase_4", 82, "Running blind arbitration & drafting policyholder letter...")
        phase_4_decision = run_arbitration_decision(
            evidence_store=evidence_store,
            verified_clauses=phase_3_contract["verified_clauses"],
            policy_checks=phase_3_contract["reasoning"].policy_checks,
            decision_output_path=decision_output_path,
        )
        _report("preparing", 92, "Drafting policyholder letter & preparing final results...")
        claim_metadata = build_letter_claim_metadata(claim, policy)
        payout_breakdown = extract_payout_breakdown(
            evidence_store, phase_3_contract["verified_clauses"]
        )
        phase_4_letter = run_letter_drafting(
            decision=phase_4_decision,
            claim_metadata=claim_metadata,
            verified_clauses=phase_3_contract["verified_clauses"],
            payout_breakdown=payout_breakdown,
        )
        phase_4_decision.letter_draft = phase_4_letter.format_text()
        elapsed_sec = round(time.perf_counter() - started, 3)
        phase_4_metrics = {
            "claim_id": claim.claim_id,
            "domain": classification.domain,
            "duration_seconds": elapsed_sec,
            "attachments_count": len(phase_1_result["attachment_paths"]),
            "evidence_count": len(evidence_store_payload["evidences"]),
            "verified_clauses_count": len(phase_3_contract["verified_clauses"]),
            "decision": phase_4_decision.decision,
            "route": phase_4_decision.route,
            "eligible_amount_eur": phase_4_decision.eligible_amount_eur,
            "fraud_score": phase_4_decision.fraud_score,
            "consistency_status": phase_3_consistency.status,
            "citation_count": len(phase_4_decision.citations),
            "all_citations_verified": phase_4_decision.error_state != "citation_invalid",
            "evidence_store_validated": True,
            "letter_type": phase_4_letter.letter_type,
            "letter_verified": True,
        }
        if results_dir is not None:
            phase_4_bundle_paths = persist_run_bundle(
                results_dir=results_dir,
                claim_id=claim.claim_id,
                evidence_store_payload=evidence_store_payload,
                decision_outcome=phase_4_decision,
                letter=phase_4_letter,
                metrics=phase_4_metrics,
            )

    output: dict[str, Any] = {
        "status": "ok",
        "claim_id": claim.claim_id,
        "phase_1": {
            "claim_path": phase_1_result["claim_path"],
            "policy_id": policy.policy_id,
            "attachments_verified": len(phase_1_result["attachment_paths"]),
            "attachment_paths": phase_1_result["attachment_paths"],
            "classification": classification.model_dump(mode="json"),
            "domain_mismatch": phase_1_result["domain_mismatch"],
        },
        "phase_2": {
            "images": [ev.model_dump(mode="json") for ev in image_evidences],
            "documents": [ev.model_dump(mode="json") for ev in document_evidences],
            "audio": [ev.model_dump(mode="json") for ev in audio_evidences],
        },
    }

    if (
        phase_3_contract is not None
        and phase_3_fraud is not None
        and phase_3_consistency is not None
        and evidence_store_payload is not None
    ):
        output["phase_3"] = {
            "contract_reasoning": phase_3_contract["reasoning"].model_dump(mode="json"),
            "verified_clauses": phase_3_contract["verified_clauses"],
            "fraud": phase_3_fraud.model_dump(mode="json"),
            "fraud_summary": phase_3_fraud.to_fraud_summary().model_dump(mode="json"),
            "consistency": phase_3_consistency.model_dump(mode="json"),
            "evidence_store": evidence_store_payload,
            "evidence_store_validated": True,
        }

    if phase_4_decision is not None:
        output["phase_4"] = {
            "decision": phase_4_decision.model_dump(mode="json", exclude_none=True),
        }
        if phase_4_letter is not None:
            output["phase_4"]["letter"] = phase_4_letter.model_dump(mode="json")
        if phase_4_metrics is not None:
            output["phase_4"]["metrics"] = phase_4_metrics
        if phase_4_bundle_paths is not None:
            output["phase_4"]["bundle_paths"] = phase_4_bundle_paths

    _report("completed", 100, "Claim analysis pipeline finished.")
    return output


if __name__ == "__main__":
    target = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "VeriClaim_ressources/Project_data/testing_dossiers/phase_1/healthy_dossiers/clean_collision_healthy"
    )
    contract = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_CONTRACT_PATH
    try:
        result = run_pipeline(target, contract_path=contract)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except BaseException as e:
        print(
            json.dumps(
                {"status": "error", "error_type": type(e).__name__, "detail": str(e)},
                indent=2,
            )
        )
        sys.exit(1)
