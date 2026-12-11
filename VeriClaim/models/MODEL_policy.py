from datetime import date
from pydantic import BaseModel, Field, model_validator


class Policy(BaseModel):
    """Insurance policy details (inline in claim.json or loaded from policies.json)."""

    policy_id: str = Field(min_length=1)
    product: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    coverage: str | list[str]
    deductible_eur: float = Field(ge=0)

    @model_validator(mode="after")
    def check_dates_and_coverage(self) -> "Policy":
        if self.effective_from and self.effective_to:
            if self.effective_to < self.effective_from:
                raise ValueError("effective_to must be on or after effective_from")

        if isinstance(self.coverage, str) and not self.coverage.strip():
            raise ValueError("coverage must not be empty")
        if isinstance(self.coverage, list) and len(self.coverage) == 0:
            raise ValueError("coverage list must not be empty")
        return self
