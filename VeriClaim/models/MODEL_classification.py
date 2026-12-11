from typing import Literal
from pydantic import BaseModel, Field


DomainType = Literal["auto", "habitation", "health", "liability"]


class DomainClassification(BaseModel):
    """Zero-shot claim domain classification result."""

    domain: DomainType
    confidence: float = Field(ge=0.0, le=1.0)
    proof: str = Field(min_length=1)
