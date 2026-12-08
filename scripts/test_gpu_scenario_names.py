"""Offline regression for native-safe names in the opt-in GPU cases."""
import copy
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest

from mcp_suite import Journal, run, run_box_prefix, validate
from mcp_suite_batch import select_cases

ROOT = Path(__file__).resolve().parents[1] / "tests/mcp"
BOX_NAME = re.compile(r"[a-z][a-z0-9-]{1,62}")


class CreateReplay:
    """One synthetic Create receipt, never a real MCP connection."""

    def __init__(self):
        self.args = []
        self.receipt = {"operation_id": "a" * 32, "state": "SUCCEEDED",
                        "box_id": "11111111-1111-4111-8111-111111111111"}

    def all_tools(self):
        return {"box_create": {"annotations": {"readOnlyHint": False}},
                "operation_get": {"annotations": {"readOnlyHint": True}}}

    def call(self, tool, args):
        if tool == "box_create":
            self.args.append(args)
            return SimpleNamespace(structured=self.receipt)
        if tool != "operation_get" or args["operation_id"] != self.receipt["operation_id"]:
            raise AssertionError("unexpected call")
        return SimpleNamespace(structured={"operation": self.receipt})


class GPUScenarioNamesTests(unittest.TestCase):
    def test_gpu_create_steps_use_safe_run_derived_names(self):
        cases = select_cases(ROOT / "gpu.json")
        ids = ["0" * 32 + "-0123456789ab", "A_B-" + "x" * 76, "f" * 61]
        self.assertEqual(len(set(map(run_box_prefix, ids))), len(ids))
        for case in cases:
            for step in case["steps"]:
                if step["tool"] != "box_create":
                    continue
                for run_id in ids:
                    with self.subTest(case=case["id"], step=step["id"], run_id=run_id):
                        suite = {"schema_version": 1, "id": "gpu-name-probe",
                                 "steps": [copy.deepcopy(step)]}
                        client = CreateReplay()
                        with tempfile.TemporaryDirectory() as temp:
                            with Journal(Path(temp) / "journal.jsonl") as journal:
                                result = run(suite, client, inputs={}, run_id=run_id,
                                             journal=journal, evidence_kind="RECORDED_REPLAY")
                        self.assertEqual(result["verdict"], "PASS", result)
                        self.assertEqual(len(client.args), 1)
                        args = client.args[0]
                        self.assertRegex(args["name"], BOX_NAME)
                        self.assertEqual(args["name"], run_box_prefix(run_id) + step["id"][-2:])
                        self.assertEqual(args["work_ref"], run_id)
                        self.assertEqual(args["idempotency_key"], run_id + "-" + step["id"])

    def test_derived_prefix_is_reserved(self):
        case = select_cases(ROOT / "gpu.json")[0]
        for key, value in (("inputs", ["run_box_prefix"]),
                           ("variables", {"run_box_prefix": "not-trusted"})):
            changed = copy.deepcopy(case)
            changed[key] = value
            with self.assertRaises(ValueError):
                validate(changed)


if __name__ == "__main__":
    unittest.main()
