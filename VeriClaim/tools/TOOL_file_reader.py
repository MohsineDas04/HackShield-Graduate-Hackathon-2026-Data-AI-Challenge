import json
import os
from pathlib import Path
from typing import Any
from VeriClaim.models.MODEL_claim import Attachment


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
