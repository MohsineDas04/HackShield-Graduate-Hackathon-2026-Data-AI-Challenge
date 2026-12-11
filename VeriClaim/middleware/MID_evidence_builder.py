from pathlib import Path
from VeriClaim.models.MODEL_claim import Attachment, Claim
from VeriClaim.models.MODEL_evidence_store import EvidenceItem
from VeriClaim.models.MODEL_specialist import (
    AudioAnalysis,
    AudioCrossCheck,
    AudioExtraction,
    AudioMismatchType,
    DocumentAnalysis,
    ImageAnalysis,
)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".svg"}
DOCUMENT_EXTENSIONS = {".pdf", ".txt"}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".ogg"}

EXCLUSION_PATTERNS = (
    "mechanical failure",
    "panne mecanique",
    "panne mécanique",
    "wear and tear",
    "usure",
    "normal wear",
)

ZONE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "front_bumper": (
        "front_bumper", "front bumper", "front end", "front-end", "headlight", "grille",
        "pare-chocs avant", "phare", "calandre", "avant",
    ),
    "rear_bumper": (
        "rear_bumper", "rear bumper", "rear end", "rear-end", "trunk", "tail light",
        "taillight", "quarter panel", "rear", "arriere", "arrière", "coffre", "feu arriere",
    ),
    "left_side": (
        "left_side", "left side", "left door", "left fender", "front-left", "front left",
        "rear-left", "left", "gauche", "a-pillar", "portiere gauche",
    ),
    "right_side": (
        "right_side", "right side", "right door", "right fender", "front-right", "front right",
        "rear-right", "right", "droite", "droit", "retroviseur", "rétroviseur", "mirror", "passager",
    ),
    "windshield": ("windshield", "windscreen", "glass", "sunroof", "pare-brise", "vitre"),
    "hood": ("hood", "bonnet", "capot", "engine bay", "engine"),
    "roof": ("roof", "toit", "pillar"),
    "underbody_mechanical": ("underbody_mechanical", "wheel", "tire", "suspension", "rim", "roue", "pneu"),
}


def get_image_attachments(
    claim: Claim, attachment_paths: list[str | Path]
) -> list[tuple[str, Path]]:
    """Return (source_file, resolved_path) pairs for all image files declared in claim attachments."""
    if len(claim.attachments) != len(attachment_paths):
        raise ValueError("invalid_input: claim.attachments and attachment_paths length mismatch")

    images: list[tuple[str, Path]] = []
    for item, resolved in zip(claim.attachments, attachment_paths):
        source_file = item.path if isinstance(item, Attachment) else item
        path = Path(resolved)
        is_image_type = isinstance(item, Attachment) and item.type == "image"
        is_image_ext = path.suffix.lower() in IMAGE_EXTENSIONS

        if is_image_type or is_image_ext:
            images.append((source_file, path))

    return images


def get_document_attachments(
    claim: Claim, attachment_paths: list[str | Path]
) -> list[tuple[str, Path]]:
    """Return (source_file, resolved_path) pairs for all PDF/text documents in claim attachments."""
    if len(claim.attachments) != len(attachment_paths):
        raise ValueError("invalid_input: claim.attachments and attachment_paths length mismatch")

    docs: list[tuple[str, Path]] = []
    for item, resolved in zip(claim.attachments, attachment_paths):
        source_file = item.path if isinstance(item, Attachment) else item
        path = Path(resolved)
        is_doc_type = isinstance(item, Attachment) and item.type in {"pdf", "document", "text"}
        is_doc_ext = path.suffix.lower() in DOCUMENT_EXTENSIONS

        if is_doc_type or is_doc_ext:
            docs.append((source_file, path))

    return docs


def get_audio_attachments(
    claim: Claim, attachment_paths: list[str | Path]
) -> list[tuple[str, Path]]:
    """Return (source_file, resolved_path) pairs for all audio files in claim attachments."""
    if len(claim.attachments) != len(attachment_paths):
        raise ValueError("invalid_input: claim.attachments and attachment_paths length mismatch")

    audios: list[tuple[str, Path]] = []
    for item, resolved in zip(claim.attachments, attachment_paths):
        source_file = item.path if isinstance(item, Attachment) else item
        path = Path(resolved)
        is_audio_type = isinstance(item, Attachment) and item.type == "audio"
        is_audio_ext = path.suffix.lower() in AUDIO_EXTENSIONS

        if is_audio_type or is_audio_ext:
            audios.append((source_file, path))

    return audios


def detect_exclusion_keywords(raw_text: str) -> list[str]:
    """Deterministically detect explicit policy exclusion keywords in document text."""
    lowered = raw_text.lower()
    return [kw for kw in EXCLUSION_PATTERNS if kw in lowered]


def _normalize_zones(raw_zones: list[str]) -> set[str]:
    """Map free-text English/French vehicle zone names into canonical zone tags."""
    canonical: set[str] = set()
    for text in raw_zones:
        low = text.lower()
        for zone_key, keywords in ZONE_KEYWORDS.items():
            if any(kw in low for kw in keywords):
                canonical.add(zone_key)
    return canonical


def _infer_direction(text: str) -> str | None:
    """Extract primary impact/damage category from a narrative description."""
    low = text.lower()
    if any(w in low for w in ("hail", "storm", "grêle", "grele")):
        return "storm_hail"
    if any(w in low for w in ("mechanical", "engine failure", "wear and tear", "panne", "usure")):
        return "mechanical"
    if any(w in low for w in ("rear", "trunk", "backed into", "arriere", "arrière", "coffre")):
        return "rear"
    if any(w in low for w in ("left", "gauche")) and not any(w in low for w in ("right", "droite")):
        return "left"
    if any(w in low for w in ("right", "droite", "droit")) and not any(w in low for w in ("left", "gauche")):
        return "right"
    if any(w in low for w in ("front", "head-on", "avant")):
        return "front"
    return None


def cross_check_audio_claims(
    extraction: AudioExtraction,
    claim: Claim,
    image_evidences: list[EvidenceItem],
    doc_evidences: list[EvidenceItem],
) -> tuple[AudioCrossCheck, str]:
    """Compare extracted audio claims in Python against form, PDF, and image evidences."""
    mismatches: list[AudioMismatchType] = []
    details_parts: list[str] = []

    # 1. Date check: spoken date vs claim.incident.date and <= doc quote_date
    if extraction.spoken_incident_date is not None:
        if extraction.spoken_incident_date != claim.incident.date:
            mismatches.append("date_mismatch")
            details_parts.append(
                f"Date mismatch: audio states {extraction.spoken_incident_date.isoformat()}, "
                f"while claim form states {claim.incident.date.isoformat()}."
            )
        for doc in doc_evidences:
            q_date = doc.attributes.get("quote_date")
            if q_date and extraction.spoken_incident_date.isoformat() > str(q_date):
                if "date_mismatch" not in mismatches:
                    mismatches.append("date_mismatch")
                details_parts.append(
                    f"Date order mismatch: spoken incident {extraction.spoken_incident_date.isoformat()} "
                    f"is after {doc.evidence_id} quote_date {q_date}."
                )
        if "date_mismatch" not in mismatches:
            details_parts.append(
                f"Date aligned: audio date {extraction.spoken_incident_date.isoformat()} matches form."
            )

    # 2. Zone check: spoken zones vs ev-image-* and ev-doc-*
    spoken_canon = _normalize_zones(extraction.spoken_zones)
    image_zones_raw = [
        str(ev.attributes.get("zone"))
        for ev in image_evidences
        if ev.attributes.get("visible_damage") and ev.attributes.get("zone") not in (None, "none")
    ]
    image_canon = _normalize_zones(image_zones_raw)
    doc_zones_raw = [
        z for doc in doc_evidences for z in (doc.attributes.get("damaged_zones") or [])
    ]
    doc_canon = _normalize_zones(doc_zones_raw)

    zone_conflict = False
    if spoken_canon:
        if image_evidences and not image_canon:
            zone_conflict = True
            details_parts.append(
                f"Zone mismatch: audio claims {extraction.spoken_zones}, "
                "but images show no visible damage."
            )
        elif image_canon and not (spoken_canon & image_canon):
            zone_conflict = True
            details_parts.append(
                f"Zone mismatch: audio mentions {sorted(spoken_canon)}, "
                f"while images show {sorted(image_canon)}."
            )
        if doc_canon and not (spoken_canon & doc_canon):
            zone_conflict = True
            details_parts.append(
                f"Zone mismatch: audio mentions {sorted(spoken_canon)}, "
                f"while documents list {sorted(doc_canon)}."
            )
    if zone_conflict:
        mismatches.append("zone_mismatch")
    elif spoken_canon:
        details_parts.append(f"Zones aligned across audio and evidence ({sorted(spoken_canon)}).")

    # 3. Cause check: spoken narrative vs incident.description and physical impact zone
    spoken_dir = _infer_direction(f"{extraction.spoken_cause} {' '.join(extraction.spoken_zones)}")
    form_dir = _infer_direction(claim.incident.description)
    cause_conflict = False

    if spoken_dir and form_dir and spoken_dir != form_dir:
        cause_conflict = True
        details_parts.append(
            f"Cause/direction mismatch: audio narrative indicates '{spoken_dir}', "
            f"while form indicates '{form_dir}'."
        )
    elif spoken_dir == "rear" and image_canon and "rear_bumper" not in image_canon:
        cause_conflict = True
        details_parts.append(
            f"Cause mismatch: audio describes rear impact, while images show {sorted(image_canon)}."
        )
    elif spoken_dir == "front" and image_canon and not (image_canon & {"front_bumper", "hood", "windshield"}):
        cause_conflict = True
        details_parts.append(
            f"Cause mismatch: audio describes front impact, while images show {sorted(image_canon)}."
        )

    if cause_conflict:
        mismatches.append("cause_mismatch")
    else:
        details_parts.append("Cause narrative aligns with form description and visual impact.")

    # 4. Amount check: spoken cost vs ev-doc-* amount_eur and ev-image-* estimated_cost_eur
    if extraction.spoken_amount_eur is not None:
        spoken_amt = extraction.spoken_amount_eur
        amount_conflict = False

        doc_amounts = [
            float(doc.attributes["amount_eur"])
            for doc in doc_evidences
            if doc.attributes.get("amount_eur") is not None
        ]
        for doc_amt in doc_amounts:
            tolerance = max(200.0, 0.25 * doc_amt)
            if abs(spoken_amt - doc_amt) > tolerance:
                amount_conflict = True
                details_parts.append(
                    f"Amount mismatch: audio states {spoken_amt:.2f} EUR, "
                    f"while document quote states {doc_amt:.2f} EUR."
                )

        if not doc_amounts and image_evidences:
            img_total = sum(
                float(ev.attributes.get("estimated_cost_eur") or 0.0) for ev in image_evidences
            )
            if img_total == 0.0 and spoken_amt > 0.0:
                amount_conflict = True
                details_parts.append(
                    f"Amount mismatch: audio states {spoken_amt:.2f} EUR, "
                    "but images show 0.00 EUR visible damage."
                )
            elif img_total > 0.0 and (
                max(spoken_amt, img_total) / min(spoken_amt, img_total) > 3.5
                and abs(spoken_amt - img_total) > 1500.0
            ):
                amount_conflict = True
                details_parts.append(
                    f"Amount mismatch: audio states {spoken_amt:.2f} EUR vs visual estimate {img_total:.2f} EUR."
                )

        if amount_conflict:
            mismatches.append("amount_mismatch")
        else:
            details_parts.append(f"Amount aligned: audio states {spoken_amt:.2f} EUR.")

    consistent = len(mismatches) == 0
    details = " ".join(details_parts) if details_parts else "Audio statement reviewed against dossier."
    excerpt = extraction.transcript[:160].strip()
    if consistent:
        proof = f'Audio consistent ("{excerpt}"): {details}'
    else:
        proof = f'Audio contradictions {mismatches} ("{excerpt}"): {details}'

    return AudioCrossCheck(consistent=consistent, mismatches=mismatches, details=details), proof


def build_image_evidence(
    index: int, source_file: str, analysis: ImageAnalysis
) -> EvidenceItem:
    """Map an ImageAnalysis result into a validated EvidenceStore item."""
    return EvidenceItem(
        evidence_id=f"ev-image-{index}",
        source_type="image",
        source_ref=source_file,
        claim=analysis.proof,
        confidence=analysis.confidence,
        attributes={
            "zone": analysis.zone,
            "severity": analysis.severity,
            "estimated_cost_eur": analysis.estimated_cost_eur,
            "visible_damage": analysis.visible_damage,
            "image_quality": analysis.image_quality,
        },
    )


def build_document_evidence(
    index: int, source_file: str, analysis: DocumentAnalysis
) -> EvidenceItem:
    """Map a DocumentAnalysis result into a validated EvidenceStore item."""
    return EvidenceItem(
        evidence_id=f"ev-doc-{index}",
        source_type="pdf",
        source_ref=source_file,
        claim=analysis.proof,
        confidence=analysis.confidence,
        attributes={
            "doc_type": analysis.doc_type,
            "quote_date": analysis.quote_date.isoformat() if analysis.quote_date else None,
            "damaged_zones": analysis.damaged_zones,
            "amount_eur": analysis.amount_eur,
            "exclusion_keywords_found": analysis.exclusion_keywords_found,
        },
    )


def build_audio_evidence(
    index: int, source_file: str, analysis: AudioAnalysis
) -> EvidenceItem:
    """Map an AudioAnalysis result into a validated EvidenceStore item."""
    return EvidenceItem(
        evidence_id=f"ev-audio-{index}",
        source_type="audio",
        source_ref=source_file,
        claim=analysis.proof,
        confidence=analysis.confidence,
        attributes={
            "transcript": analysis.transcript,
            "spoken_incident_date": (
                analysis.spoken_incident_date.isoformat()
                if analysis.spoken_incident_date
                else None
            ),
            "spoken_zones": analysis.spoken_zones,
            "spoken_cause": analysis.spoken_cause,
            "spoken_amount_eur": analysis.spoken_amount_eur,
            "audio_quality": analysis.audio_quality,
            "cross_check": analysis.cross_check.model_dump(mode="json"),
        },
    )
