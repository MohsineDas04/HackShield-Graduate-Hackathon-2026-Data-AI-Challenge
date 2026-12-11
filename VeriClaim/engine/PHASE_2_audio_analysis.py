import json
from pathlib import Path
from VeriClaim.middleware.MID_evidence_builder import (
    build_audio_evidence,
    cross_check_audio_claims,
    get_audio_attachments,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_evidence_store import EvidenceItem
from VeriClaim.models.MODEL_specialist import AudioAnalysis, AudioExtraction
from VeriClaim.tools.TOOL_file_reader import encode_audio_input
from VeriClaim.tools.TOOL_llm import call_llm_json

AUDIO_QUALITIES = ("clear", "noisy_or_unclear", "hesitant_or_inconsistent")

EXPECTED_EXTRACTION_SCHEMA = {
    "transcript": "str[verbatim transcription in original spoken language (French or English)]",
    "spoken_incident_date": "YYYY-MM-DD | null",
    "spoken_zones": ["str"],
    "spoken_cause": "str[cause and circumstances described by the speaker]",
    "spoken_amount_eur": "0.0 | null",
    "audio_quality": "clear | noisy_or_unclear | hesitant_or_inconsistent",
    "confidence": "0.0 to 1.0",
}


def extract_audio_claims(
    audio_path: str | Path, reference_year: int | None = None
) -> AudioExtraction:
    """Step 1: Transcribe claimant audio verbatim and extract structured spoken claims."""
    b64_data, audio_format = encode_audio_input(audio_path)
    year_hint = (
        f"If the speaker states a month and day without a year, assume year {reference_year}.\n"
        if reference_year
        else ""
    )
    prompt = (
        "Transcribe this claimant audio declaration verbatim (supporting French and English) "
        "and extract only the factual claims spoken in the recording.\n"
        f"{year_hint}"
        f"- Assess audio_quality from {list(AUDIO_QUALITIES)}.\n"
        "- Extract spoken_incident_date as YYYY-MM-DD (or null if not mentioned).\n"
        "- Extract spoken_zones (damaged parts/zones mentioned), spoken_cause, and spoken_amount_eur (or null).\n"
        f"Return ONLY a JSON object matching these exact keys:\n"
        f"{json.dumps(EXPECTED_EXTRACTION_SCHEMA, indent=2)}"
    )
    content = [
        {"type": "text", "text": prompt},
        {"type": "input_audio", "input_audio": {"data": b64_data, "format": audio_format}},
    ]
    return call_llm_json(content, response_model=AudioExtraction)


def analyze_single_audio(
    audio_path: str | Path,
    claim: Claim,
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
) -> AudioAnalysis:
    """Run Step 1 extraction then Step 2 Python cross-checking on a claimant audio file."""
    extraction = extract_audio_claims(audio_path, reference_year=claim.incident.date.year)
    cross_check, proof = cross_check_audio_claims(
        extraction, claim, image_evidences, doc_evidences
    )
    return AudioAnalysis(
        transcript=extraction.transcript,
        spoken_incident_date=extraction.spoken_incident_date,
        spoken_zones=extraction.spoken_zones,
        spoken_cause=extraction.spoken_cause,
        spoken_amount_eur=extraction.spoken_amount_eur,
        audio_quality=extraction.audio_quality,
        cross_check=cross_check,
        confidence=extraction.confidence,
        proof=proof,
    )


def run_audio_analysis(
    claim: Claim,
    attachment_paths: list[str | Path],
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
) -> list[EvidenceItem]:
    """Analyze every audio file in claim.attachments and map to ev-audio-* items."""
    audio_items = get_audio_attachments(claim, attachment_paths)
    if not audio_items:
        return []

    evidences: list[EvidenceItem] = []
    for index, (source_file, resolved_path) in enumerate(audio_items, start=1):
        analysis = analyze_single_audio(
            resolved_path, claim, image_evidences, doc_evidences
        )
        evidences.append(build_audio_evidence(index, source_file, analysis))

    return evidences
