from typing import Literal
from pydantic import BaseModel, Field


DecisionType = Literal["covered", "not_covered", "undetermined"]
RouteType = Literal["automatic", "human_review", "fraud_review"]
FraudRiskLevel = Literal["low", "unknown", "high"]
ErrorState = Literal[
    "invalid_input",
    "low_quality",
    "extraction_failed",
    "citation_invalid",
    "needs_human_review",
]


class DecisionOutcome(BaseModel):
    """Final traceable decision produced by the blind arbitrator."""

    claim_id: str = Field(min_length=1)
    decision: DecisionType
    route: RouteType
    fraud_score: float = Field(ge=0.0, le=1.0)
    fraud_risk: FraudRiskLevel | None = None
    fraud_signals: list[str] = Field(default_factory=list)
    eligible_amount_eur: float | None = Field(default=None, ge=0)
    citations: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    needs_human_review: bool
    explanation: str = Field(min_length=1)
    error_state: ErrorState | None = None
    letter_draft: str | None = None
