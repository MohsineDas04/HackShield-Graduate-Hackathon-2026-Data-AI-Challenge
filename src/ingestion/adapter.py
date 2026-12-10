import json
from pathlib import Path


FRENCH_TO_CANONICAL = {
    # Core Hackathon Perils
    "dommages collision": "collision_damage",
    "bris de glace": "glass_breakage",
    "vol": "theft",
    "responsabilité civile": "third_party_liability",
    "incendie": "fire",
    
    # Day 2 / Day 3 Exclusions & Perturbations
    "panne mécanique": "mechanical_failure",
    "vandalisme": "vandalism",
    "catastrophes naturelles": "natural_disaster",
    "grêle": "hail",
    "dégâts des eaux": "water_damage",

    # Defensive Identity Mappings (if the input is already in English)
    "collision damage": "collision_damage",
    "glass breakage": "glass_breakage",
    "third party liability": "third_party_liability",
    "mechanical failure": "mechanical_failure"
}


def normalize_peril(raw_peril: str) -> str:
    """
    Converts French and raw English claim terms to canonical keys.
    Uses .lower() and .strip() to handle messy user inputs.
    """
    cleaned_peril = raw_peril.lower().strip()
    # Replace internal hyphens/underscores with spaces for matching English strings
    cleaned_peril = cleaned_peril.replace("_", " ").replace("-", " ")
    return FRENCH_TO_CANONICAL.get(cleaned_peril, "unknown_peril")


def load_raw_dossier(claim_file_path: Path, policies_file_path: Path = None) -> dict:
    """
    Normalizes the nested/relational JSONs into a single flat dictionary 
    ready for the Specialist Extractors.
    """
    with open(claim_file_path, "r", encoding="utf-8") as f:
        claim_data = json.load(f)

    # 1. Handle CLM-SYN-* relational policy structure
    if "policy_id" in claim_data and policies_file_path:
        with open(policies_file_path, "r", encoding="utf-8") as f:
            policies = json.load(f)
            # Inject the matched policy directly into the claim payload
            claim_data["policy"] = policies.get(claim_data["policy_id"])

    # 2. Normalize attachments to a flat list of string paths
    if "attachments" in claim_data:
        normalized_attachments = []
        for att in claim_data["attachments"]:
            # If it's a typed object like {"type": "repair_estimate", "path": "..."}
            if isinstance(att, dict):
                path = att.get("path") or att.get("file_path")
                if path:
                    normalized_attachments.append(path)
            # If it's already a string path like "path/to/file.pdf"
            elif isinstance(att, str):
                normalized_attachments.append(att)
        
        claim_data["attachments"] = normalized_attachments

    return claim_data