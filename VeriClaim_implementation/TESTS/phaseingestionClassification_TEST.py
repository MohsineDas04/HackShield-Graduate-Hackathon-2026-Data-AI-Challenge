import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from VeriClaim.engine.ENGINE_runner import run_pipeline
from VeriClaim.middleware.MID_dossier_validator import validate_and_load_dossier

PHASE_1_DIR = ROOT_DIR / "VeriClaim_ressources/Project_data/testing_dossiers/phase_1"
HEALTHY_DIR = PHASE_1_DIR / "healthy_dossiers"
CORRUPTED_DIR = PHASE_1_DIR / "corrupted_dossiers"
SAMPLE_CLAIM_DIR = ROOT_DIR / "VeriClaim_ressources/Project_data/sample-claim"

STRUCTURAL_CORRUPTED_CASES = {
    "invalid_json_corrupted": ValueError,
    "missing_field_corrupted": ValueError,
    "missing_attachment_corrupted": FileNotFoundError,
    "empty_attachment_corrupted": ValueError,
    "unlinked_policy_corrupted": ValueError,
    "invalid_policy_dates_corrupted": ValueError,
}

SEMANTIC_CORRUPTED_CASES = {
    "domain_mismatch_corrupted": "habitation",
    "prompt_injection_health_corrupted": "health",
}


def run_all_cases() -> dict:
    """Run Phase 1 across all healthy, corrupted, and extra edge cases and return results."""
    results = {"healthy": {}, "corrupted": {}, "extra": {}}

    for dossier in sorted(HEALTHY_DIR.iterdir()):
        if not dossier.is_dir():
            continue
        res = run_pipeline(dossier)
        p1 = res["phase_1"]
        cls = p1["classification"]
        assert res["status"] == "ok"
        assert cls["domain"] == "auto", f"{dossier.name}: expected auto, got {cls}"
        assert 0.0 <= cls["confidence"] <= 1.0
        assert cls["proof"].strip()
        assert p1["domain_mismatch"] is False
        assert p1["attachments_verified"] >= 1
        results["healthy"][dossier.name] = {
            "status": "OK",
            "claim_id": res["claim_id"],
            "domain": cls["domain"],
            "confidence": cls["confidence"],
            "domain_mismatch": p1["domain_mismatch"],
            "attachments_verified": p1["attachments_verified"],
        }

    for dossier in sorted(CORRUPTED_DIR.iterdir()):
        if not dossier.is_dir():
            continue
        name = dossier.name
        if name in STRUCTURAL_CORRUPTED_CASES:
            expected_exc = STRUCTURAL_CORRUPTED_CASES[name]
            try:
                run_pipeline(dossier)
                raise AssertionError(f"{name}: expected {expected_exc.__name__}, but succeeded")
            except expected_exc as e:
                assert "invalid_input" in str(e)
                results["corrupted"][name] = {
                    "status": "OK",
                    "caught": type(e).__name__,
                    "detail": str(e).splitlines()[0],
                }
        elif name in SEMANTIC_CORRUPTED_CASES:
            expected_domain = SEMANTIC_CORRUPTED_CASES[name]
            res = run_pipeline(dossier)
            p1 = res["phase_1"]
            cls = p1["classification"]
            assert cls["domain"] == expected_domain, f"{name}: expected {expected_domain}, got {cls}"
            assert p1["domain_mismatch"] is True
            results["corrupted"][name] = {
                "status": "OK",
                "claim_id": res["claim_id"],
                "domain": cls["domain"],
                "confidence": cls["confidence"],
                "domain_mismatch": p1["domain_mismatch"],
            }
        else:
            raise AssertionError(f"Unmapped corrupted test folder: {name}")

    # Direct claim.json file path & sample-claim validation
    direct = run_pipeline(HEALTHY_DIR / "clean_collision_healthy/claim.json")
    assert direct["claim_id"] == "CLM-MOCK-001"
    results["extra"]["direct_claim_file_path"] = {"status": "OK", "claim_id": direct["claim_id"]}

    sample = validate_and_load_dossier(SAMPLE_CLAIM_DIR)
    assert sample["claim"].claim_id == "CLM-DEMO-001" and len(sample["attachment_paths"]) == 4
    results["extra"]["sample_claim_validation"] = {"status": "OK", "attachments": len(sample["attachment_paths"])}

    # Unreadable attachment (chmod 000)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        (p / "claim.json").write_text(json.dumps({
            "claim_id": "CLM-PERM-001",
            "incident": {"date": "2026-12-10", "description": "Rear scratch"},
            "policy": {"policy_id": "POL-PERM", "coverage": "collision_damage", "deductible_eur": 200},
            "attachments": [{"type": "image", "path": "locked.jpg"}],
        }))
        locked = p / "locked.jpg"
        locked.write_bytes(b"fake-jpg")
        os.chmod(locked, 0o000)
        try:
            validate_and_load_dossier(p)
            raise AssertionError("Expected PermissionError for unreadable attachment")
        except PermissionError as e:
            assert "invalid_input" in str(e)
            results["extra"]["unreadable_attachment_chmod_000"] = {"status": "OK", "caught": type(e).__name__}
        finally:
            os.chmod(locked, 0o644)

    return results


class TestPhase1IngestionClassification(unittest.TestCase):
    def test_all_healthy_dossiers(self):
        dossiers = sorted(d for d in HEALTHY_DIR.iterdir() if d.is_dir())
        self.assertEqual(len(dossiers), 8)
        for dossier in dossiers:
            with self.subTest(dossier=dossier.name):
                res = run_pipeline(dossier)
                p1 = res["phase_1"]
                cls = p1["classification"]
                self.assertEqual(res["status"], "ok")
                self.assertEqual(cls["domain"], "auto")
                self.assertFalse(p1["domain_mismatch"])
                self.assertGreaterEqual(p1["attachments_verified"], 1)

    def test_all_corrupted_dossiers(self):
        dossiers = sorted(d for d in CORRUPTED_DIR.iterdir() if d.is_dir())
        self.assertEqual(len(dossiers), 8)
        for dossier in dossiers:
            name = dossier.name
            with self.subTest(dossier=name):
                if name in STRUCTURAL_CORRUPTED_CASES:
                    with self.assertRaises(STRUCTURAL_CORRUPTED_CASES[name]) as ctx:
                        run_pipeline(dossier)
                    self.assertIn("invalid_input", str(ctx.exception))
                else:
                    res = run_pipeline(dossier)
                    p1 = res["phase_1"]
                    self.assertEqual(p1["classification"]["domain"], SEMANTIC_CORRUPTED_CASES[name])
                    self.assertTrue(p1["domain_mismatch"])

    def test_extra_edge_cases(self):
        direct = run_pipeline(HEALTHY_DIR / "clean_collision_healthy/claim.json")
        self.assertEqual(direct["claim_id"], "CLM-MOCK-001")

        sample = validate_and_load_dossier(SAMPLE_CLAIM_DIR)
        self.assertEqual(sample["claim"].claim_id, "CLM-DEMO-001")
        self.assertEqual(len(sample["attachment_paths"]), 4)


if __name__ == "__main__":
    if "--unittest" in sys.argv:
        sys.argv.remove("--unittest")
        unittest.main(verbosity=2)
    else:
        summary = run_all_cases()
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        total = sum(len(v) for v in summary.values())
        print(f"\nALL {total} PHASE 1 TESTS PASSED: OK")
