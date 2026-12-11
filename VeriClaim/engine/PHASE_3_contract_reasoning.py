from pathlib import Path
from typing import Any
from VeriClaim.middleware.MID_evidence_builder import (
    build_contract_evidences,
    build_form_evidences,
    build_policy_evidences,
)
from VeriClaim.middleware.MID_policy_gates import (
    check_coverage_date_window,
    check_exclusions,
    check_proof_sufficiency,
    detect_declared_peril,
    detect_rule_trigger_clauses,
    is_peril_covered,
    verify_contract_citations,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_clause import ContractReasoningResult, PolicyChecks
from VeriClaim.models.MODEL_evidence_store import EvidenceItem
from VeriClaim.models.MODEL_policy import Policy
from VeriClaim.tools.TOOL_contract_rag import (
    DEFAULT_CONTRACT_PATH,
    parse_contract_clauses,
    retrieve_clauses_bm25,
)


def _build_retrieval_query(
    claim: Claim,
    policy: Policy,
    peril: str,
    checks: PolicyChecks,
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
) -> str:
    tokens = [
        peril,
        policy.product or "",
        " ".join([policy.coverage] if isinstance(policy.coverage, str) else policy.coverage),
        claim.incident.description,
    ]
    if not checks.within_coverage_dates:
        tokens.append("effective dates expired policy period")
    if checks.exclusion_triggered and checks.exclusion_reason:
        tokens.append(checks.exclusion_reason)
    if not checks.required_proof_present or not doc_evidences:
        tokens.append("missing evidence proof human review")
    if doc_evidences:
        tokens.extend(
            kw for doc in doc_evidences for kw in (doc.attributes.get("exclusion_keywords_found") or [])
        )
    if any(aud.attributes.get("cross_check", {}).get("consistent") is False for aud in audio_evidences):
        tokens.append("contradictions fraud review mismatch")
    if image_evidences and all(not img.attributes.get("visible_damage") for img in image_evidences):
        tokens.append("no visible damage contradiction")
    if checks.within_coverage_dates and checks.peril_covered and not checks.exclusion_triggered:
        tokens.append("covered deductible payout")
    return " ".join(t for t in tokens if t)


def run_contract_reasoning(
    claim: Claim,
    policy: Policy,
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
    contract_path: str | Path = DEFAULT_CONTRACT_PATH,
) -> dict[str, Any]:
    """Phase 3 Step 1: retrieve policy clauses with BM25, evaluate deterministic gates, verify citations."""
    clauses = parse_contract_clauses(contract_path)
    form_evidences = build_form_evidences(claim)
    policy_evidences = build_policy_evidences(policy)

    peril = detect_declared_peril(claim)
    within_dates = check_coverage_date_window(claim.incident.date, policy)
    peril_covered = is_peril_covered(peril, policy)
    exclusion_triggered, exclusion_reason, excl_ids = check_exclusions(
        claim, image_evidences, doc_evidences, audio_evidences
    )
    proof_ok, supporting_ids = check_proof_sufficiency(image_evidences, doc_evidences)

    policy_checks = PolicyChecks(
        within_coverage_dates=within_dates,
        peril_covered=peril_covered,
        exclusion_triggered=exclusion_triggered,
        exclusion_reason=exclusion_reason,
        required_proof_present=proof_ok,
    )

    available_ids = {c.clause_id for c in clauses}
    applicable_ids = detect_rule_trigger_clauses(
        claim,
        policy,
        policy_checks,
        image_evidences,
        doc_evidences,
        audio_evidences,
        available_ids,
    )
    query = _build_retrieval_query(
        claim, policy, peril, policy_checks, image_evidences, doc_evidences, audio_evidences
    )
    retrieved = retrieve_clauses_bm25(query, clauses, rule_trigger_ids=applicable_ids)

    proof_parts = [
        f"Coverage dates check ({within_dates}) and peril '{peril}' check ({peril_covered}) "
        f"evaluated from ev-form-incident-date and ev-policy-coverage against C-01.",
        (
            f"Exclusion check (True: {exclusion_reason}) triggered on {', '.join(excl_ids)} -> C-02."
            if exclusion_triggered
            else "Exclusion check (False): no mechanical failure or wear exclusions found across ev-form-incident-description, ev-doc-*, ev-audio-*."
        ),
        (
            f"Proof sufficiency (True): substantiated by {', '.join(supporting_ids)}."
            if proof_ok
            else "Proof sufficiency (False): missing usable ev-doc-* or damaged ev-image-* -> C-03."
        ),
        f"Applicable verified clauses: {applicable_ids}.",
    ]

    reasoning = ContractReasoningResult(
        retrieved_clauses=retrieved,
        policy_checks=policy_checks,
        applicable_clause_ids=applicable_ids,
        proof=" ".join(proof_parts),
    )

    verified_clauses = verify_contract_citations(reasoning, clauses)
    contract_evidences = build_contract_evidences(applicable_ids, clauses)

    return {
        "reasoning": reasoning,
        "verified_clauses": verified_clauses,
        "form_evidences": form_evidences,
        "policy_evidences": policy_evidences,
        "contract_evidences": contract_evidences,
    }
