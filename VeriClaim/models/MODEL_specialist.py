from datetime import date
from typing import Literal
from pydantic import BaseModel, Field


ImageZone = Literal[
    "front_bumper",
    "rear_bumper",
    "left_side",
    "right_side",
    "windshield",
    "hood",
    "roof",
    "underbody_mechanical",
    "none",
]

ImageSeverity = Literal["none", "minor", "moderate", "severe"]
ImageQuality = Literal["good", "low_quality", "unrelated_or_stock"]


class ImageAnalysis(BaseModel):
    """Structured output from the visual damage analysis specialist."""

    zone: ImageZone
    severity: ImageSeverity
    estimated_cost_eur: float = Field(ge=0.0)
    visible_damage: bool
    image_quality: ImageQuality
    confidence: float = Field(ge=0.0, le=1.0)
    proof: str = Field(min_length=1)


DocType = Literal["repair_quote", "invoice", "police_report", "other"]


class DocumentAnalysis(BaseModel):
    """Structured fields extracted from a repair quote, invoice, police report, or text document."""

    doc_type: DocType
    quote_date: date | None = None
    issuer: str | None = None
    damaged_zones: list[str] = Field(default_factory=list)
    parts_and_operations: list[str] = Field(default_factory=list)
    amount_eur: float | None = Field(default=None, ge=0.0)
    exclusion_keywords_found: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    proof: str = Field(min_length=1)


RepairEstimate = DocumentAnalysis


AudioQuality = Literal["clear", "noisy_or_unclear", "hesitant_or_inconsistent"]
AudioMismatchType = Literal[
    "date_mismatch",
    "zone_mismatch",
    "cause_mismatch",
    "amount_mismatch",
]


class AudioExtraction(BaseModel):
    """Step 1 verbatim transcript and spoken factual claims from claimant audio."""

    transcript: str = Field(min_length=1)
    spoken_incident_date: date | None = None
    spoken_zones: list[str] = Field(default_factory=list)
    spoken_cause: str = Field(min_length=1)
    spoken_amount_eur: float | None = Field(default=None, ge=0.0)
    audio_quality: AudioQuality
    confidence: float = Field(ge=0.0, le=1.0)


class AudioCrossCheck(BaseModel):
    """Step 2 deterministic cross-check comparing spoken claims vs form, docs, and images."""

    consistent: bool
    mismatches: list[AudioMismatchType] = Field(default_factory=list)
    details: str = Field(min_length=1)


class AudioAnalysis(BaseModel):
    """Full structured output from audio statement extraction and cross-checking."""

    transcript: str = Field(min_length=1)
    spoken_incident_date: date | None = None
    spoken_zones: list[str] = Field(default_factory=list)
    spoken_cause: str = Field(min_length=1)
    spoken_amount_eur: float | None = Field(default=None, ge=0.0)
    audio_quality: AudioQuality
    cross_check: AudioCrossCheck
    confidence: float = Field(ge=0.0, le=1.0)
    proof: str = Field(min_length=1)
