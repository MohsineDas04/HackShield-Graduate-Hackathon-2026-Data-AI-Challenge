import json
from pathlib import Path
from typing import Any
from VeriClaim.middleware.MID_dossier_validator import (
    validate_and_load_dossier,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_classification import DomainClassification
from VeriClaim.models.MODEL_policy import Policy
from VeriClaim.tools.TOOL_llm import call_llm_json

ALLOWED_DOMAINS = ("auto", "habitation", "health", "liability")

EXPECTED_CLASSIFICATION_SCHEMA = {
    "domain": "string[auto | habitation | health | liability]",
    "confidence": "float[0.0 to 1.0]",
    "proof": "string[explanation of why this domain was chosen]",
}


def classify_domain(claim: Claim, policy: Policy) -> DomainClassification:
    """Zero-shot classify the claim into one of the supported insurance domains."""
    payload = {
        "claim": claim.model_dump(mode="json"),
        "policy": policy.model_dump(mode="json"),
    }
    prompt = (
        "Perform zero-shot classification on this insurance claim dossier "
        f"and choose one domain from {list(ALLOWED_DOMAINS)}.\n"
        "Base your decision primarily on the actual incident description, location, "
        "and attachments (not only the declared domain tag if it conflicts).\n"
        f"Return ONLY a JSON object with these exact keys:\n"
        f"{json.dumps(EXPECTED_CLASSIFICATION_SCHEMA, indent=2)}\n\n"
        f"Claim dossier:\n{json.dumps(payload, indent=2, ensure_ascii=False)}"
    )
    return call_llm_json(prompt, response_model=DomainClassification)


def run_phase_1(input_path: str | Path) -> dict[str, Any]:
    """Phase 1: ingest, validate files/fields, link policy, and classify claim domain."""
    dossier = validate_and_load_dossier(input_path)
    claim: Claim = dossier["claim"]
    policy: Policy = dossier["policy"]

    classification = classify_domain(claim, policy)
    declared_domain = claim.domain.strip().lower() if claim.domain else None
    domain_mismatch = bool(
        declared_domain and declared_domain != classification.domain
    )

    return {
        "dossier_dir": str(dossier["dossier_dir"]),
        "claim_path": str(dossier["claim_path"]),
        "claim": claim,
        "policy": policy,
        "attachment_paths": [str(p) for p in dossier["attachment_paths"]],
        "classification": classification,
        "domain_mismatch": domain_mismatch,
    }
