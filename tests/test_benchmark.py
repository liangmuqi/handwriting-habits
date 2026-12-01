import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from benchmark import evaluate


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.trial = {
            "sample_status": "seen",
            "text": "学姐。",
            "criteria": [
                {"id": "shape", "aspect": "shape", "location": "姐", "expect": "Low angled fold"},
                {"id": "tone", "aspect": "ink_tone", "location": "学姐", "expect": "Visible relative tone"},
            ],
        }
        obs = {
            "readback": "学姐。",
            "checks": {
                "shape": {"grade": "partial", "note": "The crossing is too high."},
                "tone": {"grade": "partial", "note": "The main line fades early."},
            },
        }
        self.obs = {"A": obs, "B": copy.deepcopy(obs)}

    def test_tonal_regression_blocks_shape_gain(self):
        self.obs["B"]["checks"] = {
            "shape": {"grade": "pass", "note": "Low angled crossing is visible."},
            "tone": {"grade": "fail", "note": "The main ink line breaks into spots."},
        }
        report = evaluate(self.trial, self.obs)
        self.assertEqual(report["decision"], "resolve_regression")
        self.assertEqual(report["improved"][0]["id"], "shape")
        self.assertEqual(report["regressed"][0]["id"], "tone")
        self.obs["B"]["readback"] = "学□。"
        self.assertEqual(evaluate(self.trial, self.obs)["decision"], "fix_or_confirm_text")

    def test_missing_check_and_unseen_gate(self):
        for item in self.obs["B"]["checks"].values():
            item.update(grade="pass", note="The preset visual condition is met.")
        self.assertEqual(evaluate(self.trial, self.obs)["decision"], "repeat_on_new_text")
        self.trial["sample_status"] = "unseen"
        self.assertEqual(evaluate(self.trial, self.obs)["decision"], "passed_this_unseen_sample")
        del self.obs["B"]["checks"]["tone"]
        with self.assertRaisesRegex(ValueError, "every registered criterion"):
            evaluate(self.trial, self.obs)

    def test_unchanged_failed_rhythm_still_takes_priority(self):
        self.trial["criteria"].append(
            {"id": "row", "aspect": "rhythm", "location": "full line", "expect": "Grouped spacing"}
        )
        for obs in self.obs.values():
            obs["checks"]["row"] = {"grade": "fail", "note": "Each character occupies the same width."}
        self.obs["B"]["checks"]["shape"].update(grade="pass", note="The low fold is now visible.")
        result = evaluate(self.trial, self.obs)
        self.assertEqual(result["decision"], "fix_rhythm_first")
        self.assertEqual(result["rhythm_blockers"][0]["id"], "row")
        self.assertEqual(result["improved"][0]["id"], "shape")
