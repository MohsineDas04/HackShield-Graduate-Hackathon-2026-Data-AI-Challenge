from pathlib import Path
from typing import Any
from pydantic import ValidationError
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_policy import Policy
from VeriClaim.tools.TOOL_file_reader import (
    read_json_file,
    resolve_dossier_paths,
    verify_attachments,
)


def link_claim_policy(claim: Claim, dossier_dir: Path) -> Policy:
    """Resolve and validate the Policy linked to a Claim (inline or via policies.json)."""
    if claim.policy is not None:
        if claim.policy_id and claim.policy_id.strip() != claim.policy.policy_id.strip():
            raise ValueError(
                "invalid_input: claim.policy_id does not match inline policy.policy_id"
            )
        if not claim.policy.policy_id.strip():
            raise ValueError("invalid_input: inline policy.policy_id must not be blank")
        return claim.policy

    policy_id = (claim.policy_id or "").strip()
    if not policy_id:
        raise ValueError("invalid_input: claim has neither inline 'policy' nor 'policy_id'")

    policies_raw = read_json_file(dossier_dir / "policies.json")
    if not isinstance(policies_raw, list):
        raise ValueError("invalid_input: 'policies.json' must be a JSON list")

    matched = next(
        (p for p in policies_raw if isinstance(p, dict) and p.get("policy_id") == policy_id),
        None,
    )
    if matched is None:
        raise ValueError(f"invalid_input: policy_id '{policy_id}' not found in 'policies.json'")

    try:
        return Policy.model_validate(matched)
    except ValidationError as e:
        raise ValueError(f"invalid_input: invalid policy data for '{policy_id}': {e}") from e


def validate_and_load_dossier(input_path: str | Path) -> dict[str, Any]:
    """Load, validate, link policy, and verify all attachments for a claim dossier."""
    dossier_dir, claim_path = resolve_dossier_paths(input_path)
    raw_claim = read_json_file(claim_path)

    if not isinstance(raw_claim, dict):
        raise ValueError(f"invalid_input: '{claim_path}' must contain a JSON object")

    try:
        claim = Claim.model_validate(raw_claim)
    except ValidationError as e:
        raise ValueError(f"invalid_input: claim validation failed: {e}") from e

    if not claim.claim_id.strip():
        raise ValueError("invalid_input: 'claim_id' must not be blank")
    if not claim.incident.description.strip():
        raise ValueError("invalid_input: 'incident.description' must not be blank")

    policy = link_claim_policy(claim, dossier_dir)
    attachment_paths = verify_attachments(dossier_dir, claim.attachments)

    return {
        "dossier_dir": dossier_dir,
        "claim_path": claim_path,
        "claim": claim,
        "policy": policy,
        "attachment_paths": attachment_paths,
    }
