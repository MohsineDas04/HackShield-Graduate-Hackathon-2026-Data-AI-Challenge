import json
from typing import Any
from VeriClaim.middleware.MID_arbitration_guardrails import (
    expected_letter_type,
    validate_settlement_letter,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_decision import DecisionOutcome, SettlementLetter
from VeriClaim.models.MODEL_policy import Policy
from VeriClaim.tools.TOOL_llm import call_llm_json

FRENCH_HINT_TOKENS = (
    "choc",
    "sinistre",
    "pare-chocs",
    "arriere",
    "arrière",
    "devis",
    "conducteur",
    "vehicule",
    "véhicule",
    "glissiere",
    "glissière",
    "portiere",
    "portière",
    "reparation",
    "réparation",
)


def build_letter_claim_metadata(claim: Claim, policy: Policy) -> dict[str, Any]:
    """Extract safe reference metadata (claim_id, incident.date, policy terms, language hint) for letter drafting."""
    desc_low = claim.incident.description.lower()
    language = "fr" if any(tok in desc_low for tok in FRENCH_HINT_TOKENS) else "en"
    return {
        "claim_id": claim.claim_id,
        "incident_date": claim.incident.date.isoformat(),
        "policy_id": policy.policy_id,
        "deductible_eur": float(policy.deductible_eur),
        "language": language,
    }


def _build_letter_prompt(
    decision: DecisionOutcome,
    claim_metadata: dict[str, Any],
    cited_clause_texts: dict[str, dict[str, str]],
    payout_breakdown: tuple[float, float, float] | None,
    retry_feedback: str | None = None,
) -> str:
    """Build formal policyholder letter drafting prompt aligned with verdict and tone rules."""
    exp_type = expected_letter_type(decision)
    expected_clauses = [c for c in decision.citations if c.startswith("C-")]
    quote_eur, policy_ded, effective_ded = payout_breakdown or (
        float(decision.eligible_amount_eur or 0.0),
        float(claim_metadata.get("deductible_eur") or 0.0),
        float(claim_metadata.get("deductible_eur") or 0.0),
    )

    tone_guidance = (
        f"- Decision is COVERED (settlement_approval). State verified repair estimate ({quote_eur:.2f} EUR), "
        f"applicable deductible ({effective_ded:.2f} EUR, noting waiver under C-13 if 0.00 when policy deductible was {policy_ded:.2f} EUR), "
        f"exact net settlement payout ({float(decision.eligible_amount_eur or 0.0):.2f} EUR — if 0.00 EUR, clearly explain repairs are under the deductible under C-05), "
        "and bank-transfer payment / repair release next steps."
        if decision.decision == "covered"
        else (
            "- Decision is NOT COVERED (coverage_denial). Clearly explain the factual policy/date/exclusion reason "
            "with exact C-* clause references, state payout_amount_eur = 0.0, and provide clear dispute/appeal contact instructions."
            if decision.decision == "not_covered"
            else (
                "- Decision is UNDETERMINED with route=fraud_review (pending_review). Write a strictly NEUTRAL holding notice "
                "stating complementary documentation & workshop inspection review is in progress under C-04. "
                "CRITICAL: NEVER use words like 'fraud', 'fraude', 'fraud_score', 'fraud_review', or internal signal names; "
                "never accuse the policyholder."
                if decision.route == "fraud_review"
                else "- Decision is UNDETERMINED with route=human_review (pending_review). Write a polite, actionable holding notice "
                "requesting missing documents (e.g. itemized repair quote under C-03), clearer daylight photos (under C-12), "
                "or confirming senior claims adjuster review for high-value damage (under C-11)."
            )
        )
    )

    retry_block = (
        f"\nPREVIOUS DRAFT REJECTED BY CONSISTENCY CHECK:\n{retry_feedback}\n"
        "Fix every violation listed above immediately.\n"
        if retry_feedback
        else ""
    )

    payload = {
        "claim_metadata": claim_metadata,
        "decision_json": decision.model_dump(mode="json", exclude={"letter_draft"}),
        "payout_breakdown": {
            "verified_quote_eur": quote_eur,
            "policy_deductible_eur": policy_ded,
            "effective_deductible_eur": effective_ded,
            "net_payout_eur": float(decision.eligible_amount_eur or 0.0),
        },
        "cited_clauses_verbatim": cited_clause_texts,
        "required_letter_type": exp_type,
        "required_cited_clauses": expected_clauses,
    }

    lang = claim_metadata.get("language", "en")
    lang_instruction = (
        "Write subject and body in polished FRENCH matching the claimant's dossier language."
        if lang == "fr"
        else "Write subject and body in clear, professional ENGLISH."
    )

    return (
        "You are VeriClaim's Policyholder Communications Specialist. Draft a formal letter based strictly "
        "on the audited decision.json, claim_metadata, payout_breakdown, and verbatim cited clauses below.\n\n"
        "REQUIREMENTS:\n"
        f"- {lang_instruction}\n"
        f"- letter_type MUST be '{exp_type}'.\n"
        f"- recipient_claim_id MUST be '{decision.claim_id}'.\n"
        f"- payout_amount_eur MUST equal {float(decision.eligible_amount_eur or 0.0):.2f}.\n"
        f"- cited_clauses MUST include all C-* IDs from required_cited_clauses ({expected_clauses}) and ONLY valid C-* IDs.\n"
        f"{tone_guidance}\n"
        f"{retry_block}\n"
        "Return ONLY valid JSON matching:\n"
        "{\n"
        '  "subject": "str",\n'
        '  "recipient_claim_id": "str",\n'
        '  "letter_type": "settlement_approval | coverage_denial | pending_review",\n'
        '  "payout_amount_eur": 0.0,\n'
        '  "cited_clauses": ["C-..."],\n'
        '  "body": "str containing the complete formatted policyholder letter"\n'
        "}\n\n"
        f"INPUT PAYLOAD:\n{json.dumps(payload, indent=2, ensure_ascii=False)}"
    )


def _fallback_letter(
    decision: DecisionOutcome,
    claim_metadata: dict[str, Any],
) -> SettlementLetter:
    """Deterministic safe letter fallback if LLM retries still fail consistency validation."""
    exp_type = expected_letter_type(decision)
    cited = [c for c in decision.citations if c.startswith("C-")]
    payout = round(float(decision.eligible_amount_eur or 0.0), 2)
    cid = decision.claim_id
    pol = claim_metadata.get("policy_id", "N/A")
    inc_date = claim_metadata.get("incident_date", "N/A")
    clauses_label = ", ".join(cited) if cited else "policy terms"

    if exp_type == "settlement_approval":
        subject = f"Claim {cid} — Settlement Approval Notice ({payout:.2f} EUR)"
        body = (
            f"Dear Policyholder,\n\n"
            f"Regarding claim {cid} (policy {pol}, incident date {inc_date}), coverage is approved "
            f"under {clauses_label}. The verified net settlement payable is {payout:.2f} EUR.\n\n"
            "Sincerely,\nVeriClaim Claims Department"
        )
    elif exp_type == "coverage_denial":
        subject = f"Claim {cid} — Coverage Decision Notice"
        body = (
            f"Dear Policyholder,\n\n"
            f"Following review of claim {cid} (policy {pol}, incident date {inc_date}) under {clauses_label}, "
            "coverage cannot be extended for this event (payable amount: 0.00 EUR). "
            "If you wish to appeal this decision, please contact our Claims Review Desk with supporting documentation.\n\n"
            "Sincerely,\nVeriClaim Claims Department"
        )
    else:
        subject = f"Claim {cid} — File Under Specialist Review"
        body = (
            f"Dear Policyholder,\n\n"
            f"Claim {cid} (policy {pol}, incident date {inc_date}) is currently under complementary review "
            f"by a specialist adjuster with reference to {clauses_label}. Please provide any requested "
            "estimates or clear photographs so we may finalize your file promptly.\n\n"
            "Sincerely,\nVeriClaim Claims Department"
        )

    return SettlementLetter(
        subject=subject,
        recipient_claim_id=cid,
        letter_type=exp_type,
        payout_amount_eur=payout,
        cited_clauses=cited,
        body=body,
    )


def run_letter_drafting(
    decision: DecisionOutcome,
    claim_metadata: dict[str, Any],
    verified_clauses: dict[str, dict[str, str]],
    payout_breakdown: tuple[float, float, float] | None = None,
    max_retries: int = 2,
) -> SettlementLetter:
    """Phase 4 Step 2: Draft policyholder letter and verify payout & C-* consistency in Python."""
    decision_clauses = [c for c in decision.citations if c.startswith("C-")]
    cited_clause_texts = {
        cid: verified_clauses[cid]
        for cid in (decision_clauses or list(verified_clauses.keys()))
        if cid in verified_clauses
    }

    retry_feedback: str | None = None
    for attempt in range(max_retries + 1):
        prompt = _build_letter_prompt(
            decision=decision,
            claim_metadata=claim_metadata,
            cited_clause_texts=cited_clause_texts,
            payout_breakdown=payout_breakdown,
            retry_feedback=retry_feedback,
        )
        try:
            letter = call_llm_json(prompt, response_model=SettlementLetter)
        except ValueError as e:
            retry_feedback = f"Schema/JSON error on attempt {attempt + 1}: {e}"
            continue

        errors = validate_settlement_letter(letter, decision, verified_clauses)
        if not errors:
            return letter

        retry_feedback = "; ".join(errors)

    return _fallback_letter(decision, claim_metadata)
