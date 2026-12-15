import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cf" / "diag"))
sys.path.insert(0, str(ROOT / "tests"))
import profile_randomizer as pr  # noqa: E402
import profile_field_variants as pfv  # noqa: E402
from test_profile_field_variants import make_baseline_fixture  # noqa: E402


class RandomizerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_baseline_fixture(Path(self.tmp.name))
        self.baseline = pfv.load_baseline(self.root, expected_reference="ref-test")

    def tearDown(self):
        self.tmp.cleanup()

    def test_possible_counts(self):
        self.assertEqual(pr.possible_counts(), {
            "safe": 972,
            "diagnostic": 1152,
            "full": 870912,
        })

    def test_spec_contains_fields_and_success_evidence(self):
        data = pr.spec()
        self.assertEqual(data["counts"]["full"], 870912)
        self.assertIn("worker_navigator.hardwareConcurrency", data["safe_field_values"])
        self.assertNotIn("deviceMemory=16", json.dumps(data["safe_field_values"]))
        self.assertEqual(data["empirical_success_evidence"]["pool_eligible_variant_trials"]["trials"], 421)
        self.assertEqual(data["empirical_success_evidence"]["pool_eligible_variant_trials"]["rate"], 1.0)

    def test_generate_safe_profile(self):
        result, profile, answers = pr.create_profile(
            "safe", 42, self.root, expected_reference="ref-test"
        )
        self.assertEqual(result["tier"], "safe")
        self.assertIsNotNone(result["selection"]["safe_core"])
        self.assertIsNone(result["selection"]["diagnostic"])
        for operation in result["operations"]:
            self.assertIn(operation["kind"], {
                "navigator", "client_hint", "build_version", "brand_grease", "connection",
            })
        for answer in answers.values():
            self.assertEqual(answer["reference"], "ref-test")
        self.assertIn("hardwareConcurrency", profile["second"]["facts"]["navigator"])

    def test_generate_diagnostic_profile(self):
        result, _profile, answers = pr.create_profile(
            "diagnostic", 42, self.root, expected_reference="ref-test"
        )
        self.assertIsNone(result["selection"]["safe_core"])
        self.assertIsNotNone(result["selection"]["diagnostic"])
        for operation in result["operations"]:
            self.assertIn(operation["kind"], {
                "browser_layout", "interaction", "platform", "worker_navigator_extra",
                "transport", "graphics", "fonts", "environment",
            })
        for answer in answers.values():
            self.assertEqual(answer["reference"], "ref-test")

    def test_generate_full_profile_and_write(self):
        result, profile, answers = pr.create_profile(
            "full", 42, self.root, expected_reference="ref-test"
        )
        self.assertEqual(result["possible_profiles"], 870912)
        self.assertIsNotNone(result["selection"]["safe_core"])
        self.assertIsNotNone(result["selection"]["diagnostic"])
        out = Path(self.tmp.name) / "full-profile"
        pfv.write_profile_dir(out, profile, answers)
        (out / "randomizer-manifest.json").write_text(json.dumps(result), encoding="utf-8")
        loaded = pfv.load_baseline(out, expected_reference="ref-test")
        self.assertEqual(loaded["reference"], "ref-test")

    def test_platform_compatibility(self):
        seen_linux = False
        for seed in range(100):
            selection = pr.sample_selection("full", random.Random(seed))
            if selection["platform_state"]["id"] == "linux_partial":
                seen_linux = True
                self.assertEqual(selection["platform_version"], "")
        self.assertTrue(seen_linux)

    def test_generation_is_deterministic_for_seed(self):
        first, _, _ = pr.create_profile("full", 1234, self.root, expected_reference="ref-test")
        second, _, _ = pr.create_profile("full", 1234, self.root, expected_reference="ref-test")
        self.assertEqual(first["selection"], second["selection"])
        self.assertEqual(first["operations"], second["operations"])


if __name__ == "__main__":
    unittest.main()
