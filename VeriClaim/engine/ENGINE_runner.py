import json
import sys
from pathlib import Path
from typing import Any
from VeriClaim.engine.PHASE_1_ingestion_classification import run_phase_1
from VeriClaim.engine.PHASE_2_audio_analysis import run_audio_analysis
from VeriClaim.engine.PHASE_2_image_analysis import run_image_analysis
from VeriClaim.engine.PHASE_2_pdf_extraction import run_document_analysis


def run_pipeline(input_path: str | Path) -> dict[str, Any]:
    """Main deterministic VeriClaim engine runner executing phases in order."""
    phase_1_result = run_phase_1(input_path)
    claim = phase_1_result["claim"]
    classification = phase_1_result["classification"]

    image_evidences = []
    document_evidences = []
    audio_evidences = []
    if classification.domain == "auto" and not phase_1_result["domain_mismatch"]:
        image_evidences = run_image_analysis(claim, phase_1_result["attachment_paths"])
        document_evidences = run_document_analysis(claim, phase_1_result["attachment_paths"])
        audio_evidences = run_audio_analysis(
            claim, phase_1_result["attachment_paths"], image_evidences, document_evidences
        )

    return {
        "status": "ok",
        "claim_id": claim.claim_id,
        "phase_1": {
            "claim_path": phase_1_result["claim_path"],
            "policy_id": phase_1_result["policy"].policy_id,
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


if __name__ == "__main__":
    target = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "VeriClaim_ressources/Project_data/testing_dossiers/phase_1/healthy_dossiers/clean_collision_healthy"
    )
    try:
        result = run_pipeline(target)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except BaseException as e:
        print(
            json.dumps(
                {"status": "error", "error_type": type(e).__name__, "detail": str(e)},
                indent=2,
            )
        )
        sys.exit(1)
