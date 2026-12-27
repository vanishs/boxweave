"""Read-only H1B acceptance checks with controlled preview observations."""
import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

import pr188_h1b_plan as gate


def preview():
    return dict(schema=1, scope="full", ready=False, apply_available=False,
                effect_set_complete=False, effects_are_unordered_preview=True,
                cross_source_atomic=False, preview_sha256="a"*64, host_machine_id_sha256="b"*64,
                observation=dict(coverage="BOUNDED_SOURCES_OBSERVED",
                                 native={"state": "OBSERVED"},
                                 ledger=dict(history_sha256="c"*64, retired_boxes=[], retired=0,
                                             boxes=[], peers=[], forwards=[])),
                local_inventory={}, blockers=[], proposed_effects=[],
                route="NORMAL_CLEANUP_REVIEW", status="REVIEW_ONLY")


def exercise(section):
    def result(p, code=0):
        return subprocess.CompletedProcess([], code, json.dumps(p), "")

    other = preview()
    if section in ("native", "ledger"):
        other["observation"][section]["private-name"] = "private-value"
    if section == "local_inventory":
        other["local_inventory"]["private-name"] = "private-value"
    if section == "unknown":
        other["private-name"] = "private-value"
    if section and section != "exit":
        other["preview_sha256"] = "d"*64
    stale = result(dict(preview(), recheck="STALE_PREVIEW", preview_sha256="e"*64,
                        proposed_effects=[{"kind": "REVIEW_ERASE_COMPLETED_ARCHIVES"}]), 2)
    replies = [result(preview()), result(other, 2 if section == "exit" else 0),
               result(dict(preview(), recheck="MATCH_REVIEW_ONLY")), stale, stale, result({}, 2)]
    with patch.object(sys, "argv", ["gate", "user-1001", "active-empty"]), \
            patch.object(gate, "snapshot", return_value=([], "42", [])), \
            patch.object(gate.subprocess, "run", side_effect=replies) as run:
        gate.main()
        return run.call_count


class PreviewTests(unittest.TestCase):
    def test_optimized_interpreter_cannot_report_pass(self):
        cmd = [sys.executable, "-O", "-c",
               "from test_pr188_preview import exercise; exercise('native')"]
        proc = subprocess.run(cmd, cwd=Path(__file__).resolve().parent,
                              capture_output=True, text=True, timeout=15)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("assertions", proc.stderr)
        self.assertNotIn("PASS", proc.stdout)

    def test_stable(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(exercise(None), 6)
        self.assertIn("PR188_H1B_ACTIVE_EMPTY=PASS", out.getvalue())

    def test_changed(self):
        for section in ("native", "ledger", "local_inventory", "unknown", "exit"):
            with self.subTest(section=section), contextlib.redirect_stdout(io.StringIO()) as out:
                with self.assertRaises(AssertionError) as raised:
                    exercise(section)
                message = str(raised.exception)
                self.assertIn("stable preview changed", message)
                self.assertIn(section if section != "unknown" else "other", message)
                self.assertNotIn("private-", message + out.getvalue())
                self.assertNotIn("PASS", out.getvalue())


if __name__ == "__main__":
    unittest.main()
