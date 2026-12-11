from typing import Literal
from pydantic import BaseModel, Field


DecisionType = Literal["covered", "not_covered", "undetermined"]
RouteType = Literal["automatic", "human_review", "fraud_review"]
FraudRiskLevel = Literal["low", "moderate", "unknown", "high"]
ErrorState = Literal[
    "invalid_input",
    "low_quality",
    "extraction_failed",
    "citation_invalid",
    "needs_human_review",
]


class ArbitratorLLMProposal(BaseModel):
    """Structured raw verdict returned by the blind arbitrator LLM before guardrails."""

    decision: DecisionType
    route: RouteType
    citations: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str = Field(min_length=1)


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


LetterType = Literal["settlement_approval", "coverage_denial", "pending_review"]


class SettlementLetter(BaseModel):
    """Structured policyholder communication synchronized with DecisionOutcome."""

    subject: str = Field(min_length=1)
    recipient_claim_id: str = Field(min_length=1)
    letter_type: LetterType
    payout_amount_eur: float = Field(ge=0.0)
    cited_clauses: list[str] = Field(default_factory=list)
    body: str = Field(min_length=1)

    def format_text(self) -> str:
        """Render clean formatted letter output for settlement_letter.txt."""
        clauses_str = ", ".join(self.cited_clauses) if self.cited_clauses else "None"
        return (
            f"Subject: {self.subject}\n"
            f"Claim ID: {self.recipient_claim_id}\n"
            f"Letter Type: {self.letter_type}\n"
            f"Cited Clauses: {clauses_str}\n"
            f"Net Settlement: {self.payout_amount_eur:.2f} EUR\n\n"
            f"{self.body.strip()}\n"
        )
