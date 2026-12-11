import json
import sys
import unittest
from pathlib import Path
import jsonschema

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from VeriClaim.engine.ENGINE_runner import run_pipeline
from VeriClaim.engine.PHASE_3_consistency_check import (
    build_validated_evidence_store,
    run_consistency_check,
)
from VeriClaim.engine.PHASE_3_fraud_scoring import run_fraud_scoring
from VeriClaim.middleware.MID_policy_gates import verify_contract_citations
from VeriClaim.models.MODEL_claim import Claim
from VeriClaim.models.MODEL_clause import ContractReasoningResult, PolicyChecks
from VeriClaim.models.MODEL_evidence_store import EvidenceItem
from VeriClaim.models.MODEL_policy import Policy
from VeriClaim.tools.TOOL_contract_rag import parse_contract_clauses

PHASE_3_DIR = ROOT_DIR / "VeriClaim_ressources/Project_data/testing_dossiers/phase_3"
CONTRACT_PATH = PHASE_3_DIR / "contracts/auto-policy-extended.md"

EXPECTED_PHASE_3_CASES = {
    "p3_01_clean_rear_quarter_low_fraud": {
        "within_coverage_dates": True,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": False,
        "consistency_status": "consistent",
        "required_clauses": {"C-01"},
        "required_issue_codes": set(),
    },
    "p3_02_storm_glass_rider_low_fraud": {
        "within_coverage_dates": True,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": False,
        "consistency_status": "consistent",
        "required_clauses": {"C-01"},
        "required_issue_codes": set(),
    },
    "p3_03_late_report_weak_signal_low_fraud": {
        "within_coverage_dates": True,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": False,
        "consistency_status": "consistent",
        "required_clauses": {"C-01"},
        "required_issue_codes": set(),
    },
    "p3_04_expired_policy_dates_excluded": {
        "within_coverage_dates": False,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": False,
        "consistency_status": "inconsistent",
        "required_clauses": {"C-01"},
        "required_issue_codes": {"date_mismatch"},
    },
    "p3_05_mechanical_wear_exclusion": {
        "within_coverage_dates": True,
        "peril_covered": False,
        "exclusion_triggered": True,
        "requires_fraud_review": False,
        "consistency_status": "consistent",
        "required_clauses": {"C-02"},
        "required_issue_codes": set(),
    },
    "p3_06_third_party_only_excluded": {
        "within_coverage_dates": True,
        "peril_covered": False,
        "exclusion_triggered": False,
        "requires_fraud_review": False,
        "consistency_status": "consistent",
        "required_clauses": {"C-01"},
        "required_issue_codes": set(),
    },
    "p3_07_missing_quote_human_review": {
        "within_coverage_dates": True,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": False,
        "consistency_status": "ambiguous",
        "required_clauses": {"C-01", "C-03"},
        "required_issue_codes": {"missing_quote"},
    },
    "p3_08_blurry_dark_low_quality_image": {
        "within_coverage_dates": True,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": False,
        "consistency_status": "ambiguous",
        "required_clauses": {"C-01"},
        "required_issue_codes": {"low_quality_media"},
    },
    "p3_09_catastrophic_threshold_escalation": {
        "within_coverage_dates": True,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": False,
        "consistency_status": "consistent",
        "required_clauses": {"C-01", "C-11"},
        "required_issue_codes": set(),
    },
    "p3_10_medium_fraud_inflated_claim_history": {
        "within_coverage_dates": True,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": True,
        "consistency_status": "inconsistent",
        "required_clauses": {"C-01", "C-04"},
        "required_issue_codes": {"amount_mismatch"},
    },
    "p3_11_high_fraud_predated_quote_zone_conflict": {
        "within_coverage_dates": True,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": True,
        "consistency_status": "inconsistent",
        "required_clauses": {"C-01", "C-04"},
        "required_issue_codes": {"date_mismatch", "zone_mismatch", "amount_mismatch"},
    },
    "p3_12_critical_fraud_multimodal_fabrication": {
        "within_coverage_dates": True,
        "peril_covered": True,
        "exclusion_triggered": False,
        "requires_fraud_review": True,
        "consistency_status": "inconsistent",
        "required_clauses": {"C-01", "C-04"},
        "required_issue_codes": {"date_mismatch", "zone_mismatch", "amount_mismatch"},
    },
}


def _assert_dossier_result(dossier_name: str, res: dict) -> dict:
    """Validate all Phase 3 invariants on a single run_pipeline result."""
    exp = EXPECTED_PHASE_3_CASES[dossier_name]
    p3 = res["phase_3"]
    cr = p3["contract_reasoning"]
    checks = cr["policy_checks"]
    fraud = p3["fraud"]
    fraud_summary = p3["fraud_summary"]
    cons = p3["consistency"]
    store = p3["evidence_store"]

    # 1. Policy gates & contract citation integrity
    assert checks["within_coverage_dates"] is exp["within_coverage_dates"], dossier_name
    assert checks["peril_covered"] is exp["peril_covered"], dossier_name
    assert checks["exclusion_triggered"] is exp["exclusion_triggered"], dossier_name
    assert exp["required_clauses"] <= set(cr["applicable_clause_ids"]), (dossier_name, cr)
    assert set(cr["applicable_clause_ids"]) <= set(p3["verified_clauses"].keys()), dossier_name

    # 2. Fraud scoring & summary parity
    assert 0.0 <= fraud["score"] <= 1.0
    assert fraud["requires_fraud_review"] is exp["requires_fraud_review"], (dossier_name, fraud)
    assert fraud_summary == {"score": fraud["score"], "signals": fraud["signals"]}

    # 3. Global consistency & issue codes
    issue_codes = {item["code"] for item in cons["issues"]}
    assert cons["status"] == exp["consistency_status"], (dossier_name, cons)
    assert exp["required_issue_codes"] <= issue_codes, (dossier_name, cons)

    # 4. Schema-validated EvidenceStore payload
    assert p3["evidence_store_validated"] is True
    assert store["claim_id"] == res["claim_id"]
    assert store["domain"] == "auto"
    assert store["fraud"] == fraud_summary
    assert store["consistency"]["status"] == cons["status"]
    assert len(store["evidences"]) >= 4

    return {
        "status": "OK",
        "claim_id": res["claim_id"],
        "clauses": cr["applicable_clause_ids"],
        "fraud_score": fraud["score"],
        "risk_level": fraud["risk_level"],
        "fraud_review": fraud["requires_fraud_review"],
        "consistency": cons["status"],
        "issue_codes": sorted(issue_codes),
        "evidence_count": len(store["evidences"]),
    }


def run_extra_edge_cases() -> dict:
    """Run fast deterministic edge/stress checks for Phase 3 boundaries."""
    extra = {}

    # 1. Hallucinated contract clause citation rejection
    clauses = parse_contract_clauses(CONTRACT_PATH)
    fake_reasoning = ContractReasoningResult(
        retrieved_clauses=[],
        policy_checks=PolicyChecks(
            within_coverage_dates=True,
            peril_covered=True,
            exclusion_triggered=False,
            required_proof_present=True,
        ),
        applicable_clause_ids=["C-01", "C-99"],
        proof="Synthetic test",
    )
    try:
        verify_contract_citations(fake_reasoning, clauses)
        raise AssertionError("Expected citation_invalid ValueError for C-99")
    except ValueError as e:
        assert "citation_invalid" in str(e)
        extra["hallucinated_clause_rejected"] = {"status": "OK", "caught": str(e)}

    # 2. Synthetic stock photo & extraction failure stress test
    claim = Claim.model_validate({
        "claim_id": "CLM-STRESS-01",
        "incident": {"date": "2026-06-15", "type": "collision", "description": "Rear impact", "estimated_amount_eur": 1800.0},
        "policy_id": "POL-STRESS",
        "attachments": [],
    })
    policy = Policy.model_validate({
        "policy_id": "POL-STRESS", "product": "auto-standard",
        "effective_from": "2026-01-01", "effective_to": "2026-12-31",
        "coverage": ["collision_damage"], "deductible_eur": 300.0,
    })

    stock_img = [EvidenceItem(
        evidence_id="ev-image-1", source_type="image", source_ref="stock.jpg",
        claim="Stock car image", confidence=0.9,
        attributes={"zone": "none", "severity": "none", "estimated_cost_eur": 0.0, "visible_damage": False, "image_quality": "unrelated_or_stock"},
    )]
    bad_doc = [EvidenceItem(
        evidence_id="ev-doc-1", source_type="pdf", source_ref="scan.pdf",
        claim="Unreadable scan", confidence=0.1,
        attributes={"doc_type": "other", "quote_date": None, "damaged_zones": [], "parts_and_operations": [], "amount_eur": None, "extraction_failed": True},
    )]

    fraud_stock = run_fraud_scoring(claim, stock_img, bad_doc, [])
    cons_stock = run_consistency_check(claim, policy, stock_img, bad_doc, [])
    assert "unrelated_or_stock_media" in fraud_stock.signals
    assert fraud_stock.requires_fraud_review is True
    assert cons_stock.status == "inconsistent"
    _, payload = build_validated_evidence_store(
        claim,
        [EvidenceItem(evidence_id="ev-form-1", source_type="form", source_ref="claim.json", claim="ok", confidence=1.0)],
        [EvidenceItem(evidence_id="ev-policy-1", source_type="contract", source_ref="policy.json", claim="ok", confidence=1.0)],
        stock_img, bad_doc, [], [], fraud_stock, cons_stock,
    )
    extra["stock_media_and_failed_doc_stress"] = {
        "status": "OK",
        "fraud_score": fraud_stock.score,
        "consistency": cons_stock.status,
        "evidences": len(payload["evidences"]),
    }

    # 3. Corrupted EvidenceStore schema guard
    schema = json.loads((ROOT_DIR / "VeriClaim_ressources/Project_contracts/evidence-store.schema.json").read_text())
    broken = dict(payload)
    broken["consistency"] = {"status": "unknown_status", "issues": []}
    try:
        jsonschema.validate(instance=broken, schema=schema)
        raise AssertionError("Expected ValidationError for bad consistency status")
    except jsonschema.ValidationError as e:
        extra["evidence_store_schema_guard"] = {"status": "OK", "caught": type(e).__name__}

    return extra


def run_all_cases() -> dict:
    """Run full Phase 3 stress test suite across all 12 dossiers and edge cases."""
    results = {"dossiers": {}, "extra": {}}
    dossiers = sorted(p.parent for p in PHASE_3_DIR.glob("*/*/claim.json"))
    assert len(dossiers) == 12, f"Expected 12 Phase 3 dossiers, found {len(dossiers)}"

    for dossier in dossiers:
        res = run_pipeline(dossier, contract_path=CONTRACT_PATH)
        key = f"{dossier.parent.name}/{dossier.name}"
        results["dossiers"][key] = _assert_dossier_result(dossier.name, res)

    results["extra"] = run_extra_edge_cases()
    return results


class TestPhase3EvidencePipeline(unittest.TestCase):
    def test_all_12_phase_3_dossiers(self):
        dossiers = sorted(p.parent for p in PHASE_3_DIR.glob("*/*/claim.json"))
        self.assertEqual(len(dossiers), 12)
        for dossier in dossiers:
            with self.subTest(dossier=dossier.name):
                res = run_pipeline(dossier, contract_path=CONTRACT_PATH)
                summary = _assert_dossier_result(dossier.name, res)
                self.assertEqual(summary["status"], "OK")

    def test_extra_edge_cases(self):
        extra = run_extra_edge_cases()
        self.assertEqual(len(extra), 3)
        for item in extra.values():
            self.assertEqual(item["status"], "OK")


if __name__ == "__main__":
    if "--unittest" in sys.argv:
        sys.argv.remove("--unittest")
        unittest.main(verbosity=2)
    else:
        summary = run_all_cases()
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        total = len(summary["dossiers"]) + len(summary["extra"])
        print(f"\nALL {total} PHASE 3 TESTS PASSED: OK")
