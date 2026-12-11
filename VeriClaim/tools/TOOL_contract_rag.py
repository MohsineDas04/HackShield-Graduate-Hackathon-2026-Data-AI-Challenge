import re
from pathlib import Path
from rank_bm25 import BM25Okapi
from VeriClaim.models.MODEL_clause import ContractClause, RetrievedClause
from VeriClaim.tools.TOOL_file_reader import read_text_file

DEFAULT_CONTRACT_PATH = Path(
    "VeriClaim_ressources/Project_data/synthetic-dataset/contracts/auto-policy-synthetic.md"
)

CLAUSE_HEADER_RE = re.compile(
    r"^##\s+Clause\s+(C-\d+)\s*-\s*(.+)$", re.MULTILINE
)

CLAUSE_TAGS: dict[str, list[str]] = {
    "C-01": [
        "collision",
        "collision_damage",
        "effective",
        "dates",
        "covered",
        "consistent",
    ],
    "C-02": [
        "mechanical",
        "mechanical_failure",
        "panne",
        "wear",
        "usure",
        "excluded",
    ],
    "C-03": [
        "evidence",
        "proof",
        "missing",
        "document",
        "photo",
        "human_review",
    ],
    "C-04": [
        "contradiction",
        "fraud",
        "mismatch",
        "history",
        "predated",
        "fraud_review",
    ],
    "C-05": ["deductible", "franchise", "payout", "eligible", "accepted"],
    "C-06": ["glass", "windshield", "sunroof"],
    "C-07": ["storm", "hail", "branch", "natural"],
    "C-08": ["third_party_liability", "basic", "liability"],
    "C-09": ["expired", "effective_from", "effective_to", "period"],
    "C-10": ["wear", "tear", "usure", "deterioration", "pre-existing"],
    "C-11": ["high_value", "total_loss", "threshold", "15000", "catastrophic"],
    "C-12": ["low_quality", "unrelated_or_stock", "blurry", "unusable"],
    "C-13": ["glass_rider", "avenant", "waive", "deductible"],
}


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


def parse_contract_clauses(
    contract_path: str | Path = DEFAULT_CONTRACT_PATH,
) -> list[ContractClause]:
    """Parse a markdown policy contract into discrete C-* ContractClause objects."""
    raw = read_text_file(contract_path)
    matches = list(CLAUSE_HEADER_RE.finditer(raw))
    if not matches:
        raise ValueError(
            f"invalid_input: no clauses found in contract '{contract_path}'"
        )

    clauses: list[ContractClause] = []
    for idx, match in enumerate(matches):
        clause_id = match.group(1).strip()
        title = match.group(2).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        body = " ".join(
            line.strip()
            for line in raw[start:end].splitlines()
            if line.strip()
        )
        if not body:
            continue

        tags = list(
            dict.fromkeys([*CLAUSE_TAGS.get(clause_id, []), *_tokenize(title)])
        )
        clauses.append(
            ContractClause(
                clause_id=clause_id,
                title=title,
                text=body,
                tags=tags,
            )
        )

    if not clauses:
        raise ValueError(
            f"invalid_input: parsed zero non-empty clauses from '{contract_path}'"
        )
    return clauses


def retrieve_clauses_bm25(
    query: str,
    clauses: list[ContractClause],
    rule_trigger_ids: list[str] | None = None,
    top_k: int = 5,
) -> list[RetrievedClause]:
    """Retrieve relevant clauses using local rank_bm25 plus deterministic rule-trigger boosts."""
    if not clauses:
        return []

    corpus = [
        _tokenize(f"{c.clause_id} {c.title} {c.text} {' '.join(c.tags)}")
        for c in clauses
    ]
    bm25 = BM25Okapi(corpus)
    query_tokens = _tokenize(query)
    raw_scores = (
        bm25.get_scores(query_tokens) if query_tokens else [0.0] * len(clauses)
    )
    max_bm25 = max(raw_scores) if len(raw_scores) else 0.0

    triggered = set(rule_trigger_ids or [])
    scored: list[RetrievedClause] = []
    for clause, raw_score in zip(clauses, raw_scores):
        norm_bm25 = (float(raw_score) / max_bm25) if max_bm25 > 0 else 0.0
        rule_boost = 1.0 if clause.clause_id in triggered else 0.0
        combined = round(norm_bm25 + rule_boost, 4)

        if combined > 0.0 or clause.clause_id in triggered:
            scored.append(
                RetrievedClause(
                    clause_id=clause.clause_id,
                    title=clause.title,
                    text=clause.text,
                    relevance_score=combined,
                )
            )

    scored.sort(key=lambda item: (-item.relevance_score, item.clause_id))
    return scored[: max(top_k, len(triggered))]
