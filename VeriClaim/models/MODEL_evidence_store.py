from typing import Any, Literal
from pydantic import BaseModel, Field

SourceType = Literal["form", "image", "pdf", "audio", "contract"]
ConsistencyStatus = Literal["consistent", "ambiguous", "inconsistent"]


class EvidenceItem(BaseModel):
    """Single traceable finding produced by a specialist agent."""

    evidence_id: str = Field(pattern=r"^ev-[a-z0-9-]+$")
    source_type: SourceType
    source_ref: str | None = None
    claim: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    attributes: dict[str, Any] = Field(default_factory=dict)


class FraudSummary(BaseModel):
    """Explainable fraud risk score and signals."""

    score: float = Field(ge=0.0, le=1.0)
    signals: list[str] = Field(default_factory=list)


class ConsistencySummary(BaseModel):
    """Cross-modal consistency check result."""

    status: ConsistencyStatus
    issues: list[str] = Field(default_factory=list)


class EvidenceStore(BaseModel):
    """Strict intermediate contract between specialists and the blind arbitrator."""

    claim_id: str = Field(min_length=1)
    domain: Literal["auto"]
    evidences: list[EvidenceItem]
    fraud: FraudSummary
    consistency: ConsistencySummary

    def evidence_ids(self) -> set[str]:
        return {item.evidence_id for item in self.evidences}
