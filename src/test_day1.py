import json
from pathlib import Path
from schemas.pydantic import ClaimDossier
from ingestion.adapter import load_raw_dossier
from extractors.form_specialist import extract_form_and_policy
from extractors.doc_specialist import extract_document_evidence
from extractors.vision_specialist import extract_vision_evidence

def build_evidence_store(claim_path: Path, policies_path: Path = None) -> str:
    """
    Executes the Day 1 pipeline: Ingestion -> Specialists -> Validation.
    Returns the serialized JSON EvidenceStore.
    """
    # 1. Ingest and flatten the raw data
    raw_data = load_raw_dossier(claim_path, policies_path)
    
    # 2. Execute parallel Specialist Extractors
    all_evidence = []
    all_evidence.extend(extract_form_and_policy(raw_data))
    all_evidence.extend(extract_document_evidence(raw_data))
    all_evidence.extend(extract_vision_evidence(raw_data))
    
    # 3. Lock the data state behind the Pydantic boundary
    dossier = ClaimDossier(
        claim_id=raw_data.get("claim_id", "UNKNOWN"),
        evidence=all_evidence
    )
    
    # Return the validated JSON string
    return dossier.model_dump_json(indent=2)

if __name__ == "__main__":
    # Point this to your actual raw data folder
    demo_claim = Path("../data/sample-claim/claim.json")
    
    if demo_claim.exists():
        final_json = build_evidence_store(demo_claim)
        print("Day 1 Pipeline Execution Successful. Validated EvidenceStore:")
        print(final_json)
    else:
        print(f"File not found: {demo_claim}. Check your data paths.")