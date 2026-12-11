import json
import sys
from pathlib import Path
from typing import Any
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
from VeriClaim.middleware.MID_consistency_checks import DEFAULT_EVIDENCE_STORE_SCHEMA_PATH
from VeriClaim.tools.TOOL_contract_rag import DEFAULT_CONTRACT_PATH
from VeriClaim.tools.TOOL_file_reader import read_json_file


def run_pipeline(
    input_path: str | Path,
    contract_path: str | Path = DEFAULT_CONTRACT_PATH,
    schema_path: str | Path = DEFAULT_EVIDENCE_STORE_SCHEMA_PATH,
) -> dict[str, Any]:
    """Main deterministic VeriClaim engine runner executing phases in order."""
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

    if classification.domain == "auto" and not phase_1_result["domain_mismatch"]:
        image_evidences = run_image_analysis(claim, phase_1_result["attachment_paths"])
        document_evidences = run_document_analysis(claim, phase_1_result["attachment_paths"])
        audio_evidences = run_audio_analysis(
            claim, phase_1_result["attachment_paths"], image_evidences, document_evidences
        )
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
        _, evidence_store_payload = build_validated_evidence_store(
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
