from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path, PurePosixPath
import shutil
import threading
from typing import Any, Callable
import uuid
from VeriClaim.backend.schemas import (
    DossierSampleInfo,
    HumanReviewRequest,
    JobStatusResponse,
    MediaFileRef,
    RunBundleDetail,
    RunBundleSummary,
)
from VeriClaim.engine.ENGINE_runner import run_pipeline
from VeriClaim.tools.TOOL_contract_rag import DEFAULT_CONTRACT_PATH
from VeriClaim.tools.TOOL_file_reader import write_json_file

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "VeriClaim_ressources/Project_data"
EXTENDED_CONTRACT_PATH = DATA_DIR / "testing_dossiers/phase_4/contracts/auto-policy-extended.md"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".svg"}
PDF_EXTS = {".pdf"}
TEXT_EXTS = {".txt"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg"}
JSON_EXTS = {".json"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _classify_kind(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in PDF_EXTS:
        return "pdf"
    if ext in TEXT_EXTS:
        return "text"
    if ext in AUDIO_EXTS:
        return "audio"
    if ext in JSON_EXTS:
        return "json"
    return "other"


def _infer_error_state(exc: BaseException) -> str:
    msg = str(exc)
    for state in (
        "invalid_input",
        "low_quality",
        "extraction_failed",
        "citation_invalid",
        "needs_human_review",
    ):
        if state in msg:
            return state
    if isinstance(exc, (FileNotFoundError, ValueError, PermissionError)):
        return "invalid_input"
    return "extraction_failed"


def _clean_rel_parts(raw_filename: str) -> list[str]:
    norm = raw_filename.replace("\\", "/").lstrip("/")
    parts = [p for p in PurePosixPath(norm).parts if p not in ("", ".", "..")]
    return parts


class BackendJobManager:
    """Thread-safe coordinator for async dossier uploads, polling jobs, sample dossiers, and result bundles."""

    def __init__(
        self,
        results_dir: Path | None = None,
        uploads_dir: Path | None = None,
        pipeline_runner: Callable[..., dict[str, Any]] = run_pipeline,
    ) -> None:
        self.results_dir = (results_dir or (ROOT_DIR / "results")).resolve()
        self.uploads_dir = (uploads_dir or (self.results_dir / "_uploads")).resolve()
        self.index_path = self.results_dir / "_index.json"
        self.pipeline_runner = pipeline_runner
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="vericlaim-job")
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    def _read_index(self) -> dict[str, str]:
        if not self.index_path.exists():
            return {}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _record_claim_source(self, claim_id: str, dossier_dir: Path) -> None:
        with self._lock:
            index = self._read_index()
            index[claim_id] = str(dossier_dir.resolve())
            write_json_file(self.index_path, index)

    def list_dossier_media(
        self, dossier_dir: Path, url_prefix: str
    ) -> list[MediaFileRef]:
        """List readable files inside a dossier directory mapped to API download URLs."""
        if not dossier_dir.exists() or not dossier_dir.is_dir():
            return []
        refs: list[MediaFileRef] = []
        base = dossier_dir.resolve()
        for fpath in sorted(base.rglob("*")):
            if not fpath.is_file() or fpath.name.startswith("."):
                continue
            rel = fpath.relative_to(base).as_posix()
            refs.append(
                MediaFileRef(
                    filename=fpath.name,
                    relative_path=rel,
                    kind=_classify_kind(fpath),
                    url=f"{url_prefix}/{rel}",
                    size_bytes=fpath.stat().st_size,
                )
            )
        return refs

    def resolve_safe_file(self, base_dir: Path, relative_path: str) -> Path:
        """Resolve a requested relative path strictly within base_dir."""
        base = base_dir.resolve()
        candidate = (base / relative_path).resolve()
        if not candidate.is_relative_to(base):
            raise PermissionError("Access denied outside dossier directory")
        if not candidate.exists() or not candidate.is_file():
            raise FileNotFoundError(f"File not found: {relative_path}")
        return candidate

    def resolve_dossier_path(self, raw_path: str) -> Path:
        """Resolve an existing repo dossier path strictly inside workspace or uploads."""
        target = Path(raw_path)
        if not target.is_absolute():
            target = (ROOT_DIR / target).resolve()
        else:
            target = target.resolve()

        allowed_roots = (ROOT_DIR.resolve(), self.uploads_dir.resolve())
        if not any(target.is_relative_to(root) for root in allowed_roots):
            raise PermissionError("Dossier path outside workspace is not allowed")
        if not target.exists():
            raise FileNotFoundError(f"Dossier path not found: {raw_path}")
        return target

    def resolve_contract_path(
        self, dossier_dir: Path, requested: str | None = None
    ) -> Path:
        """Select explicit contract, phase local extended contract, or default contract."""
        if requested:
            contract = Path(requested)
            if not contract.is_absolute():
                contract = (ROOT_DIR / contract).resolve()
            else:
                contract = contract.resolve()
            if not contract.is_relative_to(ROOT_DIR.resolve()) or not contract.is_file():
                raise ValueError(f"invalid_input: contract path invalid '{requested}'")
            return contract

        local_ext = dossier_dir.parent.parent / "contracts/auto-policy-extended.md"
        if local_ext.is_file():
            return local_ext
        if EXTENDED_CONTRACT_PATH.is_file():
            return EXTENDED_CONTRACT_PATH
        return (ROOT_DIR / DEFAULT_CONTRACT_PATH).resolve()

    def save_uploaded_files(self, uploads: list[tuple[str, bytes]]) -> tuple[str, Path]:
        """Persist uploaded folder/files into uploads_dir/<job_id>/ preserving relative layout."""
        if not uploads:
            raise ValueError("invalid_input: no files uploaded")

        job_id = uuid.uuid4().hex[:12]
        job_dir = (self.uploads_dir / job_id).resolve()
        job_dir.mkdir(parents=True, exist_ok=True)

        cleaned: list[tuple[list[str], bytes]] = []
        for raw_name, content in uploads:
            parts = _clean_rel_parts(raw_name or "file")
            if parts:
                cleaned.append((parts, content))

        if not cleaned:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise ValueError("invalid_input: uploaded filenames are invalid")

        # Strip common top-level directory prefix when browsers upload via webkitdirectory
        if all(len(parts) > 1 for parts, _ in cleaned):
            first_segments = {parts[0] for parts, _ in cleaned}
            if len(first_segments) == 1:
                cleaned = [(parts[1:], data) for parts, data in cleaned]

        for parts, data in cleaned:
            dest = (job_dir / Path(*parts)).resolve()
            if not dest.is_relative_to(job_dir):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

        claim_candidates = sorted(job_dir.rglob("claim.json"), key=lambda p: len(p.parts))
        dossier_dir = claim_candidates[0].parent if claim_candidates else job_dir
        return job_id, dossier_dir

    def _run_job_sync(
        self,
        job_id: str,
        target_path: Path,
        dossier_dir: Path,
        contract_path: Path,
    ) -> None:
        def _on_progress(stage: str, pct: int, msg: str) -> None:
            with self._lock:
                job = self._jobs.get(job_id)
                if job is not None:
                    job["current_stage"] = stage
                    job["progress_pct"] = pct
                    job["message"] = msg
                    job["updated_at"] = _now_iso()

        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "running"
            job["current_stage"] = "phase_1"
            job["progress_pct"] = 5
            job["message"] = "Starting VeriClaim pipeline..."
            job["updated_at"] = _now_iso()

        try:
            res = self.pipeline_runner(
                target_path,
                contract_path=contract_path,
                results_dir=self.results_dir,
                progress_callback=_on_progress,
            )
            claim_id = res.get("claim_id")
            if claim_id:
                self._record_claim_source(claim_id, dossier_dir)
            with self._lock:
                job = self._jobs[job_id]
                job["status"] = "completed"
                job["current_stage"] = "completed"
                job["progress_pct"] = 100
                job["claim_id"] = claim_id
                job["message"] = (
                    "Completed with domain mismatch notice."
                    if res.get("phase_1", {}).get("domain_mismatch")
                    else "Claim analysis and arbitration completed."
                )
                job["result"] = res
                job["files"] = [
                    f.model_dump(mode="json")
                    for f in self.list_dossier_media(dossier_dir, f"/api/jobs/{job_id}/files")
                ]
                job["updated_at"] = _now_iso()
        except BaseException as exc:
            err_state = _infer_error_state(exc)
            with self._lock:
                job = self._jobs[job_id]
                job["status"] = "failed"
                job["current_stage"] = "failed"
                job["progress_pct"] = 100
                job["error_state"] = err_state
                job["error_detail"] = str(exc)
                job["message"] = f"Pipeline failed ({err_state})."
                job["updated_at"] = _now_iso()

    def submit_job(
        self,
        target_path: Path,
        contract_path: Path,
        sync: bool = False,
        job_id: str | None = None,
    ) -> JobStatusResponse:
        """Create and run an analysis job synchronously or in background worker pool."""
        jid = job_id or uuid.uuid4().hex[:12]
        dossier_dir = target_path.parent if target_path.is_file() else target_path
        now = _now_iso()
        record = {
            "job_id": jid,
            "status": "queued",
            "current_stage": "queued",
            "progress_pct": 0,
            "message": "Dossier queued for verification.",
            "claim_id": None,
            "dossier_path": str(dossier_dir),
            "error_state": None,
            "error_detail": None,
            "created_at": now,
            "updated_at": now,
            "files": [
                f.model_dump(mode="json")
                for f in self.list_dossier_media(dossier_dir, f"/api/jobs/{jid}/files")
            ],
            "result": None,
        }
        with self._lock:
            self._jobs[jid] = record

        if sync:
            self._run_job_sync(jid, target_path, dossier_dir, contract_path)
        else:
            self._executor.submit(
                self._run_job_sync, jid, target_path, dossier_dir, contract_path
            )

        return self.get_job(jid)

    def get_job(self, job_id: str) -> JobStatusResponse:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise KeyError(job_id)
            return JobStatusResponse.model_validate(record)

    def get_job_dossier_dir(self, job_id: str) -> Path:
        job = self.get_job(job_id)
        return Path(job.dossier_path)

    def list_sample_dossiers(self) -> list[DossierSampleInfo]:
        """Enumerate bundled testing dossiers across Phases 1–4 for 1-click UI execution."""
        items: list[DossierSampleInfo] = []
        testing_root = DATA_DIR / "testing_dossiers"
        if testing_root.exists():
            for claim_file in sorted(testing_root.rglob("claim.json")):
                dossier_dir = claim_file.parent
                rel = dossier_dir.relative_to(testing_root).parts
                phase = rel[0] if len(rel) >= 1 else "unknown"
                category = rel[1] if len(rel) >= 3 else "general"
                claim_id = None
                try:
                    claim_id = json.loads(claim_file.read_text(encoding="utf-8")).get("claim_id")
                except (OSError, json.JSONDecodeError):
                    pass
                files = list(dossier_dir.iterdir())
                items.append(
                    DossierSampleInfo(
                        phase=phase,
                        category=category,
                        name=dossier_dir.name,
                        claim_id=claim_id,
                        dossier_path=dossier_dir.relative_to(ROOT_DIR).as_posix(),
                        image_count=sum(1 for f in files if f.suffix.lower() in IMAGE_EXTS),
                        has_pdf=any(f.suffix.lower() in PDF_EXTS | TEXT_EXTS for f in files),
                        has_audio=any(f.suffix.lower() in AUDIO_EXTS for f in files),
                    )
                )

        sample_claim = DATA_DIR / "sample-claim/claim.json"
        if sample_claim.is_file():
            sdir = sample_claim.parent
            files = list(sdir.iterdir())
            items.append(
                DossierSampleInfo(
                    phase="starter",
                    category="sample",
                    name=sdir.name,
                    claim_id="CLM-DEMO-001",
                    dossier_path=sdir.relative_to(ROOT_DIR).as_posix(),
                    image_count=sum(1 for f in files if f.suffix.lower() in IMAGE_EXTS),
                    has_pdf=any(f.suffix.lower() in PDF_EXTS | TEXT_EXTS for f in files),
                    has_audio=any(f.suffix.lower() in AUDIO_EXTS for f in files),
                )
            )
        return items

    def list_saved_runs(self) -> list[RunBundleSummary]:
        """List completed bundles persisted under results/<claim_id>/."""
        summaries: list[RunBundleSummary] = []
        for entry in self.results_dir.iterdir():
            if not entry.is_dir() or entry.name.startswith("_"):
                continue
            dec_path = entry / "decision.json"
            met_path = entry / "metrics.json"
            if not dec_path.is_file():
                continue
            try:
                dec = json.loads(dec_path.read_text(encoding="utf-8"))
                met = (
                    json.loads(met_path.read_text(encoding="utf-8"))
                    if met_path.is_file()
                    else {}
                )
                mtime = datetime.fromtimestamp(dec_path.stat().st_mtime, tz=timezone.utc).isoformat()
                summaries.append(
                    RunBundleSummary(
                        claim_id=dec.get("claim_id", entry.name),
                        decision=dec.get("decision", "undetermined"),
                        route=dec.get("route", "human_review"),
                        eligible_amount_eur=dec.get("eligible_amount_eur"),
                        fraud_score=float(dec.get("fraud_score") or 0.0),
                        consistency_status=str(met.get("consistency_status") or "unknown"),
                        letter_type=met.get("letter_type"),
                        human_reviewed=(entry / "human_review.json").is_file(),
                        updated_at=mtime,
                    )
                )
            except (OSError, json.JSONDecodeError):
                continue

        return sorted(summaries, key=lambda s: s.updated_at, reverse=True)

    def _find_source_dir_for_claim(self, claim_id: str) -> Path | None:
        index = self._read_index()
        if claim_id in index:
            cand = Path(index[claim_id])
            if cand.is_dir():
                return cand
        for sample in self.list_sample_dossiers():
            if sample.claim_id == claim_id:
                return ROOT_DIR / sample.dossier_path
        return None

    def get_run_bundle(self, claim_id: str) -> RunBundleDetail:
        """Load complete persisted run bundle for a claim_id."""
        safe_name = Path(claim_id).name
        bundle_dir = (self.results_dir / safe_name).resolve()
        if not bundle_dir.is_relative_to(self.results_dir) or not bundle_dir.is_dir():
            raise FileNotFoundError(f"Run bundle not found for '{claim_id}'")

        dec_path = bundle_dir / "decision.json"
        es_path = bundle_dir / "evidence_store.json"
        met_path = bundle_dir / "metrics.json"
        let_path = bundle_dir / "settlement_letter.txt"
        rev_path = bundle_dir / "human_review.json"
        if not (dec_path.is_file() and es_path.is_file()):
            raise FileNotFoundError(f"Incomplete run bundle for '{claim_id}'")

        decision = json.loads(dec_path.read_text(encoding="utf-8"))
        evidence_store = json.loads(es_path.read_text(encoding="utf-8"))
        metrics = json.loads(met_path.read_text(encoding="utf-8")) if met_path.is_file() else {}
        letter_text = let_path.read_text(encoding="utf-8") if let_path.is_file() else ""
        human_review = json.loads(rev_path.read_text(encoding="utf-8")) if rev_path.is_file() else None

        source_dir = self._find_source_dir_for_claim(safe_name)
        media_files = (
            self.list_dossier_media(source_dir, f"/api/runs/{safe_name}/files/source")
            if source_dir
            else []
        )
        bundle_files = self.list_dossier_media(bundle_dir, f"/api/runs/{safe_name}/files/bundle")

        return RunBundleDetail(
            claim_id=safe_name,
            evidence_store=evidence_store,
            decision=decision,
            metrics=metrics,
            settlement_letter_text=letter_text,
            human_review=human_review,
            files=media_files,
            bundle_files=bundle_files,
        )

    def resolve_run_file(self, claim_id: str, scope: str, relative_path: str) -> Path:
        safe_name = Path(claim_id).name
        if scope == "bundle":
            base_dir = self.results_dir / safe_name
        elif scope == "source":
            source_dir = self._find_source_dir_for_claim(safe_name)
            if source_dir is None:
                raise FileNotFoundError(f"Source dossier files unavailable for '{claim_id}'")
            base_dir = source_dir
        else:
            raise ValueError(f"Unsupported scope '{scope}'")
        return self.resolve_safe_file(base_dir, relative_path)

    def record_human_review(
        self, claim_id: str, payload: HumanReviewRequest
    ) -> RunBundleDetail:
        """Persist human adjuster override/sign-off onto a saved claim bundle."""
        bundle = self.get_run_bundle(claim_id)
        bundle_dir = self.results_dir / bundle.claim_id
        review_record = {
            "claim_id": bundle.claim_id,
            "decision": payload.decision,
            "reviewer_name": payload.reviewer_name,
            "reviewer_notes": payload.reviewer_notes,
            "adjusted_amount_eur": payload.adjusted_amount_eur,
            "reviewed_at": _now_iso(),
        }
        write_json_file(bundle_dir / "human_review.json", review_record)

        updated_decision = dict(bundle.decision)
        updated_decision["decision"] = payload.decision
        updated_decision["needs_human_review"] = False
        if payload.adjusted_amount_eur is not None:
            updated_decision["eligible_amount_eur"] = round(payload.adjusted_amount_eur, 2)
        elif payload.decision != "covered":
            updated_decision["eligible_amount_eur"] = 0.0
        write_json_file(bundle_dir / "decision.json", updated_decision)
        return self.get_run_bundle(bundle.claim_id)
