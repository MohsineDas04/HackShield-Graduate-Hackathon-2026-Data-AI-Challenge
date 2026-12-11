import json
from pathlib import Path
from VeriClaim.middleware.MID_evidence_builder import (
    build_document_evidence,
    detect_exclusion_keywords,
    get_document_attachments,
)
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_evidence_store import EvidenceItem
from VeriClaim.models.MODEL_specialist import DocumentAnalysis
from VeriClaim.tools.TOOL_file_reader import read_document_content
from VeriClaim.tools.TOOL_llm import call_llm_json

DOC_TYPES = ("repair_quote", "invoice", "police_report", "other")

EXPECTED_DOC_SCHEMA = {
    "doc_type": "repair_quote | invoice | police_report | other",
    "quote_date": "YYYY-MM-DD | null",
    "issuer": "str | null",
    "damaged_zones": ["str"],
    "parts_and_operations": ["str"],
    "amount_eur": "0.0 | null",
    "exclusion_keywords_found": ["str"],
    "confidence": "0.0 to 1.0",
    "proof": "str quoting the key lines/totals extracted from the document",
}


def analyze_single_document(doc_path: str | Path) -> DocumentAnalysis:
    """Extract structured facts from a .pdf (pypdf or scanned-PNG fallback) or .txt document."""
    mode, payload = read_document_content(doc_path)

    instructions = (
        "Parse and normalize structured facts from this insurance claim document.\n"
        f"- Classify doc_type from {list(DOC_TYPES)}.\n"
        "- Extract quote_date in YYYY-MM-DD format (or null if missing).\n"
        "- Extract issuer (garage, hospital, or police authority name).\n"
        "- List damaged_zones and parts_and_operations.\n"
        "- Extract amount_eur as a float (or null for reports without prices). "
        "If HT, TVA, and TTC totals are present, ALWAYS extract the final TTC / Net a payer total.\n"
        "- List any explicit exclusion keywords found (e.g., 'mechanical failure', "
        "'panne mécanique', 'usure', 'wear and tear').\n"
        f"Return ONLY a JSON object matching these exact keys:\n"
        f"{json.dumps(EXPECTED_DOC_SCHEMA, indent=2)}"
    )

    if mode == "text":
        assert isinstance(payload, str)
        analysis = call_llm_json(
            f"{instructions}\n\nDocument text:\n{payload}",
            response_model=DocumentAnalysis,
        )
        deterministic_hits = detect_exclusion_keywords(payload)
        if deterministic_hits:
            merged = list(dict.fromkeys([*analysis.exclusion_keywords_found, *deterministic_hits]))
            analysis = analysis.model_copy(update={"exclusion_keywords_found": merged})
        return analysis

    assert isinstance(payload, list)
    content = [{"type": "text", "text": instructions}]
    for uri in payload:
        content.append({"type": "image_url", "image_url": {"url": uri}})
    return call_llm_json(content, response_model=DocumentAnalysis)


def run_document_analysis(
    claim: Claim, attachment_paths: list[str | Path]
) -> list[EvidenceItem]:
    """Analyze every PDF/TXT document in claim.attachments and map to ev-doc-* items."""
    doc_items = get_document_attachments(claim, attachment_paths)
    if not doc_items:
        return []

    evidences: list[EvidenceItem] = []
    for index, (source_file, resolved_path) in enumerate(doc_items, start=1):
        analysis = analyze_single_document(resolved_path)
        evidences.append(build_document_evidence(index, source_file, analysis))

    return evidences
