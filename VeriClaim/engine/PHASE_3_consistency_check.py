from pathlib import Path
from typing import Any
from VeriClaim.middleware.MID_consistency_checks import (
    DEFAULT_EVIDENCE_STORE_SCHEMA_PATH,
    assemble_and_validate_evidence_store,
    check_completeness_and_media_quality,
    check_financial_alignment,
    check_spatial_and_severity_alignment,
    check_temporal_alignment,
    classify_consistency_status,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_evidence_store import (
    ConsistencyAnalysis,
    ConsistencyIssue,
    EvidenceItem,
    EvidenceStore,
    FraudAnalysis,
)
from VeriClaim.models.MODEL_policy import Policy


def run_consistency_check(
    claim: Claim,
    policy: Policy,
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
) -> ConsistencyAnalysis:
    """Phase 3 Step 3: Deterministic cross-modal global consistency audit."""
    issues: list[ConsistencyIssue] = [
        *check_temporal_alignment(claim, policy, doc_evidences, audio_evidences),
        *check_spatial_and_severity_alignment(
            claim, doc_evidences, image_evidences, audio_evidences
        ),
        *check_financial_alignment(claim, doc_evidences, image_evidences, audio_evidences),
        *check_completeness_and_media_quality(
            doc_evidences, image_evidences, audio_evidences
        ),
    ]
    return ConsistencyAnalysis(
        status=classify_consistency_status(issues),
        issues=issues,
    )


def build_validated_evidence_store(
    claim: Claim,
    form_evidences: list[EvidenceItem],
    policy_evidences: list[EvidenceItem],
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
    contract_evidences: list[EvidenceItem],
    fraud_analysis: FraudAnalysis,
    consistency_analysis: ConsistencyAnalysis,
    schema_path: str | Path = DEFAULT_EVIDENCE_STORE_SCHEMA_PATH,
) -> tuple[EvidenceStore, dict[str, Any]]:
    """Assemble all Phase 1-3 evidence items and validate against evidence-store.schema.json."""
    all_evidences = [
        *form_evidences,
        *policy_evidences,
        *image_evidences,
        *doc_evidences,
        *audio_evidences,
        *contract_evidences,
    ]
    return assemble_and_validate_evidence_store(
        claim=claim,
        evidences=all_evidences,
        fraud=fraud_analysis.to_fraud_summary(),
        consistency=consistency_analysis.to_consistency_summary(),
        schema_path=schema_path,
    )
