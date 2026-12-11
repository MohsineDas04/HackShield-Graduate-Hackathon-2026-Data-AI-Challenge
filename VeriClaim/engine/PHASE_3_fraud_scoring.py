from typing import Any
from VeriClaim.middleware.MID_fraud_rules import (
    check_amount_inflation,
    check_narrative_audio_conflict,
    check_pre_incident_quote,
    check_repeat_claim_history,
    check_unrelated_or_stock_media,
    check_zone_contradiction,
    classify_fraud_risk_level,
    requires_fraud_review,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_evidence_store import EvidenceItem, FraudAnalysis, FraudSignalDetail


def run_fraud_scoring(
    claim: Claim,
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
    claim_history: dict[str, Any] | None = None,
) -> FraudAnalysis:
    """Phase 3 Step 2: Deterministic weighted fraud scoring aligned with clause C-04."""
    raw_checks = [
        check_pre_incident_quote(claim, doc_evidences),
        check_amount_inflation(claim, doc_evidences, image_evidences),
        check_zone_contradiction(claim, doc_evidences, image_evidences, audio_evidences),
        check_unrelated_or_stock_media(claim, doc_evidences, image_evidences),
        check_narrative_audio_conflict(audio_evidences),
        check_repeat_claim_history(claim_history),
    ]
    signal_details: list[FraudSignalDetail] = [item for item in raw_checks if item is not None]
    signals = [item.signal for item in signal_details]
    score = round(min(1.0, sum(item.weight for item in signal_details)), 2)

    return FraudAnalysis(
        score=score,
        risk_level=classify_fraud_risk_level(score),
        signals=signals,
        signal_details=signal_details,
        requires_fraud_review=requires_fraud_review(score, signals),
    )
