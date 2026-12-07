"""P10 observed regression cases (no longer an independent holdout)."""
import argparse
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context


class ParaphraseTests(unittest.TestCase):
    def test_observed_paraphrases_and_controls(self):
        cases = json.loads((ROOT / "dev/evals/p10_paraphrases.json").read_text())
        for case_id, query, acceptable in cases:
            with self.subTest(case=case_id, query=query):
                result, code = context.run(argparse.Namespace(query=query, path=[], all=False,
                                                               limit=3, compact=True), ROOT)
                self.assertEqual(code, 0)
                ids = [item["id"] for item in result["assets"]]
                if acceptable:
                    self.assertTrue(ids and ids[0] in acceptable, ids)
                else:
                    self.assertEqual(ids, [])
                if case_id != "H24":
                    self.assertNotIn("skill.bdh-optimize", ids)


if __name__ == "__main__":
    unittest.main()
