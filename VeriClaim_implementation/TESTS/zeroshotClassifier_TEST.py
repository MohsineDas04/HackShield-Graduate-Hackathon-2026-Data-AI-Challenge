import json
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from litellm import completion

load_dotenv()
api_key = os.environ.get("LLM_API_KEY")
model_name = os.environ.get("LLM_MODEL") or "gemini/gemini-4-hydrogen"

ALLOWED_DOMAINS = ("auto", "habitation", "health", "liability")

expected_structure = {
    "domain": "string[auto | habitation | health | liability]",
    "confidence": "float[0.0 to 1.0]",
    "proof": "string[explanation of why this domain was chosen]",
}


def _read_json(file_path: Path):
    if not file_path.is_file():
        raise FileNotFoundError(f"invalid_input: missing file '{file_path}'")
    try:
        with file_path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"invalid_input: invalid JSON in '{file_path}': {e}"
        ) from e


def validate_dossier(dossier_path: str) -> dict:
    dossier_dir = Path(dossier_path)
    if not dossier_dir.is_dir():
        raise FileNotFoundError(
            f"invalid_input: dossier directory not found '{dossier_dir}'"
        )

    claim = _read_json(dossier_dir / "claim.json")
    if not isinstance(claim, dict):
        raise ValueError("invalid_input: 'claim.json' must be a JSON object")

    if (
        not isinstance(claim.get("claim_id"), str)
        or not claim["claim_id"].strip()
    ):
        raise ValueError("invalid_input: missing required field 'claim_id'")

    incident = claim.get("incident")
    if not isinstance(incident, dict):
        raise ValueError("invalid_input: missing required object 'incident'")
    if (
        not isinstance(incident.get("date"), str)
        or not incident["date"].strip()
    ):
        raise ValueError(
            "invalid_input: missing required field 'incident.date'"
        )
    if (
        not isinstance(incident.get("description"), str)
        or not incident["description"].strip()
    ):
        raise ValueError(
            "invalid_input: missing required field 'incident.description'"
        )

    inline_policy = claim.get("policy")
    policy_id = claim.get("policy_id")

    if isinstance(inline_policy, dict) and inline_policy:
        resolved_policy = inline_policy
    elif isinstance(policy_id, str) and policy_id.strip():
        policies = _read_json(dossier_dir / "policies.json")
        if not isinstance(policies, list):
            raise ValueError(
                "invalid_input: 'policies.json' must be a JSON list"
            )
        resolved_policy = next(
            (
                p
                for p in policies
                if isinstance(p, dict) and p.get("policy_id") == policy_id
            ),
            None,
        )
        if resolved_policy is None:
            raise ValueError(
                f"invalid_input: policy_id '{policy_id}' not found in 'policies.json'"
            )
    else:
        raise ValueError(
            "invalid_input: claim must include an inline 'policy' object or a 'policy_id' matching 'policies.json'"
        )

    return {"claim": claim, "policy": resolved_policy}


def classify_claim(dossier_path: str) -> dict:
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set. Check your .env file.")

    validated = validate_dossier(dossier_path)

    message = [
        {
            "role": "user",
            "content": (
                "Perform zero-shot classification on this insurance claim dossier "
                f"and choose one domain from {list(ALLOWED_DOMAINS)}.\n"
                f"Return ONLY a JSON object with these exact keys:\n{expected_structure}\n\n"
                f"Claim dossier:\n{json.dumps(validated, indent=2, ensure_ascii=False)}"
            ),
        }
    ]

    response = completion(
        model=model_name,
        messages=message,
        api_key=api_key,
        response_format={"type": "json_object"},
        num_retries=3,
    )

    result = json.loads(response.choices[0].message.content)
    domain = result.get("domain")
    confidence = result.get("confidence")
    proof = result.get("proof")

    if domain not in ALLOWED_DOMAINS:
        raise ValueError(f"Invalid domain returned by model: {domain}")
    if not isinstance(confidence, (int, float)) or not (
        0.0 <= float(confidence) <= 1.0
    ):
        raise ValueError(f"Invalid confidence returned by model: {confidence}")
    if not isinstance(proof, str) or not proof.strip():
        raise ValueError("Model output missing 'proof' explanation")

    return {
        "domain": domain,
        "confidence": float(confidence),
        "proof": proof,
    }


if __name__ == "__main__":
    target_dossier = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "VeriClaim_ressources/Project_data/testing_dossiers/phase_1/healthy_dossiers/clean_collision_healthy"
    )
    try:
        output = classify_claim(target_dossier)
        print(f"Configured model: {model_name}")
        print(f"Response: {json.dumps(output, indent=2, ensure_ascii=False)}")
    except BaseException as e:
        print(f"Error: {type(e).__name__}\n details: {e}")
