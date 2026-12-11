from datetime import date
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_clause import ContractClause, ContractReasoningResult, PolicyChecks
from VeriClaim.models.MODEL_evidence_store import EvidenceItem
from VeriClaim.models.MODEL_policy import Policy

EXCLUSION_TRIGGERS = (
    "mechanical_failure",
    "mechanical failure",
    "panne mecanique",
    "panne mécanique",
    "wear and tear",
    "wear_and_tear",
    "usure",
    "normal wear",
)

PERIL_ALIASES: dict[str, set[str]] = {
    "collision": {"collision_damage", "dommages collision", "collision"},
    "glass": {"glass", "glass_rider", "collision_damage", "dommages collision"},
    "storm": {"storm", "collision_damage", "dommages collision"},
    "theft": {"theft", "vol"},
}


def detect_declared_peril(claim: Claim) -> str:
    """Normalize incident peril from claim.incident.type and description."""
    inc_type = (claim.incident.type or "").strip().lower()
    desc = claim.incident.description.lower()

    if inc_type == "mechanical_failure" or any(
        kw in desc for kw in ("mechanical failure", "engine failure", "panne mecanique", "panne mécanique", "wear and tear", "usure")
    ):
        return "mechanical_failure"
    if inc_type in ("storm_glass", "storm") or any(w in desc for w in ("hail", "storm", "windstorm", "branch", "grêle", "grele")):
        return "storm" if "windshield" not in desc and "glass" not in desc else "glass"
    if inc_type == "glass" or any(w in desc for w in ("windshield", "pare-brise", "rear glass", "sunroof")) and "collision" not in desc:
        return "glass"
    if inc_type == "theft" or "theft" in desc or "stolen" in desc:
        return "theft"
    return "collision"


def is_peril_covered(peril: str, policy: Policy) -> bool:
    """Check whether the detected peril is covered by the policy coverages."""
    if peril == "mechanical_failure":
        return False
    raw_covs = [policy.coverage] if isinstance(policy.coverage, str) else policy.coverage
    norm_covs = {c.strip().lower() for c in raw_covs}
    accepted = PERIL_ALIASES.get(peril, {peril})
    return bool(norm_covs & accepted)


def check_coverage_date_window(incident_date: date, policy: Policy) -> bool:
    """Gate C-01: verify incident.date falls within [effective_from, effective_to]."""
    if policy.effective_from and incident_date < policy.effective_from:
        return False
    if policy.effective_to and incident_date > policy.effective_to:
        return False
    return True


def check_exclusions(
    claim: Claim,
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
) -> tuple[bool, str | None, list[str]]:
    """Gate C-02: scan form, docs, images, and audio for excluded causes."""
    hits: list[str] = []
    citing_ids: list[str] = []

    inc_type = (claim.incident.type or "").strip().lower()
    desc_low = claim.incident.description.lower()
    for kw in EXCLUSION_TRIGGERS:
        if kw == inc_type or kw in desc_low:
            hits.append(kw)
            if "ev-form-incident-description" not in citing_ids:
                citing_ids.append("ev-form-incident-description")

    for doc in doc_evidences:
        doc_kws = doc.attributes.get("exclusion_keywords_found") or []
        doc_text = f"{doc.claim} {' '.join(doc.attributes.get('damaged_zones') or [])}".lower()
        found_here = list(doc_kws) + [kw for kw in EXCLUSION_TRIGGERS if kw in doc_text]
        if found_here:
            hits.extend(found_here)
            citing_ids.append(doc.evidence_id)

    for aud in audio_evidences:
        aud_text = f"{aud.attributes.get('spoken_cause', '')} {aud.attributes.get('transcript', '')}".lower()
        found_aud = [kw for kw in EXCLUSION_TRIGGERS if kw in aud_text]
        if found_aud:
            hits.extend(found_aud)
            citing_ids.append(aud.evidence_id)

    # Pure non-collision mechanical failure with zero collision damage in images
    if hits:
        unique_hits = list(dict.fromkeys(hits))
        return True, f"Excluded cause detected: {', '.join(unique_hits)}", citing_ids

    return False, None, []


def check_proof_sufficiency(
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
) -> tuple[bool, list[str]]:
    """Gate C-03: verify at least one supporting repair document or usable damage photo exists."""
    valid_docs = [doc.evidence_id for doc in doc_evidences]
    usable_images = [
        img.evidence_id
        for img in image_evidences
        if img.attributes.get("image_quality") == "good"
        and img.attributes.get("visible_damage") is True
    ]
    supporting = valid_docs + usable_images
    return len(supporting) > 0, supporting


def detect_rule_trigger_clauses(
    claim: Claim,
    policy: Policy,
    checks: PolicyChecks,
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
    audio_evidences: list[EvidenceItem],
    available_clause_ids: set[str],
) -> list[str]:
    """Deterministically select applicable C-* clause IDs present in the contract."""
    triggers: list[str] = []

    if "C-01" in available_clause_ids:
        triggers.append("C-01")
    if checks.exclusion_triggered and "C-02" in available_clause_ids:
        triggers.append("C-02")
    has_bad_image_quality = any(
        img.attributes.get("image_quality") in {"low_quality", "unrelated_or_stock"}
        for img in image_evidences
    )
    if (
        not checks.required_proof_present
        or not doc_evidences
        or has_bad_image_quality
    ) and "C-03" in available_clause_ids:
        triggers.append("C-03")

    # Contradiction signals that invoke C-04
    has_contradiction = False
    for aud in audio_evidences:
        if aud.attributes.get("cross_check", {}).get("consistent") is False:
            has_contradiction = True
    for doc in doc_evidences:
        q_date = doc.attributes.get("quote_date")
        if q_date and str(q_date) < claim.incident.date.isoformat():
            has_contradiction = True
        doc_amt = doc.attributes.get("amount_eur")
        claimed_amt = claim.estimated_amount_eur or claim.incident.estimated_amount_eur
        if doc_amt is not None and claimed_amt is not None:
            if abs(float(claimed_amt) - float(doc_amt)) > max(200.0, 0.25 * float(doc_amt)):
                has_contradiction = True
    usable_good_images = [
        img for img in image_evidences if img.attributes.get("image_quality") == "good"
    ]
    if usable_good_images and all(not img.attributes.get("visible_damage") for img in usable_good_images):
        if (claim.estimated_amount_eur or claim.incident.estimated_amount_eur or 0) > 0:
            has_contradiction = True

    if has_contradiction and "C-04" in available_clause_ids:
        triggers.append("C-04")

    if (
        checks.within_coverage_dates
        and checks.peril_covered
        and not checks.exclusion_triggered
        and checks.required_proof_present
        and not has_contradiction
        and not has_bad_image_quality
        and policy.deductible_eur >= 0
        and "C-05" in available_clause_ids
    ):
        triggers.append("C-05")

    # Extended contract clauses (when auto-policy-extended.md is loaded)
    raw_covs = {
        c.strip().lower()
        for c in ([policy.coverage] if isinstance(policy.coverage, str) else policy.coverage)
    }
    peril = detect_declared_peril(claim)
    if peril == "glass" and "C-06" in available_clause_ids:
        triggers.append("C-06")
    if peril == "storm" and "C-07" in available_clause_ids:
        triggers.append("C-07")
    if raw_covs == {"third_party_liability"} and "C-08" in available_clause_ids:
        triggers.append("C-08")
    if not checks.within_coverage_dates and "C-09" in available_clause_ids:
        triggers.append("C-09")
    if checks.exclusion_triggered and "C-10" in available_clause_ids:
        triggers.append("C-10")
    claimed_amt = claim.estimated_amount_eur or claim.incident.estimated_amount_eur or 0
    if claimed_amt > 15000 and "C-11" in available_clause_ids:
        triggers.append("C-11")
    if any(
        img.attributes.get("image_quality") in {"low_quality", "unrelated_or_stock"}
        for img in image_evidences
    ) and "C-12" in available_clause_ids:
        triggers.append("C-12")
    if "glass_rider" in raw_covs and "C-13" in available_clause_ids:
        triggers.append("C-13")

    return list(dict.fromkeys(triggers))


def verify_contract_citations(
    reasoning: ContractReasoningResult,
    clauses: list[ContractClause],
) -> dict[str, dict[str, str]]:
    """Verify every applicable C-* clause ID exists in the source contract and return verbatim map."""
    by_id = {c.clause_id: c for c in clauses}
    verified: dict[str, dict[str, str]] = {}
    for cid in reasoning.applicable_clause_ids:
        if cid not in by_id:
            raise ValueError(f"citation_invalid: clause '{cid}' does not exist in source contract")
        clause = by_id[cid]
        verified[cid] = {"clause_id": clause.clause_id, "title": clause.title, "text": clause.text}
    return verified
