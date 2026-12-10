from pydantic import BaseModel, Field, constr
from typing import List, Literal, Optional

class EvidenceItem(BaseModel):
    # Enforce atomic IDs matching ^ev-[a-z0-9-]+$
    id: constr(pattern=r'^ev-[a-z0-9-]+$')
    source_type: Literal["form", "image", "pdf", "audio", "contract"]
    key: str
    value: str | float | dict
    raw_text_reference: Optional[str] = None

class ClaimDossier(BaseModel):
    domain: Literal["auto"] = "auto"
    claim_id: str
    evidence: List[EvidenceItem]

class FinalDecision(BaseModel):
    claim_id: str
    decision: Literal["settle", "deny", "review"]
    route: Literal["automated", "human_review", "fraud_review"]
    fraud_score: float = Field(ge=0.0, le=100.0)
    fraud_signals: List[str]
    eligible_amount_eur: float
    citations: List[str]
    confidence: float = Field(ge=0.0, le=1.0)
    needs_human_review: bool
    explanation: str