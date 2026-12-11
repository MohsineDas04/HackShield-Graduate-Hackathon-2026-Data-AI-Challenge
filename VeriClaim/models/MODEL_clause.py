from pydantic import BaseModel, Field


class ContractClause(BaseModel):
    """Indexed contract clause retrieved by the contract reasoner."""

    clause_id: str = Field(pattern=r"^C-\d{2,}$")
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)


class RetrievedClause(BaseModel):
    """Clause returned by BM25 + rule-trigger retrieval with relevance score."""

    clause_id: str = Field(pattern=r"^C-\d{2,}$")
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    relevance_score: float = Field(ge=0.0)


class PolicyChecks(BaseModel):
    """Deterministic policy gate outcomes against form, policy, and extracted evidence."""

    within_coverage_dates: bool
    peril_covered: bool
    exclusion_triggered: bool
    exclusion_reason: str | None = None
    required_proof_present: bool


class ContractReasoningResult(BaseModel):
    """Structured output from Phase 3 Step 1 contract retrieval and reasoning."""

    retrieved_clauses: list[RetrievedClause]
    policy_checks: PolicyChecks
    applicable_clause_ids: list[str]
    proof: str = Field(min_length=1)
