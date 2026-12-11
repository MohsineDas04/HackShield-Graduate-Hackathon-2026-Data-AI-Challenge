import os
from typing import Annotated
from fastapi import FastAPI, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from VeriClaim.backend.job_manager import EXTENDED_CONTRACT_PATH, BackendJobManager
from VeriClaim.backend.schemas import (
    DossierAnalyzeRequest,
    DossierSampleInfo,
    HealthResponse,
    HumanReviewRequest,
    JobStatusResponse,
    RunBundleDetail,
    RunBundleSummary,
)
from VeriClaim.tools.TOOL_contract_rag import DEFAULT_CONTRACT_PATH, parse_contract_clauses
from VeriClaim.tools.TOOL_llm import get_llm_config


def create_app(manager: BackendJobManager | None = None) -> FastAPI:
    """Create and configure the VeriClaim FastAPI server."""
    job_manager = manager or BackendJobManager()

    app = FastAPI(
        title="VeriClaim API",
        description="Multimodal insurance claim verification, blind arbitration & settlement backend.",
        version="0.1.0",
    )

    allowed_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
    extra_origin = (os.environ.get("FRONTEND_ORIGIN") or "").strip()
    if extra_origin:
        allowed_origins.append(extra_origin)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.job_manager = job_manager

    @app.get("/api/health", response_model=HealthResponse, tags=["system"])
    def health_check() -> HealthResponse:
        llm_ok = True
        try:
            get_llm_config()
        except RuntimeError:
            llm_ok = False
        return HealthResponse(
            status="ok",
            service="VeriClaim API",
            version="0.1.0",
            llm_configured=llm_ok,
        )

    @app.get("/api/contract", tags=["contract"])
    def get_contract_clauses() -> dict:
        contract_file = (
            EXTENDED_CONTRACT_PATH if EXTENDED_CONTRACT_PATH.is_file() else DEFAULT_CONTRACT_PATH
        )
        clauses = parse_contract_clauses(contract_file)
        return {
            "contract_path": str(contract_file),
            "clauses": [c.model_dump(mode="json") for c in clauses],
        }

    @app.get("/api/dossiers", response_model=list[DossierSampleInfo], tags=["dossiers"])
    def list_dossiers() -> list[DossierSampleInfo]:
        return job_manager.list_sample_dossiers()

    @app.post(
        "/api/analyze/upload",
        response_model=JobStatusResponse,
        tags=["analyze"],
    )
    async def analyze_uploaded_dossier(
        response: Response,
        files: Annotated[list[UploadFile], File(...)],
        sync: Annotated[bool, Form()] = False,
        contract_path: Annotated[str | None, Form()] = None,
    ) -> JobStatusResponse:
        if not files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="invalid_input: at least one dossier file is required",
            )

        uploaded_pairs: list[tuple[str, bytes]] = []
        for up in files:
            content = await up.read()
            uploaded_pairs.append((up.filename or "file", content))

        try:
            job_id, dossier_dir = job_manager.save_uploaded_files(uploaded_pairs)
            resolved_contract = job_manager.resolve_contract_path(dossier_dir, contract_path)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        job = job_manager.submit_job(
            target_path=dossier_dir,
            contract_path=resolved_contract,
            sync=sync,
            job_id=job_id,
        )
        response.status_code = (
            status.HTTP_200_OK if sync else status.HTTP_202_ACCEPTED
        )
        return job

    @app.post(
        "/api/analyze/dossier",
        response_model=JobStatusResponse,
        tags=["analyze"],
    )
    def analyze_existing_dossier(
        payload: DossierAnalyzeRequest,
        response: Response,
    ) -> JobStatusResponse:
        try:
            target = job_manager.resolve_dossier_path(payload.dossier_path)
            dossier_dir = target.parent if target.is_file() else target
            contract = job_manager.resolve_contract_path(dossier_dir, payload.contract_path)
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        job = job_manager.submit_job(
            target_path=target,
            contract_path=contract,
            sync=payload.sync,
        )
        response.status_code = (
            status.HTTP_200_OK if payload.sync else status.HTTP_202_ACCEPTED
        )
        return job

    @app.get("/api/jobs/{job_id}", response_model=JobStatusResponse, tags=["jobs"])
    def get_job_status(job_id: str) -> JobStatusResponse:
        try:
            return job_manager.get_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found") from exc

    @app.get("/api/jobs/{job_id}/files/{file_path:path}", tags=["jobs"])
    def serve_job_file(
        job_id: str,
        file_path: str,
        download: bool = Query(default=False),
    ) -> FileResponse:
        try:
            dossier_dir = job_manager.get_job_dossier_dir(job_id)
            target = job_manager.resolve_safe_file(dossier_dir, file_path)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        headers = (
            {"Content-Disposition": f'attachment; filename="{target.name}"'}
            if download
            else None
        )
        return FileResponse(path=target, headers=headers)

    @app.get("/api/runs", response_model=list[RunBundleSummary], tags=["runs"])
    def list_runs() -> list[RunBundleSummary]:
        return job_manager.list_saved_runs()

    @app.get("/api/runs/{claim_id}", response_model=RunBundleDetail, tags=["runs"])
    def get_run(claim_id: str) -> RunBundleDetail:
        try:
            return job_manager.get_run_bundle(claim_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/runs/{claim_id}/files/{scope}/{file_path:path}", tags=["runs"])
    def serve_run_file(
        claim_id: str,
        scope: str,
        file_path: str,
        download: bool = Query(default=False),
    ) -> FileResponse:
        try:
            target = job_manager.resolve_run_file(claim_id, scope, file_path)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        headers = (
            {"Content-Disposition": f'attachment; filename="{target.name}"'}
            if download
            else None
        )
        return FileResponse(path=target, headers=headers)

    @app.post("/api/runs/{claim_id}/review", response_model=RunBundleDetail, tags=["runs"])
    def submit_human_review(
        claim_id: str, payload: HumanReviewRequest
    ) -> RunBundleDetail:
        try:
            return job_manager.record_human_review(claim_id, payload)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app


app = create_app()
