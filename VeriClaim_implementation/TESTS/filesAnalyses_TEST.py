import base64
import json
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from litellm import completion

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from VeriClaim.middleware.MID_dossier_validator import validate_and_load_dossier
from VeriClaim.models.MODEL_claim import Attachment

load_dotenv()
api_key = os.environ.get("LLM_API_KEY")
model_name = os.environ.get("LLM_MODEL") or "gemini/gemini-4-hydrogen"

MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".mp3": "audio/mp3",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO_EXTS = {".mp3", ".wav", ".ogg"}
TEXT_EXTS = {".txt", ".md", ".svg"}

EXPECTED_IMAGE_SCHEMA = {
    "damage_type": "string[type of damage, or 'none' if undamaged]",
    "zone": "string[affected vehicle zone(s), or 'none' if undamaged]",
    "severity": "string[very low | low | moderate | moderately high | high | very high | extreme]",
    "estimated_cost_eur": "float[rough repair estimate in EUR, 0.0 if no damage]",
    "details": "string[objective visual description of what is visible]",
}

EXPECTED_DOC_SCHEMA = {
    "document_type": "string[repair_estimate | police_report | other]",
    "reference": "string | null",
    "issue_date": "string[YYYY-MM-DD] | null",
    "claim_reference": "string | null",
    "vehicle": "string | null",
    "damaged_zone": "string | null",
    "total_amount_eur": "float | null[always extract final TTC / Net a payer total, NOT HT]",
    "currency": "string[default EUR]",
    "summary": "string[key factual findings across all pages]",
}

EXPECTED_AUDIO_SCHEMA = {
    "transcript": "string[accurate transcription of the spoken statement]",
    "language": "string[e.g. en | fr]",
    "claimed_date": "string[YYYY-MM-DD] | null",
    "claimed_zone": "string | null",
    "claimed_amount_eur": "float | null",
    "summary": "string[key factual claims in the audio]",
    "consistent_with_dossier": "boolean[true if audio matches form, images, and docs; false otherwise]",
    "contradictions": "list[string][specific contradictions found, or empty list]",
}


def encode_file(file_path: Path) -> str:
    return base64.b64encode(file_path.read_bytes()).decode("utf-8")


def _ask_json(content: list[dict]) -> dict:
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set. Check your .env file.")
    response = completion(
        model=model_name,
        messages=[{"role": "user", "content": content}],
        api_key=api_key,
        response_format={"type": "json_object"},
        num_retries=3,
    )
    return json.loads(response.choices[0].message.content)


def analyze_image(image_path: Path) -> dict:
    mime = MIME_TYPES[image_path.suffix.lower()]
    b64 = encode_file(image_path)
    prompt = (
        "Analyze this vehicle image thoughtfully and objectively.\n"
        "Report ONLY damage actually visible in the photo. "
        "If no damage is visible, set damage_type='none', zone='none', "
        "severity='very low', and estimated_cost_eur=0.0.\n"
        f"Return ONLY a JSON object with these exact keys:\n"
        f"{json.dumps(EXPECTED_IMAGE_SCHEMA, indent=2)}"
    )
    result = _ask_json([
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
    ])
    result["file"] = image_path.name
    return result


def analyze_document(doc_path: Path) -> dict:
    ext = doc_path.suffix.lower()
    prompt = (
        "Extract structured facts from this insurance claim document.\n"
        "Read ALL pages carefully. If the document shows HT, TVA, and TTC totals, "
        "ALWAYS extract the final TTC / Net a payer amount into total_amount_eur.\n"
        f"Return ONLY a JSON object with these exact keys:\n"
        f"{json.dumps(EXPECTED_DOC_SCHEMA, indent=2)}"
    )
    if ext in TEXT_EXTS:
        text = doc_path.read_text(encoding="utf-8")
        content = [{"type": "text", "text": f"{prompt}\n\nDocument text:\n{text}"}]
    else:
        mime = MIME_TYPES.get(ext, "application/pdf")
        b64 = encode_file(doc_path)
        content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]

    result = _ask_json(content)
    result["file"] = doc_path.name
    return result


def analyze_audio(audio_path: Path, dossier_context: dict) -> dict:
    mime = MIME_TYPES[audio_path.suffix.lower()]
    b64 = encode_file(audio_path)
    prompt = (
        "Transcribe this claimant audio statement, extract its factual claims, "
        "and cross-check it against the form, image analyses, and document analyses below.\n"
        "Flag any contradictions in date, location, damaged zone, or amount.\n"
        f"Return ONLY a JSON object with these exact keys:\n"
        f"{json.dumps(EXPECTED_AUDIO_SCHEMA, indent=2)}\n\n"
        f"Dossier context:\n{json.dumps(dossier_context, indent=2, ensure_ascii=False)}"
    )
    result = _ask_json([
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
    ])
    result["file"] = audio_path.name
    return result


def analyze_dossier(dossier_path: str) -> dict:
    dossier = validate_and_load_dossier(dossier_path)
    claim = dossier["claim"]
    attachments = claim.attachments
    paths = dossier["attachment_paths"]

    image_results: list[dict] = []
    doc_results: list[dict] = []
    audio_paths: list[Path] = []

    for item, path in zip(attachments, paths):
        att_type = item.type if isinstance(item, Attachment) else ""
        ext = path.suffix.lower()

        if att_type == "image" or ext in IMAGE_EXTS:
            image_results.append(analyze_image(path))
        elif att_type == "audio" or ext in AUDIO_EXTS:
            audio_paths.append(path)
        else:
            doc_results.append(analyze_document(path))

    context = {
        "claim_form": claim.model_dump(mode="json"),
        "image_analyses": image_results,
        "document_analyses": doc_results,
    }
    audio_results = [analyze_audio(p, context) for p in audio_paths]

    return {
        "claim_id": claim.claim_id,
        "images": image_results,
        "documents": doc_results,
        "audio": audio_results,
    }


if __name__ == "__main__":
    if "--all" in sys.argv:
        p2_dir = ROOT_DIR / "VeriClaim_ressources/Project_data/testing_dossiers/phase_2"
        all_out = {}
        for d in sorted(p2_dir.iterdir()):
            if d.is_dir():
                res = analyze_dossier(str(d))
                all_out[d.name] = res
                imgs = [(i["file"], i["severity"], i["zone"]) for i in res["images"]]
                docs = [(doc["file"], doc.get("total_amount_eur")) for doc in res["documents"]]
                auds = [(a["file"], a["consistent_with_dossier"]) for a in res["audio"]]
                print(f"OK {d.name} ({res['claim_id']}) | imgs={imgs} | docs={docs} | audio={auds}")
    else:
        target = (
            sys.argv[1]
            if len(sys.argv) > 1
            else "VeriClaim_ressources/Project_data/testing_dossiers/phase_2/01_clean_rear_bumper_moderate"
        )
        output = analyze_dossier(target)
        print(f"Configured model: {model_name}")
        print(json.dumps(output, indent=2, ensure_ascii=False))
