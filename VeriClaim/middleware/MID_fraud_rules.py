from datetime import date
from typing import Any
from VeriClaim.middleware.MID_evidence_builder import (
    _normalize_zones,
    expand_compatible_zones,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_evidence_store import (
    EvidenceItem,
    FraudRiskLevel,
    FraudSignalDetail,
)

FRAUD_WEIGHTS: dict[str, float] = {
    "pre_incident_quote": 0.40,
    "unrelated_or_stock_media": 0.35,
    "amount_inflation": 0.30,
    "zone_contradiction": 0.25,
    "narrative_audio_conflict": 0.20,
    "repeat_claim_history": 0.20,
}

FRAUD_REVIEW_THRESHOLD = 0.50
MAJOR_REPAIR_EUR_THRESHOLD = 1500.0
NON_TRIVIAL_CLAIM_EUR_THRESHOLD = 300.0


def _parse_iso_date(raw: object) -> date | None:
    """Safely parse a date object or ISO YYYY-MM-DD string."""
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return date.fromisoformat(raw.strip())
        except ValueError:
            return None
    return None


def check_pre_incident_quote(
    claim: Claim,
    doc_evidences: list[EvidenceItem],
) -> FraudSignalDetail | None:
    """Flag if any repair document issue/quote date precedes the declared incident date."""
    incident_date = claim.incident.date
    earlier_docs: list[tuple[str, str]] = []

    for doc in doc_evidences:
        quote_date = _parse_iso_date(doc.attributes.get("quote_date"))
        if quote_date is not None and quote_date < incident_date:
            earlier_docs.append((doc.evidence_id, quote_date.isoformat()))

    if not earlier_docs:
        return None

    doc_ids = [doc_id for doc_id, _ in earlier_docs]
    dates_text = ", ".join(f"{doc_id} ({q_date})" for doc_id, q_date in earlier_docs)
    return FraudSignalDetail(
        signal="pre_incident_quote",
        weight=FRAUD_WEIGHTS["pre_incident_quote"],
        evidence_ids=["ev-form-1", *doc_ids],
        proof=(
            f"Document quote_date {dates_text} precedes declared incident.date "
            f"{incident_date.isoformat()}."
        ),
    )


def check_amount_inflation(
    claim: Claim,
    doc_evidences: list[EvidenceItem],
    image_evidences: list[EvidenceItem],
) -> FraudSignalDetail | None:
    """Flag if claimed or billed amount exceeds 2.0x visual estimate or bills major work for minor/no damage."""
    usable_images = [
        img
        for img in image_evidences
        if img.attributes.get("image_quality") != "low_quality"
    ]
    if not usable_images:
        return None

    claimed_amount = float(claim.incident.estimated_amount_eur or 0.0)
    doc_amounts = [
        (doc.evidence_id, float(doc.attributes["amount_eur"]))
        for doc in doc_evidences
        if doc.attributes.get("amount_eur") is not None
    ]
    billed_candidates: list[tuple[str, float]] = [("ev-form-1", claimed_amount), *doc_amounts]
    peak_source, peak_amount = max(billed_candidates, key=lambda pair: pair[1])
    if peak_amount <= 0.0:
        return None

    visual_total = sum(
        float(img.attributes.get("estimated_cost_eur") or 0.0)
        for img in usable_images
    )
    img_ids = [img.evidence_id for img in usable_images]
    severities = {str(img.attributes.get("severity") or "none") for img in usable_images}
    only_minor_or_none = severities.issubset({"minor", "none"})

    ratio_breached = visual_total > 0.0 and peak_amount > 2.0 * visual_total
    major_vs_minor = only_minor_or_none and peak_amount >= MAJOR_REPAIR_EUR_THRESHOLD

    if not (ratio_breached or major_vs_minor):
        return None

    involved_ids = sorted({peak_source, *(doc_id for doc_id, _ in doc_amounts), *img_ids})
    if ratio_breached:
        proof = (
            f"{peak_source} amount {peak_amount:.2f} EUR exceeds 2.0x the visual estimate "
            f"{visual_total:.2f} EUR across {img_ids}."
        )
    else:
        proof = (
            f"{peak_source} bills major repair ({peak_amount:.2f} EUR) while "
            f"images {img_ids} show only {sorted(severities)} severity."
        )

    return FraudSignalDetail(
        signal="amount_inflation",
        weight=FRAUD_WEIGHTS["amount_inflation"],
        evidence_ids=involved_ids,
        proof=proof,
    )


def check_zone_contradiction(
    claim: Claim,
    doc_evidences: list[EvidenceItem],
    image_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
) -> FraudSignalDetail | None:
    """Flag if damaged zones detected in photos conflict with zones stated in form, docs, or audio."""
    damaged_images = [
        img
        for img in image_evidences
        if img.attributes.get("visible_damage")
        and img.attributes.get("image_quality") not in {"low_quality", "unrelated_or_stock"}
        and img.attributes.get("zone") not in (None, "", "none")
    ]
    if not damaged_images:
        return None

    image_zones = _normalize_zones(
        [str(img.attributes.get("zone")) for img in damaged_images]
    )
    if not image_zones:
        return None

    expanded_image = expand_compatible_zones(image_zones)
    img_ids = [img.evidence_id for img in damaged_images]
    conflicts: list[str] = []
    evidence_ids = list(img_ids)

    form_zones = _normalize_zones([claim.incident.description])
    if form_zones and not (expand_compatible_zones(form_zones) & expanded_image):
        evidence_ids.append("ev-form-1")
        conflicts.append(f"ev-form-1 states {sorted(form_zones)}")

    for doc in doc_evidences:
        doc_zones = _normalize_zones([str(z) for z in (doc.attributes.get("damaged_zones") or [])])
        if doc_zones and not (expand_compatible_zones(doc_zones) & expanded_image):
            evidence_ids.append(doc.evidence_id)
            conflicts.append(f"{doc.evidence_id} lists {sorted(doc_zones)}")

    for audio in audio_evidences:
        audio_zones = _normalize_zones([str(z) for z in (audio.attributes.get("spoken_zones") or [])])
        if audio_zones and not (expand_compatible_zones(audio_zones) & expanded_image):
            evidence_ids.append(audio.evidence_id)
            conflicts.append(f"{audio.evidence_id} states {sorted(audio_zones)}")

    if not conflicts:
        return None

    return FraudSignalDetail(
        signal="zone_contradiction",
        weight=FRAUD_WEIGHTS["zone_contradiction"],
        evidence_ids=sorted(set(evidence_ids)),
        proof=(
            f"Photos {img_ids} show {sorted(image_zones)}, contradicting "
            f"{'; '.join(conflicts)}."
        ),
    )


def check_unrelated_or_stock_media(
    claim: Claim,
    doc_evidences: list[EvidenceItem],
    image_evidences: list[EvidenceItem],
) -> FraudSignalDetail | None:
    """Flag stock/unrelated photos or no visible damage alongside a non-trivial repair claim."""
    claimed_amount = float(claim.incident.estimated_amount_eur or 0.0)
    doc_max = max(
        (float(d.attributes["amount_eur"]) for d in doc_evidences if d.attributes.get("amount_eur") is not None),
        default=0.0,
    )
    max_amount = max(claimed_amount, doc_max)

    flagged_ids: list[str] = []
    reasons: list[str] = []
    any_visible_damage = any(
        bool(img.attributes.get("visible_damage"))
        and str(img.attributes.get("image_quality") or "good") != "unrelated_or_stock"
        for img in image_evidences
    )
    for img in image_evidences:
        quality = str(img.attributes.get("image_quality") or "good")
        visible = bool(img.attributes.get("visible_damage"))
        if quality == "unrelated_or_stock":
            flagged_ids.append(img.evidence_id)
            reasons.append(f"{img.evidence_id} image_quality='unrelated_or_stock'")
        elif (
            not any_visible_damage
            and quality != "low_quality"
            and not visible
            and max_amount >= NON_TRIVIAL_CLAIM_EUR_THRESHOLD
        ):
            flagged_ids.append(img.evidence_id)
            reasons.append(
                f"{img.evidence_id} visible_damage=false against {max_amount:.2f} EUR claim"
            )

    if not flagged_ids:
        return None

    return FraudSignalDetail(
        signal="unrelated_or_stock_media",
        weight=FRAUD_WEIGHTS["unrelated_or_stock_media"],
        evidence_ids=["ev-form-1", *flagged_ids],
        proof="; ".join(reasons) + ".",
    )


def check_narrative_audio_conflict(
    audio_evidences: list[EvidenceItem],
) -> FraudSignalDetail | None:
    """Flag spoken date, cause, or zone mismatches surfaced by Phase 2 audio cross-checking."""
    target_mismatches = {"date_mismatch", "zone_mismatch", "cause_mismatch"}
    flagged_ids: list[str] = []
    notes: list[str] = []

    for audio in audio_evidences:
        cross_check = audio.attributes.get("cross_check") or {}
        mismatches = [
            str(m) for m in (cross_check.get("mismatches") or []) if str(m) in target_mismatches
        ]
        if mismatches:
            flagged_ids.append(audio.evidence_id)
            details = str(cross_check.get("details") or "").strip()
            notes.append(f"{audio.evidence_id} {mismatches}: {details}")

    if not flagged_ids:
        return None

    return FraudSignalDetail(
        signal="narrative_audio_conflict",
        weight=FRAUD_WEIGHTS["narrative_audio_conflict"],
        evidence_ids=flagged_ids,
        proof=" | ".join(notes),
    )


def check_repeat_claim_history(
    claim_history: dict[str, Any] | None,
) -> FraudSignalDetail | None:
    """Flag abnormal claim frequency (>= 3 in 12 months) or prior fraud flags when claim history is provided."""
    if not claim_history:
        return None

    claims_12m = int(claim_history.get("claims_last_12_months") or 0)
    prior_flags = bool(claim_history.get("prior_fraud_flags"))
    if claims_12m < 3 and not prior_flags:
        return None

    return FraudSignalDetail(
        signal="repeat_claim_history",
        weight=FRAUD_WEIGHTS["repeat_claim_history"],
        evidence_ids=["ev-policy-1"],
        proof=(
            f"Claimant history shows claims_last_12_months={claims_12m} "
            f"and prior_fraud_flags={prior_flags}."
        ),
    )


def classify_fraud_risk_level(score: float) -> FraudRiskLevel:
    """Map normalized fraud score [0.0, 1.0] into low / moderate / high bands."""
    if score >= 0.65:
        return "high"
    if score >= 0.35:
        return "moderate"
    return "low"


def requires_fraud_review(score: float, signals: list[str]) -> bool:
    """Route to fraud_review when score reaches 0.50 or pre_incident_quote fires."""
    return score >= FRAUD_REVIEW_THRESHOLD or "pre_incident_quote" in signals
