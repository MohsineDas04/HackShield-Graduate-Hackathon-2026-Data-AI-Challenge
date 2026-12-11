from pathlib import Path
import re
from typing import Any
from VeriClaim.models.MODEL_clause import PolicyChecks
from VeriClaim.models.MODEL_decision import (
    DecisionOutcome,
    DecisionType,
    ErrorState,
    FraudRiskLevel,
    LetterType,
    RouteType,
    SettlementLetter,
)
from VeriClaim.models.MODEL_evidence_store import EvidenceStore
from VeriClaim.tools.TOOL_file_reader import write_json_file, write_text_file

CONFIDENCE_REVIEW_THRESHOLD = 0.65
EV_ID_RE = re.compile(r"\bev-[a-z0-9-]+\b")
CLAUSE_ID_RE = re.compile(r"\bC-\d+\b")
INTERNAL_FRAUD_TERMS = (
    "fraud_score",
    "fraud_review",
    "pre_incident_quote",
    "amount_inflation",
    "zone_contradiction",
    "unrelated_or_stock_media",
    "narrative_audio_conflict",
    "repeat_claim_history",
)
ACCUSATORY_FRAUD_TERMS = (
    "fraud",
    "fraude",
    "fraudulent",
    "fraudster",
    "frauduleux",
    "scam",
    "escroquerie",
    "fabricated",
    "mensonge",
)


def build_blind_arbitration_context(
    evidence_store: EvidenceStore,
    verified_clauses: dict[str, dict[str, str]],
    policy_checks: PolicyChecks,
) -> dict[str, Any]:
    """Assemble strictly audited EvidenceStore + C-* context for blind arbitration (zero raw files)."""
    store_dict = evidence_store.to_schema_dict()
    return {
        "evidence_store": store_dict,
        "policy_checks": policy_checks.model_dump(mode="json"),
        "verified_clauses": verified_clauses,
        "allowed_evidence_ids": sorted(evidence_store.evidence_ids()),
        "allowed_clause_ids": sorted(verified_clauses.keys()),
    }


def validate_decision_citations(
    citations: list[str],
    explanation: str,
    evidence_store: EvidenceStore,
    verified_clauses: dict[str, dict[str, str]],
) -> tuple[list[str], list[str]]:
    """Verify every cited ev-* and C-* ID exists in audited EvidenceStore / retrieved clauses."""
    allowed_ev = evidence_store.evidence_ids()
    allowed_clauses = set(verified_clauses.keys())
    allowed_all = allowed_ev | allowed_clauses

    deduped = list(dict.fromkeys(c.strip() for c in citations if c and c.strip()))
    errors: list[str] = []

    unknown_cited = [cid for cid in deduped if cid not in allowed_all]
    if unknown_cited:
        errors.append(f"Unknown citation IDs in citations: {unknown_cited}")

    mentioned_ev = set(EV_ID_RE.findall(explanation))
    mentioned_clauses = set(CLAUSE_ID_RE.findall(explanation))
    unknown_in_text = sorted((mentioned_ev - allowed_ev) | (mentioned_clauses - allowed_clauses))
    if unknown_in_text:
        errors.append(f"Unknown citation IDs referenced in explanation: {unknown_in_text}")

    if not any(cid in allowed_ev for cid in deduped):
        errors.append("Citations must include at least one valid ev-* EvidenceStore ID.")
    if allowed_clauses and not any(cid in allowed_clauses for cid in deduped):
        errors.append("Citations must include at least one valid C-* contract clause ID.")

    return deduped, errors


def select_fallback_citations(
    evidence_store: EvidenceStore,
    verified_clauses: dict[str, dict[str, str]],
) -> list[str]:
    """Select grounded ev-* and C-* IDs present in audited evidence for fallback decisions."""
    ev_ids = [ev.evidence_id for ev in evidence_store.evidences if not ev.evidence_id.startswith("ev-contract-")]
    clause_ids = list(verified_clauses.keys())
    return list(dict.fromkeys([*ev_ids[:4], *clause_ids]))


def compute_deterministic_routing(
    evidence_store: EvidenceStore,
    policy_checks: PolicyChecks,
    verified_clauses: dict[str, dict[str, str]],
    llm_confidence: float,
    confidence_threshold: float = CONFIDENCE_REVIEW_THRESHOLD,
) -> tuple[DecisionType, RouteType, bool, ErrorState | None]:
    """Enforce deterministic Phase 4 decision & routing alignment across audited signals."""
    fraud_score = float(evidence_store.fraud.score)
    consistency_status = evidence_store.consistency.status

    if fraud_score >= 0.50:
        return "undetermined", "fraud_review", True, None

    if (
        not policy_checks.within_coverage_dates
        or not policy_checks.peril_covered
        or policy_checks.exclusion_triggered
    ):
        return "not_covered", "automatic", False, None

    if consistency_status == "inconsistent":
        return "undetermined", "fraud_review", True, None

    if (
        consistency_status == "ambiguous"
        or not policy_checks.required_proof_present
        or "C-11" in verified_clauses
        or "C-12" in verified_clauses
    ):
        is_low_quality = "C-12" in verified_clauses or any(
            "low_quality_media" in issue for issue in evidence_store.consistency.issues
        )
        err: ErrorState = "low_quality" if is_low_quality else "needs_human_review"
        return "undetermined", "human_review", True, err

    if llm_confidence < confidence_threshold:
        return "undetermined", "human_review", True, "needs_human_review"

    return "covered", "automatic", False, None


def extract_payout_breakdown(
    evidence_store: EvidenceStore,
    verified_clauses: dict[str, dict[str, str]],
) -> tuple[float, float, float]:
    """Return (verified_quote_eur, policy_deductible_eur, effective_deductible_eur)."""
    doc_amounts = [
        float(ev.attributes["amount_eur"])
        for ev in evidence_store.evidences
        if ev.source_type == "pdf" and ev.attributes.get("amount_eur") is not None
    ]
    if doc_amounts:
        verified_quote_eur = max(doc_amounts)
    else:
        form_amounts = [
            float(ev.attributes["estimated_amount_eur"])
            for ev in evidence_store.evidences
            if ev.source_type == "form" and ev.attributes.get("estimated_amount_eur") is not None
        ]
        if form_amounts:
            verified_quote_eur = form_amounts[0]
        else:
            verified_quote_eur = sum(
                float(ev.attributes.get("estimated_cost_eur") or 0.0)
                for ev in evidence_store.evidences
                if ev.source_type == "image"
            )

    policy_ev = next(
        (ev for ev in evidence_store.evidences if ev.evidence_id == "ev-policy-coverage"),
        None,
    )
    deductible_eur = 0.0
    coverages: list[str] = []
    if policy_ev is not None:
        deductible_eur = float(policy_ev.attributes.get("deductible_eur") or 0.0)
        coverages = [str(c) for c in (policy_ev.attributes.get("coverages") or [])]

    # C-13 Glass protection rider waives standard deductible when glass_rider is active
    effective_deductible = (
        0.0 if ("C-13" in verified_clauses or "glass_rider" in coverages) else deductible_eur
    )
    return round(verified_quote_eur, 2), round(deductible_eur, 2), round(effective_deductible, 2)


def calculate_eligible_amount_eur(
    decision: DecisionType,
    evidence_store: EvidenceStore,
    verified_clauses: dict[str, dict[str, str]],
) -> float:
    """Calculate payout strictly in Python per C-05 (and C-13 glass rider waiver)."""
    if decision != "covered":
        return 0.0

    verified_quote_eur, _, effective_deductible = extract_payout_breakdown(
        evidence_store, verified_clauses
    )
    return round(max(0.0, verified_quote_eur - effective_deductible), 2)


def infer_decision_fraud_risk(fraud_score: float) -> FraudRiskLevel:
    """Map numeric fraud score to DecisionOutcome fraud_risk band."""
    if fraud_score >= 0.65:
        return "high"
    if fraud_score >= 0.35:
        return "moderate"
    return "low"


def expected_letter_type(decision: DecisionOutcome) -> LetterType:
    """Map audited DecisionOutcome verdict to required policyholder letter type."""
    if decision.decision == "covered":
        return "settlement_approval"
    if decision.decision == "not_covered":
        return "coverage_denial"
    return "pending_review"


def _body_mentions_amount(body: str, amount: float) -> bool:
    """Check whether body contains the numeric settlement amount (EN/FR formatting)."""
    normalized = body.replace("\u00a0", "").replace(" ", "").replace(",", ".")
    variants = {f"{amount:.2f}"}
    if float(amount).is_integer():
        variants.add(str(int(amount)))
    return any(v in normalized for v in variants)


def validate_settlement_letter(
    letter: SettlementLetter,
    decision: DecisionOutcome,
    verified_clauses: dict[str, dict[str, str]],
) -> list[str]:
    """Verify letter payout, cited C-* clauses, type, and neutral tone match decision.json."""
    errors: list[str] = []
    if letter.recipient_claim_id != decision.claim_id:
        errors.append(
            f"recipient_claim_id '{letter.recipient_claim_id}' != '{decision.claim_id}'"
        )

    exp_type = expected_letter_type(decision)
    if letter.letter_type != exp_type:
        errors.append(f"letter_type '{letter.letter_type}' != '{exp_type}'")

    expected_payout = round(float(decision.eligible_amount_eur or 0.0), 2)
    if abs(letter.payout_amount_eur - expected_payout) > 0.01:
        errors.append(
            f"payout_amount_eur {letter.payout_amount_eur:.2f} != {expected_payout:.2f}"
        )

    if decision.decision == "covered" and not _body_mentions_amount(letter.body, expected_payout):
        errors.append(
            f"body does not explicitly state net settlement amount {expected_payout:.2f} EUR"
        )

    allowed_clauses = set(verified_clauses.keys())
    unknown_cited = [c for c in letter.cited_clauses if c not in allowed_clauses]
    if unknown_cited:
        errors.append(f"Unknown C-* clauses in cited_clauses: {unknown_cited}")

    unknown_in_body = sorted(set(CLAUSE_ID_RE.findall(letter.body)) - allowed_clauses)
    if unknown_in_body:
        errors.append(f"Unknown C-* clauses mentioned in body: {unknown_in_body}")

    expected_clauses = [c for c in decision.citations if c.startswith("C-")]
    missing_clauses = [c for c in expected_clauses if c not in letter.cited_clauses]
    if missing_clauses:
        errors.append(f"Missing required decision clauses in cited_clauses: {missing_clauses}")

    combined_low = f"{letter.subject} {letter.body}".lower()
    leaked_internal = [term for term in INTERNAL_FRAUD_TERMS if term in combined_low]
    if leaked_internal:
        errors.append(f"Internal fraud labels leaked into letter: {leaked_internal}")

    if decision.route == "fraud_review":
        accusatory = [
            term
            for term in ACCUSATORY_FRAUD_TERMS
            if re.search(rf"\b{re.escape(term)}\b", combined_low)
        ]
        if accusatory:
            errors.append(
                f"Non-neutral fraud wording in fraud_review letter: {accusatory}"
            )

    return errors


def persist_run_bundle(
    results_dir: str | Path,
    claim_id: str,
    evidence_store_payload: dict[str, Any],
    decision_outcome: DecisionOutcome,
    letter: SettlementLetter,
    metrics: dict[str, Any],
) -> dict[str, str]:
    """Persist evidence_store.json, decision.json, settlement_letter.txt, and metrics.json under results/<claim_id>/."""
    bundle_dir = Path(results_dir) / claim_id
    es_path = write_json_file(bundle_dir / "evidence_store.json", evidence_store_payload)
    dec_path = write_json_file(
        bundle_dir / "decision.json",
        decision_outcome.model_dump(mode="json", exclude_none=True),
    )
    letter_path = write_text_file(bundle_dir / "settlement_letter.txt", letter.format_text())
    metrics_path = write_json_file(bundle_dir / "metrics.json", metrics)
    return {
        "bundle_dir": str(bundle_dir),
        "evidence_store": str(es_path),
        "decision": str(dec_path),
        "settlement_letter": str(letter_path),
        "metrics": str(metrics_path),
    }
