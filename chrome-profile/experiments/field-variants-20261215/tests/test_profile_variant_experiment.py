import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cf" / "diag"))
import profile_variant_experiment as pve  # noqa: E402


def trials(count, success=True):
    return [{"success": success} for _ in range(count)]


class ExperimentRunnerParsingTests(unittest.TestCase):
    def test_redaction(self):
        text = (
            "cf_clearance=secret-value\n"
            "token abc.def.ghi\n"
            "https://example.test/?__cf_chl_rt_tk=challenge-token&x=1"
        )
        redacted = pve.redact(text)
        self.assertNotIn("secret-value", redacted)
        self.assertNotIn("abc.def.ghi", redacted)
        self.assertNotIn("challenge-token", redacted)
        self.assertIn("cf_clearance=<redacted>", redacted)

    def test_success_output(self):
        result = pve.parse_solver_output(
            "cf_clearance=secret\n",
            "answered HTTP 403 Forbidden with a challenge page; running its orchestrator\n"
            "Second response: interaction required\n"
            "Third response: complete, token secret.tok\n"
            "Cleared the challenge: https://example.test/ answered HTTP 200 OK with the page (1234 bytes)\n",
            0,
            12.5,
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["outcome"], "success")
        self.assertTrue(result["clearance_present"])
        self.assertTrue(result["cleared_message"])
        self.assertEqual(result["final_page_bytes"], 1234)
        self.assertIsNone(result["failure_stage"])

    def test_failure_keeps_stage_and_redacts_cookie(self):
        result = pve.parse_solver_output(
            "",
            "answered HTTP 403 with a challenge page\n"
            "Second response: interaction required\n"
            "cf_clearance=should-not-leak\n",
            1,
            7.0,
        )
        self.assertFalse(result["success"])
        self.assertEqual(result["outcome"], "failure")
        self.assertEqual(result["failure_stage"], "second_response_failed")
        self.assertNotIn("should-not-leak", result["failure_tail"])
        self.assertIn("cf_clearance=<redacted>", result["failure_tail"])

    def test_timeout_is_not_success(self):
        result = pve.parse_solver_output("", "partial", -9, 120.0, timed_out=True)
        self.assertFalse(result["success"])
        self.assertEqual(result["outcome"], "timeout")
        self.assertEqual(result["failure_stage"], "timeout")

    def test_screening_failure_classification(self):
        self.assertEqual(pve.classify_variant(trials(1, True), []), "incomplete")
        self.assertEqual(pve.classify_variant(trials(2, True), []), "incomplete")
        self.assertEqual(pve.classify_variant(trials(2, False), []), "failed")

    def test_confirmation_classification_requires_full_matrix(self):
        self.assertEqual(pve.classify_variant(trials(2), trials(8)), "safe")
        self.assertEqual(pve.classify_variant(trials(2), trials(7)), "unstable")
        self.assertEqual(pve.classify_variant(trials(2), trials(12), 3), "safe")
        self.assertEqual(pve.classify_variant(trials(2), trials(11), 3), "unstable")
        bad = trials(8)
        bad[3]["success"] = False
        self.assertEqual(pve.classify_variant(trials(2), bad), "unstable")


if __name__ == "__main__":
    unittest.main()
