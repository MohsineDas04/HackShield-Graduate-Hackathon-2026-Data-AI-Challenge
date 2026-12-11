from typing import Any, Literal
from pydantic import BaseModel, Field

JobState = Literal["queued", "running", "completed", "failed"]
PipelineStage = Literal[
    "queued", "phase_1", "phase_2", "phase_3", "phase_4", "preparing", "completed", "failed"
]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    llm_configured: bool


class DossierAnalyzeRequest(BaseModel):
    dossier_path: str = Field(min_length=1)
    contract_path: str | None = None
    sync: bool = False


class DossierSampleInfo(BaseModel):
    phase: str
    category: str
    name: str
    claim_id: str | None = None
    dossier_path: str
    image_count: int = 0
    has_pdf: bool = False
    has_audio: bool = False


class MediaFileRef(BaseModel):
    filename: str
    relative_path: str
    kind: Literal["image", "pdf", "text", "audio", "json", "other"]
    url: str
    size_bytes: int = 0


class JobStatusResponse(BaseModel):
    job_id: str
    status: JobState
    current_stage: PipelineStage
    progress_pct: int = Field(ge=0, le=100)
    message: str
    claim_id: str | None = None
    dossier_path: str
    error_state: str | None = None
    error_detail: str | None = None
    created_at: str
    updated_at: str
    files: list[MediaFileRef] = Field(default_factory=list)
    result: dict[str, Any] | None = None


class RunBundleSummary(BaseModel):
    claim_id: str
    decision: str
    route: str
    eligible_amount_eur: float | None = None
    fraud_score: float = 0.0
    consistency_status: str = "unknown"
    letter_type: str | None = None
    human_reviewed: bool = False
    updated_at: str


class RunBundleDetail(BaseModel):
    claim_id: str
    evidence_store: dict[str, Any]
    decision: dict[str, Any]
    metrics: dict[str, Any]
    settlement_letter_text: str
    human_review: dict[str, Any] | None = None
    files: list[MediaFileRef] = Field(default_factory=list)
    bundle_files: list[MediaFileRef] = Field(default_factory=list)


class HumanReviewRequest(BaseModel):
    decision: Literal["covered", "not_covered", "undetermined"]
    reviewer_name: str = Field(min_length=1)
    reviewer_notes: str = Field(min_length=1)
    adjusted_amount_eur: float | None = Field(default=None, ge=0.0)
