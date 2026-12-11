from datetime import date
from typing import Literal
from pydantic import BaseModel, Field


SeverityLevel = Literal[
    "very low",
    "low",
    "moderate",
    "moderately high",
    "high",
    "very high",
    "extreme",
]


class ImageAnalysis(BaseModel):
    """Structured output from the visual damage analysis specialist."""

    damage_type: str = Field(min_length=1)
    zone: str = Field(min_length=1)
    severity: SeverityLevel
    details: str = Field(min_length=1)


class RepairEstimate(BaseModel):
    """Structured fields extracted from a repair estimate PDF or text document."""

    reference: str | None = None
    issue_date: date | None = None
    claim_reference: str | None = None
    vehicle: str | None = None
    damaged_zone: str | None = None
    total_amount_eur: float | None = Field(default=None, ge=0)
    currency: str = "EUR"
    raw_notes: str | None = None
