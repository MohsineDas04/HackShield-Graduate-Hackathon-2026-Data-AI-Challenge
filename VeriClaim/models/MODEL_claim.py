from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, Field, model_validator
from VeriClaim.models.MODEL_policy import Policy


class Attachment(BaseModel):
    """Typed attachment reference inside a claim dossier."""

    type: Literal["image", "pdf", "audio", "document", "text"]
    path: str = Field(min_length=1)


class Incident(BaseModel):
    """Reported incident details."""

    date: date
    description: str = Field(min_length=1)
    type: str | None = None
    location: str | None = None
    estimated_amount_eur: float | None = Field(default=None, ge=0)


class Claim(BaseModel):
    """Unified claim input supporting both sample/mock dossiers and synthetic-dataset."""

    claim_id: str = Field(min_length=1)
    domain: str | None = None
    declared_at: datetime | None = None
    incident: Incident
    estimated_amount_eur: float | None = Field(default=None, ge=0)
    policy: Policy | None = None
    policy_id: str | None = None
    attachments: list[Attachment | str] = Field(default_factory=list)
    reported_by: str | None = None

    @model_validator(mode="after")
    def check_policy_reference(self) -> "Claim":
        has_inline_policy = self.policy is not None
        has_policy_id = isinstance(self.policy_id, str) and bool(self.policy_id.strip())
        if not has_inline_policy and not has_policy_id:
            raise ValueError("Claim must include either an inline 'policy' or a 'policy_id'")
        return self
