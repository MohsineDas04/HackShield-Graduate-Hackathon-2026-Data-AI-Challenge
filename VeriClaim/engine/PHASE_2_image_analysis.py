import json
from pathlib import Path
from VeriClaim.middleware.MID_evidence_builder import (
    build_image_evidence,
    get_image_attachments,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_evidence_store import EvidenceItem
from VeriClaim.models.MODEL_specialist import ImageAnalysis
from VeriClaim.tools.TOOL_file_reader import encode_image_data_uri
from VeriClaim.tools.TOOL_llm import call_llm_json

IMAGE_ZONES = (
    "front_bumper",
    "rear_bumper",
    "left_side",
    "right_side",
    "windshield",
    "hood",
    "roof",
    "underbody_mechanical",
    "none",
)
IMAGE_SEVERITIES = ("none", "minor", "moderate", "severe")
IMAGE_QUALITIES = ("good", "low_quality", "unrelated_or_stock")

EXPECTED_IMAGE_SCHEMA = {
    "zone": "front_bumper | rear_bumper | left_side | right_side | windshield | hood | roof | underbody_mechanical | none",
    "severity": "none | minor | moderate | severe",
    "estimated_cost_eur": 0.0,
    "visible_damage": True,
    "image_quality": "good | low_quality | unrelated_or_stock",
    "confidence": "0.0 to 1.0",
    "proof": "str explaining visible damage, severity rating, and cost estimate",
}


def analyze_single_image(image_path: str | Path) -> ImageAnalysis:
    """Analyze one vehicle image objectively without access to claim text, amounts, or PDFs."""
    data_uri = encode_image_data_uri(image_path)
    prompt = (
        "Inspect this image objectively as a vehicle damage assessor.\n"
        f"- Identify the primary damaged zone from {list(IMAGE_ZONES)}.\n"
        f"- Classify damage severity from {list(IMAGE_SEVERITIES)}.\n"
        "- Estimate a realistic repair cost in EUR based purely on what is visibly damaged "
        "(0.0 if no visible damage).\n"
        f"- Assess image validity from {list(IMAGE_QUALITIES)}.\n"
        "- If the image shows a non-vehicle (e.g., plumbing, stock photo) or an unrelated scene, "
        "set zone='none', severity='none', visible_damage=false, estimated_cost_eur=0.0, "
        "and image_quality='unrelated_or_stock'.\n"
        "- If the image is a vehicle with no visible damage, set zone='none', "
        "severity='none', visible_damage=false, and estimated_cost_eur=0.0.\n"
        "- If the image is a labeled synthetic vehicle schematic/diagram marking a damaged zone, "
        "extract the indicated zone and severity (or 'none' if it states no damage).\n"
        f"Return ONLY a JSON object matching these exact keys:\n"
        f"{json.dumps(EXPECTED_IMAGE_SCHEMA, indent=2)}"
    )
    content = [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": data_uri}},
    ]
    return call_llm_json(content, response_model=ImageAnalysis)


def run_image_analysis(
    claim: Claim, attachment_paths: list[str | Path]
) -> list[EvidenceItem]:
    """Analyze every image in claim.attachments independently and map to ev-image-* items."""
    image_items = get_image_attachments(claim, attachment_paths)
    evidences: list[EvidenceItem] = []

    for index, (source_file, resolved_path) in enumerate(image_items, start=1):
        analysis = analyze_single_image(resolved_path)
        evidences.append(build_image_evidence(index, source_file, analysis))

    return evidences
