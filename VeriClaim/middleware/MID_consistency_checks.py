from pathlib import Path
from typing import Any
import jsonschema
from VeriClaim.middleware.MID_evidence_builder import (
    _normalize_zones,
    expand_compatible_zones,
)
from VeriClaim.middleware.MID_fraud_rules import (
    NON_TRIVIAL_CLAIM_EUR_THRESHOLD,
    _parse_iso_date,
    check_zone_contradiction,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_evidence_store import (
    ConsistencyIssue,
    ConsistencyStatus,
    EvidenceItem,
    EvidenceStore,
    FraudSummary,
    ConsistencySummary,
)
from VeriClaim.models.MODEL_policy import Policy
from VeriClaim.tools.TOOL_file_reader import read_json_file

DEFAULT_EVIDENCE_STORE_SCHEMA_PATH = Path(
    "VeriClaim_ressources/Project_contracts/evidence-store.schema.json"
)


def check_temporal_alignment(
    claim: Claim,
    policy: Policy,
    doc_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
) -> list[ConsistencyIssue]:
    """Confirm policy date window covers incident.date and dated quotes/audio align."""
    issues: list[ConsistencyIssue] = []
    incident_date = claim.incident.date

    if not (policy.effective_from <= incident_date <= policy.effective_to):
        issues.append(
            ConsistencyIssue(
                code="date_mismatch",
                severity="critical",
                evidence_ids=["ev-form-1", "ev-policy-1"],
                proof=(
                    f"Declared incident.date {incident_date.isoformat()} falls outside policy "
                    f"coverage window [{policy.effective_from.isoformat()}, "
                    f"{policy.effective_to.isoformat()}]."
                ),
            )
        )

    for doc in doc_evidences:
        quote_date = _parse_iso_date(doc.attributes.get("quote_date"))
        if quote_date is not None and quote_date < incident_date:
            issues.append(
                ConsistencyIssue(
                    code="date_mismatch",
                    severity="critical",
                    evidence_ids=["ev-form-1", doc.evidence_id],
                    proof=(
                        f"Document {doc.evidence_id} quote_date {quote_date.isoformat()} "
                        f"precedes incident.date {incident_date.isoformat()}."
                    ),
                )
            )

    for audio in audio_evidences:
        mismatches = (audio.attributes.get("cross_check") or {}).get(
            "mismatches"
        ) or []
        if "date_mismatch" in mismatches:
            details = str(
                (audio.attributes.get("cross_check") or {}).get("details")
                or ""
            )
            issues.append(
                ConsistencyIssue(
                    code="date_mismatch",
                    severity="critical",
                    evidence_ids=["ev-form-1", audio.evidence_id],
                    proof=f"{audio.evidence_id} spoken incident date conflicts with written dates. {details}".strip(),
                )
            )

    return issues


def check_spatial_and_severity_alignment(
    claim: Claim,
    doc_evidences: list[EvidenceItem],
    image_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
) -> list[ConsistencyIssue]:
    """Check damaged vehicle zones and visible damage severity agree across modalities."""
    issues: list[ConsistencyIssue] = []

    zone_flag = check_zone_contradiction(
        claim, doc_evidences, image_evidences, audio_evidences
    )
    if zone_flag is not None:
        issues.append(
            ConsistencyIssue(
                code="zone_mismatch",
                severity="critical",
                evidence_ids=zone_flag.evidence_ids,
                proof=zone_flag.proof,
            )
        )
    else:
        form_zones = _normalize_zones([claim.incident.description])
        if form_zones:
            expanded_form = expand_compatible_zones(form_zones)
            for doc in doc_evidences:
                doc_zones = _normalize_zones(
                    [
                        str(z)
                        for z in (doc.attributes.get("damaged_zones") or [])
                    ]
                )
                if doc_zones and not (
                    expand_compatible_zones(doc_zones) & expanded_form
                ):
                    issues.append(
                        ConsistencyIssue(
                            code="zone_mismatch",
                            severity="critical",
                            evidence_ids=["ev-form-1", doc.evidence_id],
                            proof=(
                                f"Form {sorted(form_zones)} conflicts with {doc.evidence_id} "
                                f"zones {sorted(doc_zones)}."
                            ),
                        )
                    )

    if zone_flag is None:
        for audio in audio_evidences:
            mismatches = (audio.attributes.get("cross_check") or {}).get(
                "mismatches"
            ) or []
            if "zone_mismatch" in mismatches or "cause_mismatch" in mismatches:
                details = str(
                    (audio.attributes.get("cross_check") or {}).get("details")
                    or ""
                )
                issues.append(
                    ConsistencyIssue(
                        code="zone_mismatch",
                        severity="critical",
                        evidence_ids=["ev-form-1", audio.evidence_id],
                        proof=f"{audio.evidence_id} narrative/zone conflict: {details}".strip(),
                    )
                )

    max_billed = max(
        [float(claim.incident.estimated_amount_eur or 0.0)]
        + [
            float(d.attributes["amount_eur"])
            for d in doc_evidences
            if d.attributes.get("amount_eur") is not None
        ]
    )
    any_visible_damage = any(
        bool(img.attributes.get("visible_damage"))
        and str(img.attributes.get("image_quality") or "good")
        != "unrelated_or_stock"
        for img in image_evidences
    )
    for img in image_evidences:
        quality = str(img.attributes.get("image_quality") or "good")
        visible = bool(img.attributes.get("visible_damage"))
        if (
            not any_visible_damage
            and quality != "low_quality"
            and not visible
            and max_billed >= NON_TRIVIAL_CLAIM_EUR_THRESHOLD
        ):
            issues.append(
                ConsistencyIssue(
                    code="zone_mismatch",
                    severity="critical",
                    evidence_ids=["ev-form-1", img.evidence_id],
                    proof=(
                        f"Photo {img.evidence_id} shows no visible damage (severity='none') "
                        f"while repair claim totals {max_billed:.2f} EUR."
                    ),
                )
            )

    return issues


def check_financial_alignment(
    claim: Claim,
    doc_evidences: list[EvidenceItem],
    image_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
) -> list[ConsistencyIssue]:
    """Compare claimed, quoted, visual, and spoken EUR amounts to flag unexplained gaps."""
    issues: list[ConsistencyIssue] = []
    claimed_amt = float(claim.incident.estimated_amount_eur or 0.0)

    for doc in doc_evidences:
        raw_doc_amt = doc.attributes.get("amount_eur")
        if raw_doc_amt is None or claimed_amt <= 0.0:
            continue
        doc_amt = float(raw_doc_amt)
        tolerance = max(200.0, 0.25 * max(doc_amt, 1.0))
        if abs(claimed_amt - doc_amt) > tolerance:
            issues.append(
                ConsistencyIssue(
                    code="amount_mismatch",
                    severity="critical",
                    evidence_ids=["ev-form-1", doc.evidence_id],
                    proof=(
                        f"Claimed estimated_amount_eur ({claimed_amt:.2f} EUR) diverges from "
                        f"{doc.evidence_id} amount_eur ({doc_amt:.2f} EUR)."
                    ),
                )
            )

    for audio in audio_evidences:
        mismatches = (audio.attributes.get("cross_check") or {}).get(
            "mismatches"
        ) or []
        if "amount_mismatch" in mismatches:
            details = str(
                (audio.attributes.get("cross_check") or {}).get("details")
                or ""
            )
            issues.append(
                ConsistencyIssue(
                    code="amount_mismatch",
                    severity="critical",
                    evidence_ids=[audio.evidence_id],
                    proof=f"{audio.evidence_id} spoken amount conflicts with records. {details}".strip(),
                )
            )

    usable_images = [
        img
        for img in image_evidences
        if img.attributes.get("image_quality") != "low_quality"
    ]
    if usable_images and not doc_evidences and claimed_amt > 0.0:
        visual_total = sum(
            float(img.attributes.get("estimated_cost_eur") or 0.0)
            for img in usable_images
        )
        img_ids = [img.evidence_id for img in usable_images]
        if visual_total > 0.0 and claimed_amt > 3.0 * visual_total:
            issues.append(
                ConsistencyIssue(
                    code="amount_mismatch",
                    severity="critical",
                    evidence_ids=["ev-form-1", *img_ids],
                    proof=(
                        f"Unquoted claim ({claimed_amt:.2f} EUR) exceeds 3.0x visual estimate "
                        f"({visual_total:.2f} EUR) across {img_ids}."
                    ),
                )
            )

    return issues


def check_completeness_and_media_quality(
    doc_evidences: list[EvidenceItem],
    image_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
) -> list[ConsistencyIssue]:
    """Verify required proof exists and flag degraded, unreadable, or stock media."""
    issues: list[ConsistencyIssue] = []

    has_repair_doc = any(
        doc.attributes.get("doc_type") in {"repair_quote", "invoice"}
        or doc.attributes.get("amount_eur") is not None
        for doc in doc_evidences
    )
    if not has_repair_doc:
        issues.append(
            ConsistencyIssue(
                code="missing_quote",
                severity="warning",
                evidence_ids=["ev-form-1"],
                proof="No repair_quote or invoice document (ev-doc-*) is present under C-03.",
            )
        )

    for doc in doc_evidences:
        attrs = doc.attributes
        if attrs.get("extraction_failed") or (
            attrs.get("quote_date") is None
            and attrs.get("amount_eur") is None
            and not attrs.get("parts_and_operations")
        ):
            issues.append(
                ConsistencyIssue(
                    code="low_quality_media",
                    severity="warning",
                    evidence_ids=[doc.evidence_id],
                    proof=f"Document {doc.evidence_id} failed structured extraction or lacks billable details.",
                )
            )

    if not image_evidences:
        issues.append(
            ConsistencyIssue(
                code="low_quality_media",
                severity="warning",
                evidence_ids=["ev-form-1"],
                proof="No damage photograph (ev-image-*) was attached to substantiate visual impact.",
            )
        )

    for img in image_evidences:
        quality = str(img.attributes.get("image_quality") or "good")
        if quality == "low_quality":
            issues.append(
                ConsistencyIssue(
                    code="low_quality_media",
                    severity="warning",
                    evidence_ids=[img.evidence_id],
                    proof=f"Photo {img.evidence_id} is flagged image_quality='low_quality'.",
                )
            )
        elif quality == "unrelated_or_stock":
            issues.append(
                ConsistencyIssue(
                    code="low_quality_media",
                    severity="critical",
                    evidence_ids=[img.evidence_id],
                    proof=f"Photo {img.evidence_id} is flagged image_quality='unrelated_or_stock'.",
                )
            )

    for audio in audio_evidences:
        if audio.attributes.get("audio_quality") == "noisy_or_unclear":
            issues.append(
                ConsistencyIssue(
                    code="low_quality_media",
                    severity="warning",
                    evidence_ids=[audio.evidence_id],
                    proof=f"Audio {audio.evidence_id} is flagged noisy_or_unclear.",
                )
            )

    return issues


def classify_consistency_status(
    issues: list[ConsistencyIssue],
) -> ConsistencyStatus:
    """Classify overall cross-modal state into consistent, ambiguous, or inconsistent."""
    if any(issue.severity == "critical" for issue in issues):
        return "inconsistent"
    if issues:
        return "ambiguous"
    return "consistent"


def assemble_and_validate_evidence_store(
    claim: Claim,
    evidences: list[EvidenceItem],
    fraud: FraudSummary,
    consistency: ConsistencySummary,
    schema_path: str | Path = DEFAULT_EVIDENCE_STORE_SCHEMA_PATH,
) -> tuple[EvidenceStore, dict[str, Any]]:
    """Build EvidenceStore and validate its JSON representation against evidence-store.schema.json."""
    store = EvidenceStore(
        claim_id=claim.claim_id,
        domain="auto",
        evidences=evidences,
        fraud=fraud,
        consistency=consistency,
    )
    payload = store.to_schema_dict()
    schema = read_json_file(schema_path)
    jsonschema.validate(instance=payload, schema=schema)
    return store, payload
