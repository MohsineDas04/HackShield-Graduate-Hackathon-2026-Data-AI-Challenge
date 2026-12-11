import base64
import io
import json
import os
from pathlib import Path
from typing import Any
import pypdf
import pypdfium2
import resvg_py
from VeriClaim.models.MODEL_claim import Attachment

IMAGE_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

AUDIO_FORMATS = {
    ".wav": "wav",
    ".mp3": "mp3",
    ".m4a": "m4a",
    ".ogg": "ogg",
}


def resolve_dossier_paths(input_path: str | Path) -> tuple[Path, Path]:
    """Resolve either a dossier directory or a claim JSON file into (dossier_dir, claim_file)."""
    if not input_path or not str(input_path).strip():
        raise ValueError("invalid_input: input path must not be empty")

    target = Path(input_path)
    if not target.exists():
        raise FileNotFoundError(f"invalid_input: path not found '{target}'")

    if target.is_dir():
        dossier_dir = target
        claim_file = dossier_dir / "claim.json"
    elif target.is_file():
        if target.suffix.lower() != ".json":
            raise ValueError(f"invalid_input: expected a .json file, got '{target}'")
        dossier_dir = target.parent
        claim_file = target
    else:
        raise ValueError(f"invalid_input: unsupported path '{target}'")

    read_readable_file(claim_file)
    return dossier_dir, claim_file


def read_readable_file(file_path: str | Path) -> Path:
    """Verify a file exists, is a regular non-empty file, and can be read."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"invalid_input: missing file '{path}'")
    if not path.is_file():
        raise ValueError(f"invalid_input: '{path}' is not a regular file")
    if not os.access(path, os.R_OK):
        raise PermissionError(f"invalid_input: file is not readable '{path}'")
    if path.stat().st_size == 0:
        raise ValueError(f"invalid_input: file is empty '{path}'")

    try:
        with path.open("rb") as f:
            f.read(1)
    except OSError as e:
        raise PermissionError(f"invalid_input: cannot read file '{path}': {e}") from e

    return path


def read_text_file(file_path: str | Path) -> str:
    """Read a UTF-8 text file safely after checking readability."""
    path = read_readable_file(file_path)
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(f"invalid_input: file '{path}' is not valid UTF-8: {e}") from e

    if not content.strip():
        raise ValueError(f"invalid_input: text file '{path}' is blank")
    return content


def read_json_file(file_path: str | Path) -> Any:
    """Read and parse a JSON file safely."""
    content = read_text_file(file_path)
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid_input: invalid JSON in '{file_path}': {e}") from e


def verify_attachments(
    dossier_dir: Path, attachments: list[Attachment | str]
) -> list[Path]:
    """Check that every declared attachment exists, is non-empty, and is readable."""
    verified_paths: list[Path] = []
    for item in attachments:
        raw_path = item.path if isinstance(item, Attachment) else item
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise ValueError("invalid_input: attachment path must not be empty")

        resolved = (dossier_dir / raw_path).resolve()
        verified_paths.append(read_readable_file(resolved))

    return verified_paths


def encode_image_data_uri(image_path: str | Path) -> str:
    """Validate an image (.jpg, .jpeg, .png, .svg) and return a base64 data URI.

    SVG files are rasterized to PNG in memory before base64 encoding.
    """
    path = read_readable_file(image_path)
    ext = path.suffix.lower()

    if ext == ".svg":
        svg_text = read_text_file(path)
        try:
            raw_bytes = resvg_py.svg_to_bytes(svg_text)
        except Exception as e:
            raise ValueError(f"low_quality: failed to rasterize SVG '{path}': {e}") from e
        mime = "image/png"
    elif ext in IMAGE_MIME_TYPES:
        raw_bytes = path.read_bytes()
        mime = IMAGE_MIME_TYPES[ext]
    else:
        raise ValueError(f"invalid_input: unsupported image extension '{ext}' for '{path}'")

    b64 = base64.b64encode(raw_bytes).decode("utf-8")
    return f"data:{mime};base64,{b64}"


def extract_pdf_text(pdf_path: str | Path) -> str:
    """Extract raw text deterministically from all pages of a PDF using pypdf."""
    path = read_readable_file(pdf_path)
    try:
        reader = pypdf.PdfReader(str(path))
        pages_text = [(page.extract_text() or "").strip() for page in reader.pages]
    except Exception as e:
        raise ValueError(f"low_quality: failed to read PDF '{path}': {e}") from e

    return "\n\n".join(text for text in pages_text if text).strip()


def render_pdf_pages_as_png_uris(
    pdf_path: str | Path, max_pages: int = 5
) -> list[str]:
    """Render PDF pages into in-memory PNG base64 data URIs (scanned PDF fallback)."""
    path = read_readable_file(pdf_path)
    try:
        doc = pypdfium2.PdfDocument(str(path))
        uris: list[str] = []
        for idx in range(min(len(doc), max_pages)):
            bitmap = doc[idx].render(scale=2)
            buf = io.BytesIO()
            bitmap.to_pil().save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
            uris.append(f"data:image/png;base64,{b64}")
    except Exception as e:
        raise ValueError(f"low_quality: failed to render PDF '{path}': {e}") from e

    if not uris:
        raise ValueError(f"low_quality: PDF '{path}' contains zero renderable pages")
    return uris


def read_document_content(doc_path: str | Path) -> tuple[str, str | list[str]]:
    """Read a .txt or .pdf document, returning ('text', str) or ('images', list[data_uri])."""
    path = read_readable_file(doc_path)
    ext = path.suffix.lower()

    if ext == ".txt":
        return "text", read_text_file(path)

    if ext == ".pdf":
        text = extract_pdf_text(path)
        if text:
            return "text", text
        return "images", render_pdf_pages_as_png_uris(path)

    raise ValueError(f"invalid_input: unsupported document extension '{ext}' for '{path}'")


def encode_audio_input(audio_path: str | Path) -> tuple[str, str]:
    """Validate an audio file (.wav, .mp3, .m4a, .ogg) and return (base64_data, format)."""
    path = read_readable_file(audio_path)
    ext = path.suffix.lower()
    if ext not in AUDIO_FORMATS:
        raise ValueError(f"invalid_input: unsupported audio extension '{ext}' for '{path}'")

    b64 = base64.b64encode(path.read_bytes()).decode("utf-8")
    return b64, AUDIO_FORMATS[ext]


def write_json_file(file_path: str | Path, payload: Any) -> Path:
    """Write a JSON-serializable payload to disk safely, creating parent directories."""
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def write_text_file(file_path: str | Path, content: str) -> Path:
    """Write a UTF-8 text file safely, creating parent directories."""
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path
