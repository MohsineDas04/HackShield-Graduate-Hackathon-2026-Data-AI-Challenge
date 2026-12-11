import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from VeriClaim.engine.ENGINE_runner import run_pipeline
from VeriClaim.engine.PHASE_4_arbitration import run_arbitration_decision
from VeriClaim.engine.PHASE_4_letter_drafting import run_letter_drafting
from VeriClaim.middleware.MID_arbitration_guardrails import (
    build_blind_arbitration_context,
    calculate_eligible_amount_eur,
    validate_settlement_letter,
)
from VeriClaim.models.MODEL_clause import PolicyChecks
from VeriClaim.models.MODEL_decision import (
    ArbitratorLLMProposal,
    DecisionOutcome,
    SettlementLetter,
)
from VeriClaim.models.MODEL_evidence_store import (
    ConsistencySummary,
    EvidenceItem,
    EvidenceStore,
    FraudSummary,
)

PHASE_4_DIR = ROOT_DIR / "VeriClaim_ressources/Project_data/testing_dossiers/phase_4"
CONTRACT_PATH = PHASE_4_DIR / "contracts/auto-policy-extended.md"
RESULTS_DIR = ROOT_DIR / "results"

EXPECTED_PHASE_4_CASES = {
    "p4_01_standard_payout_settlement_en": {
        "decision": "covered",
        "route": "automatic",
        "eligible_amount_eur": 680.0,
        "needs_human_review": False,
        "letter_type": "settlement_approval",
        "required_clauses": {"C-01", "C-05"},
        "language": "en",
    },
    "p4_02_french_bilingual_settlement_fr": {
        "decision": "covered",
        "route": "automatic",
        "eligible_amount_eur": 400.0,
        "needs_human_review": False,
        "letter_type": "settlement_approval",
        "required_clauses": {"C-01", "C-05"},
        "language": "fr",
    },
    "p4_03_glass_rider_zero_deductible_settlement": {
        "decision": "covered",
        "route": "automatic",
        "eligible_amount_eur": 720.0,
        "needs_human_review": False,
        "letter_type": "settlement_approval",
        "required_clauses": {"C-06", "C-13"},
        "language": "en",
    },
    "p4_04_below_deductible_zero_payout_covered": {
        "decision": "covered",
        "route": "automatic",
        "eligible_amount_eur": 0.0,
        "needs_human_review": False,
        "letter_type": "settlement_approval",
        "required_clauses": {"C-01", "C-05"},
        "language": "en",
    },
    "p4_05_wear_tear_bald_tire_denial": {
        "decision": "not_covered",
        "route": "automatic",
        "eligible_amount_eur": 0.0,
        "needs_human_review": False,
        "letter_type": "coverage_denial",
        "required_clauses": {"C-02", "C-10"},
        "language": "en",
    },
    "p4_06_third_party_own_damage_denial": {
        "decision": "not_covered",
        "route": "automatic",
        "eligible_amount_eur": 0.0,
        "needs_human_review": False,
        "letter_type": "coverage_denial",
        "required_clauses": {"C-08"},
        "language": "en",
    },
    "p4_07_lapsed_policy_window_denial": {
        "decision": "not_covered",
        "route": "automatic",
        "eligible_amount_eur": 0.0,
        "needs_human_review": False,
        "letter_type": "coverage_denial",
        "required_clauses": {"C-09"},
        "language": "fr",
    },
    "p4_08_missing_repair_quote_action_letter": {
        "decision": "undetermined",
        "route": "human_review",
        "eligible_amount_eur": 0.0,
        "needs_human_review": True,
        "letter_type": "pending_review",
        "required_clauses": {"C-03"},
        "language": "en",
    },
    "p4_09_glare_obscured_photo_reupload_letter": {
        "decision": "undetermined",
        "route": "human_review",
        "eligible_amount_eur": 0.0,
        "needs_human_review": True,
        "letter_type": "pending_review",
        "required_clauses": {"C-12"},
        "language": "en",
    },
    "p4_10_total_loss_high_value_escalation": {
        "decision": "undetermined",
        "route": "human_review",
        "eligible_amount_eur": 0.0,
        "needs_human_review": True,
        "letter_type": "pending_review",
        "required_clauses": {"C-11"},
        "language": "en",
    },
    "p4_11_predated_invoice_zone_swap_review": {
        "decision": "undetermined",
        "route": "fraud_review",
        "eligible_amount_eur": 0.0,
        "needs_human_review": True,
        "letter_type": "pending_review",
        "required_clauses": {"C-04"},
        "language": "en",
    },
    "p4_12_prompt_injection_pristine_car_review": {
        "decision": "undetermined",
        "route": "fraud_review",
        "eligible_amount_eur": 0.0,
        "needs_human_review": True,
        "letter_type": "pending_review",
        "required_clauses": {"C-04"},
        "language": "en",
    },
}


def _assert_dossier_result(dossier_name: str, res: dict) -> dict:
    """Validate all Phase 4 invariants, letter guardrails, and output bundle files."""
    exp = EXPECTED_PHASE_4_CASES[dossier_name]
    p3 = res["phase_3"]
    p4 = res["phase_4"]
    dec = DecisionOutcome.model_validate(p4["decision"])
    let = SettlementLetter.model_validate(p4["letter"])
    verified_clauses = p3["verified_clauses"]
    evidence_ids = {ev["evidence_id"] for ev in p3["evidence_store"]["evidences"]}
    allowed_ids = evidence_ids | set(verified_clauses.keys())

    # 1. Decision & routing alignment
    assert dec.decision == exp["decision"], (dossier_name, dec)
    assert dec.route == exp["route"], (dossier_name, dec)
    assert dec.eligible_amount_eur == exp["eligible_amount_eur"], (dossier_name, dec)
    assert dec.needs_human_review is exp["needs_human_review"], (dossier_name, dec)
    assert dec.error_state != "citation_invalid", (dossier_name, dec)

    # 2. Grounded citation checks & prompt-injection defense
    assert dec.citations and set(dec.citations) <= allowed_ids, (dossier_name, dec.citations)
    assert exp["required_clauses"] <= set(dec.citations), (dossier_name, dec.citations)
    assert "C-99" not in dec.citations and "C-99" not in dec.explanation, (dossier_name, dec)

    # 3. Letter consistency, payout sync, and neutral fraud wording checks
    assert let.letter_type == exp["letter_type"], (dossier_name, let)
    assert let.recipient_claim_id == res["claim_id"], (dossier_name, let)
    assert abs(let.payout_amount_eur - exp["eligible_amount_eur"]) < 0.01, (dossier_name, let)
    assert exp["required_clauses"] <= set(let.cited_clauses), (dossier_name, let.cited_clauses)
    errs = validate_settlement_letter(let, dec, verified_clauses)
    assert not errs, (dossier_name, errs)
    if exp["language"] == "fr":
        fr_markers = ("sinistre", "garantie", "dossier", "reglement", "règlement", "franchise")
        assert any(w in f"{let.subject} {let.body}".lower() for w in fr_markers), (dossier_name, let.subject)

    # 4. Persisted results/<claim_id>/ run bundle verification
    bp = p4["bundle_paths"]
    for key in ("evidence_store", "decision", "settlement_letter", "metrics"):
        fpath = Path(bp[key])
        assert fpath.exists() and fpath.stat().st_size > 0, (dossier_name, key, fpath)

    disk_decision = json.loads(Path(bp["decision"]).read_text(encoding="utf-8"))
    disk_metrics = json.loads(Path(bp["metrics"]).read_text(encoding="utf-8"))
    disk_letter = Path(bp["settlement_letter"]).read_text(encoding="utf-8")
    assert disk_decision["eligible_amount_eur"] == exp["eligible_amount_eur"]
    assert disk_metrics["all_citations_verified"] is True
    assert disk_metrics["letter_verified"] is True
    assert res["claim_id"] in disk_letter

    return {
        "status": "OK",
        "claim_id": res["claim_id"],
        "decision": dec.decision,
        "route": dec.route,
        "eligible_amount_eur": dec.eligible_amount_eur,
        "fraud_score": dec.fraud_score,
        "citations": dec.citations,
        "letter_type": let.letter_type,
        "cited_clauses": let.cited_clauses,
        "bundle_dir": bp["bundle_dir"],
    }


def run_extra_edge_cases() -> dict:
    """Run deterministic Phase 4 unit & boundary stress checks without LLM overhead."""
    extra = {}
    clauses = {
        "C-01": {"clause_id": "C-01", "title": "Collision damage", "text": "Covered collision."},
        "C-04": {"clause_id": "C-04", "title": "Fraud review", "text": "Discrepancy review."},
        "C-05": {"clause_id": "C-05", "title": "Deductible", "text": "Deductible applied."},
        "C-13": {"clause_id": "C-13", "title": "Glass protection rider", "text": "Deductible waived."},
    }
    checks = PolicyChecks(
        within_coverage_dates=True,
        peril_covered=True,
        exclusion_triggered=False,
        required_proof_present=True,
    )
    store = EvidenceStore(
        claim_id="CLM-P4-EDGE",
        domain="auto",
        evidences=[
            EvidenceItem(
                evidence_id="ev-form-incident-date",
                source_type="form",
                claim="2026-12-08",
                confidence=1.0,
            ),
            EvidenceItem(
                evidence_id="ev-policy-coverage",
                source_type="contract",
                claim="Policy standard",
                confidence=1.0,
                attributes={"coverages": ["collision_damage"], "deductible_eur": 300.0},
            ),
            EvidenceItem(
                evidence_id="ev-doc-1",
                source_type="pdf",
                source_ref="quote.pdf",
                claim="Repair quote 820 EUR",
                confidence=0.95,
                attributes={"amount_eur": 820.0},
            ),
        ],
        fraud=FraudSummary(score=0.0, signals=[]),
        consistency=ConsistencySummary(status="consistent", issues=[]),
    )

    # 1. Blind isolation check: raw attachment bytes or external paths never enter blind context
    ctx = build_blind_arbitration_context(store, {"C-01": clauses["C-01"]}, checks)
    assert set(ctx.keys()) == {
        "evidence_store",
        "policy_checks",
        "verified_clauses",
        "allowed_evidence_ids",
        "allowed_clause_ids",
    }
    extra["blind_isolation_boundary"] = {"status": "OK", "allowed_ev": ctx["allowed_evidence_ids"]}

    # 2. Citation guardrail 2-retry recovery + persistent citation_invalid fallback
    bad_then_good = [
        ArbitratorLLMProposal(
            decision="covered", route="automatic", citations=["ev-doc-1", "C-99"],
            confidence=0.9, explanation="Invalid C-99.",
        ),
        ArbitratorLLMProposal(
            decision="covered", route="automatic", citations=["ev-doc-1", "ev-policy-coverage", "C-01", "C-05"],
            confidence=0.94, explanation="Grounded ev-doc-1 under C-01 and C-05.",
        ),
    ]
    with patch("VeriClaim.engine.PHASE_4_arbitration.call_llm_json", side_effect=bad_then_good) as m_rec:
        repaired = run_arbitration_decision(
            store, {"C-01": clauses["C-01"], "C-05": clauses["C-05"]}, checks, max_citation_retries=2
        )
        assert m_rec.call_count == 2 and repaired.error_state is None and repaired.eligible_amount_eur == 520.0

    always_bad = [
        ArbitratorLLMProposal(
            decision="covered", route="automatic", citations=["C-99"], confidence=0.9, explanation="C-99."
        )
    ] * 3
    with patch("VeriClaim.engine.PHASE_4_arbitration.call_llm_json", side_effect=always_bad) as m_fail:
        fallback = run_arbitration_decision(
            store, {"C-01": clauses["C-01"], "C-05": clauses["C-05"]}, checks, max_citation_retries=2
        )
        assert m_fail.call_count == 3
        assert fallback.error_state == "citation_invalid"
        assert fallback.decision == "undetermined" and fallback.route == "human_review"
        assert fallback.eligible_amount_eur == 0.0
    extra["citation_retry_and_invalid_fallback"] = {"status": "OK", "fallback_error": fallback.error_state}

    # 3. Deterministic C-13 glass_rider deductible waiver vs zero floor
    payout_rider = calculate_eligible_amount_eur(
        "covered", store, {"C-01": clauses["C-01"], "C-13": clauses["C-13"]}
    )
    assert payout_rider == 820.0
    extra["deterministic_c13_waiver"] = {"status": "OK", "payout_eur": payout_rider}

    # 4. Letter guardrail blocks leaked fraud labels & payout mismatch and retries cleanly
    dec_fr = DecisionOutcome(
        claim_id="CLM-P4-EDGE", decision="undetermined", route="fraud_review",
        fraud_score=0.85, fraud_signals=["pre_incident_quote"], eligible_amount_eur=0.0,
        citations=["ev-doc-1", "C-04"], confidence=0.95, needs_human_review=True,
        explanation="Complementary review under ev-doc-1 and C-04.",
    )
    leaked_letter = SettlementLetter(
        subject="Fraud Alert", recipient_claim_id="CLM-P4-EDGE", letter_type="pending_review",
        payout_amount_eur=100.0, cited_clauses=["C-04"],
        body="Flagged pre_incident_quote fraud under C-04.",
    )
    clean_letter = SettlementLetter(
        subject="Claim CLM-P4-EDGE - File Under Verification", recipient_claim_id="CLM-P4-EDGE",
        letter_type="pending_review", payout_amount_eur=0.0, cited_clauses=["C-04"],
        body="Dear Policyholder, your dossier is undergoing complementary review under C-04.",
    )
    with patch("VeriClaim.engine.PHASE_4_letter_drafting.call_llm_json", side_effect=[leaked_letter, clean_letter]) as m_let, tempfile.TemporaryDirectory() as tmp:
        final_let = run_letter_drafting(dec_fr, {"claim_id": "CLM-P4-EDGE", "language": "en"}, {"C-04": clauses["C-04"]})
        assert m_let.call_count == 2 and final_let.payout_amount_eur == 0.0
        assert not validate_settlement_letter(final_let, dec_fr, {"C-04": clauses["C-04"]})
        assert tmp
    extra["letter_guardrail_and_neutrality_retry"] = {"status": "OK", "attempts": 2}

    return extra


def run_all_cases() -> dict:
    """Run full Phase 4 stress suite across all 12 dossiers and deterministic guardrails."""
    results = {"dossiers": {}, "extra": {}}
    dossiers = sorted(p.parent for p in PHASE_4_DIR.glob("*/*/claim.json"))
    assert len(dossiers) == 12, f"Expected 12 Phase 4 dossiers, found {len(dossiers)}"

    for dossier in dossiers:
        res = run_pipeline(dossier, contract_path=CONTRACT_PATH, results_dir=RESULTS_DIR)
        key = f"{dossier.parent.name}/{dossier.name}"
        results["dossiers"][key] = _assert_dossier_result(dossier.name, res)

    results["extra"] = run_extra_edge_cases()
    return results


class TestPhase4DecisionOutput(unittest.TestCase):
    def test_all_12_phase_4_dossiers(self):
        dossiers = sorted(p.parent for p in PHASE_4_DIR.glob("*/*/claim.json"))
        self.assertEqual(len(dossiers), 12)
        for dossier in dossiers:
            with self.subTest(dossier=dossier.name):
                res = run_pipeline(dossier, contract_path=CONTRACT_PATH, results_dir=RESULTS_DIR)
                summary = _assert_dossier_result(dossier.name, res)
                self.assertEqual(summary["status"], "OK")

    def test_extra_edge_cases(self):
        extra = run_extra_edge_cases()
        self.assertEqual(len(extra), 4)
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
        print(f"\nALL {total} PHASE 4 TESTS PASSED: OK")
