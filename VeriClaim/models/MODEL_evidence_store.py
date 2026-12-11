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


FraudRiskLevel = Literal["low", "moderate", "high"]


class FraudSignalDetail(BaseModel):
    """Single explainable anomaly signal contributing to the fraud score."""

    signal: str = Field(min_length=1)
    weight: float = Field(ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(default_factory=list)
    proof: str = Field(min_length=1)


class FraudAnalysis(BaseModel):
    """Detailed Phase 3 fraud risk scoring output before projection to EvidenceStore.fraud."""

    score: float = Field(ge=0.0, le=1.0)
    risk_level: FraudRiskLevel
    signals: list[str] = Field(default_factory=list)
    signal_details: list[FraudSignalDetail] = Field(default_factory=list)
    requires_fraud_review: bool = False

    def to_fraud_summary(self) -> "FraudSummary":
        """Project detailed fraud analysis onto the strict EvidenceStore.fraud contract."""
        return FraudSummary(score=self.score, signals=list(self.signals))


class FraudSummary(BaseModel):
    """Explainable fraud risk score and signals."""

    score: float = Field(ge=0.0, le=1.0)
    signals: list[str] = Field(default_factory=list)


ConsistencyIssueCode = Literal[
    "missing_quote",
    "date_mismatch",
    "zone_mismatch",
    "amount_mismatch",
    "low_quality_media",
]
ConsistencySeverity = Literal["warning", "critical"]


class ConsistencyIssue(BaseModel):
    """Single cross-modal conflict or missing-proof issue."""

    code: ConsistencyIssueCode
    severity: ConsistencySeverity
    evidence_ids: list[str] = Field(default_factory=list)
    proof: str = Field(min_length=1)


class ConsistencySummary(BaseModel):
    """Cross-modal consistency check result."""

    status: ConsistencyStatus
    issues: list[str] = Field(default_factory=list)


class ConsistencyAnalysis(BaseModel):
    """Detailed Phase 3 consistency output before projection to EvidenceStore.consistency."""

    status: ConsistencyStatus
    issues: list[ConsistencyIssue] = Field(default_factory=list)

    def to_consistency_summary(self) -> ConsistencySummary:
        """Project structured consistency issues onto EvidenceStore.consistency."""
        summaries = [
            f"{item.code} ({item.severity}) [{', '.join(item.evidence_ids)}]: {item.proof}"
            for item in self.issues
        ]
        return ConsistencySummary(status=self.status, issues=summaries)


class EvidenceStore(BaseModel):
    """Strict intermediate contract between specialists and the blind arbitrator."""

    claim_id: str = Field(min_length=1)
    domain: Literal["auto"]
    evidences: list[EvidenceItem]
    fraud: FraudSummary
    consistency: ConsistencySummary

    def evidence_ids(self) -> set[str]:
        return {item.evidence_id for item in self.evidences}

    def to_schema_dict(self) -> dict[str, Any]:
        """Serialize omitting None source_ref so it satisfies evidence-store.schema.json."""
        return self.model_dump(mode="json", exclude_none=True)
