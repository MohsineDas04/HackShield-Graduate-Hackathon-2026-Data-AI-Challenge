from typing import List
from schemas.pydantic import EvidenceItem
from ingestion.adapter import normalize_peril

def extract_form_and_policy(claim_data: dict) -> List[EvidenceItem]:
    """
    Extracts explicit data from the JSON claim form and policy details,
    returning a strict list of EvidenceItems.
    """
    evidence = []
    
    # 1. Extract Form Data (The Incident)
    incident = claim_data.get("incident", {})
    
    if "date" in incident:
        evidence.append(EvidenceItem(
            id="ev-form-incident-date",
            source_type="form",
            key="incident_date",
            value=incident["date"]
        ))
        
    if "estimated_amount_eur" in incident:
        evidence.append(EvidenceItem(
            id="ev-form-claimed-amount",
            source_type="form",
            key="claimed_amount_eur",
            value=float(incident["estimated_amount_eur"])
        ))
        
    if "description" in incident:
        evidence.append(EvidenceItem(
            id="ev-form-description",
            source_type="form",
            key="incident_description",
            value=incident["description"]
        ))

    # 2. Extract Policy Data (The Contract Rules)
    policy = claim_data.get("policy", {})
    
    if "deductible_eur" in policy:
        evidence.append(EvidenceItem(
            id="ev-policy-deductible",
            source_type="contract",
            key="deductible_eur",
            value=float(policy["deductible_eur"])
        ))
        
    if "coverage" in policy:
        raw_coverage = policy["coverage"]
        canonical_coverage = normalize_peril(raw_coverage)
        evidence.append(EvidenceItem(
            id="ev-policy-coverage",
            source_type="contract",
            key="covered_peril",
            value=canonical_coverage,
            raw_text_reference=raw_coverage  # Keeps the original French term intact
        ))
        
    # Handle policy active dates if present (Crucial for Day 2 coverage gating)
    if "start_date" in policy and "end_date" in policy:
        evidence.append(EvidenceItem(
            id="ev-policy-active-window",
            source_type="contract",
            key="policy_active_window",
            value={"start": policy["start_date"], "end": policy["end_date"]}
        ))
        
    return evidence