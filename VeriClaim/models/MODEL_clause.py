from pydantic import BaseModel, Field


class ContractClause(BaseModel):
    """Indexed contract clause retrieved by the contract reasoner."""

    clause_id: str = Field(pattern=r"^C-\d{2,}$")
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
