"""Offline regressions for delivery, receipt, inventory and evidence helpers."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from bob_lab_delivery import followup_delivery, plan_delivery, verify_delivery
from bob_lab_evidence import pack
from bob_lab_identity import check, observe
from bob_lab_inventory import classify
from bob_lab_activity import classify as classify_activity
from bob_lab_ready import classify as classify_ready
from bob_lab_receipt import classify_next, classify_output, classify_transfer

ROOT = Path(__file__).resolve().parents[1]
OID = "a" * 32
BOX = "5f23a78d-1586-4156-b5d9-14ab01a413fb"


class DeliveryTests(unittest.TestCase):
    def test_plan_chooses_apply_or_transfer_and_verifies_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            small = base / "helper.sh"
            small.write_bytes(b"#!/bin/sh\necho ok\n")
            small.chmod(0o755)
            plan = plan_delivery(small.resolve(), Path("/root/lab/helper.sh"), "0755")
            self.assertEqual(plan["route"], "APPLY")
            identity = observe(files=[small.resolve()])
            identity["files"][0]["path"] = "/root/lab/helper.sh"
            matched = verify_delivery(plan, identity)
            self.assertEqual(matched["verdict"], "MATCH")
            identity["files"][0]["mode"] = "0644"
            mismatched = verify_delivery(plan, identity)
            self.assertEqual(mismatched["verdict"], "MISMATCH")
            self.assertIn("mode", mismatched["mismatches"])
            self.assertEqual(mismatched["next_action"], "CHMOD_THEN_REVERIFY")
            self.assertFalse(mismatched["reupload"])
            self.assertEqual(mismatched["chmod"], ["chmod", "755", "/root/lab/helper.sh"])
            large = base / "candidate.bin"
            large.write_bytes(b"x" * 65537)
            transfer = plan_delivery(large.resolve(), Path("/root/lab/candidate.bin"), "0755")
            self.assertEqual(transfer["route"], "TRANSFER")
            digest = verify_delivery(plan, {
                "path": "/root/lab/helper.sh",
                "sha256": plan["source"]["sha256"],
                "size": plan["source"]["size"],
                "mode": "digest",
                "complete": True,
            })
            self.assertEqual(digest["verdict"], "MISMATCH")
            self.assertEqual(digest["mismatches"], ["mode"])
            copied = plan_delivery(
                large.resolve(), Path("/root/lab/copied.bin"), "0755",
                copy_from=Path("/root/lab/source.bin"))
            self.assertEqual(copied["route"], "COPY")
            follow = followup_delivery(
                transfer, {"code": "INVALID_INPUT"}, copy_available=True)
            self.assertEqual(follow["action"], "STOP_ORIGINAL")
            self.assertEqual(follow["next_logical_route"], "COPY")
            self.assertFalse(follow["change_original_transport"])
            local_mode = plan_delivery(
                small.resolve(), Path("/root/lab/helper.sh"), "0644")
            self.assertTrue(local_mode["mode_adjust"])


class ReceiptTests(unittest.TestCase):
    def test_busy_unknown_and_output_pagination(self):
        busy = classify_next({
            "code": "RESOURCE_BUSY",
            "next_action": {"kind": "READ_OPERATION", "operation_id": OID, "wait_ms": 1000},
        })
        self.assertEqual(busy["action"], "POLL_ORIGINAL")
        self.assertFalse(busy["dispatch"])
        unknown = classify_next({
            "operation_id": OID,
            "operation": {"operation_id": OID, "state": "UNKNOWN"},
        }, OID)
        self.assertEqual(unknown["action"], "PARK_UNKNOWN")
        succeeded = classify_next({
            "operation_id": OID,
            "operation": {"operation_id": OID, "state": "SUCCEEDED"},
            "diagnostic": {"next_action": {"kind": "READ_OUTPUT"}, "guest_exit_code": 0},
        }, OID)
        self.assertEqual(succeeded["action"], "READ_OUTPUT")
        failed_guest = classify_next({
            "operation_id": OID,
            "operation": {"operation_id": OID, "state": "SUCCEEDED", "action": "box_exec"},
            "diagnostic": {"guest_exit_code": 7},
        }, OID)
        self.assertEqual(failed_guest["action"], "STOP_TERMINAL")
        self.assertEqual(failed_guest["reason"], "GUEST_EXIT_NONZERO")
        self.assertFalse(failed_guest["guest_success"])
        read_failed = classify_next({
            "operation_id": OID,
            "operation": {"operation_id": OID, "state": "SUCCEEDED", "action": "box_exec"},
            "diagnostic": {"next_action": {"kind": "READ_OUTPUT"}, "guest_exit_code": 7},
        }, OID)
        self.assertEqual(read_failed["action"], "READ_OUTPUT")
        self.assertFalse(read_failed["guest_success"])
        page = classify_output({
            "operation_id": OID,
            "stream": "both",
            "streams": [{
                "stream": "stdout", "availability": "available",
                "ended": False, "truncated": False, "next_offset": 16,
            }],
        }, OID)
        self.assertEqual(page["action"], "READ_NEXT_PAGE")
        refused = classify_next({"code": "INVALID_INPUT"})
        self.assertEqual(refused["action"], "STOP_ORIGINAL")
        self.assertFalse(refused["retry"])
        self.assertFalse(refused["change_transport"])
        tool_error = classify_next({
            "isError": True,
            "operation_id": OID,
            "code": "MCP_TOOL_ERROR",
        }, OID)
        self.assertEqual(tool_error["action"], "STOP_ORIGINAL")
        self.assertFalse(tool_error["retry"])
        empty_ended = classify_output({
            "operation_id": OID,
            "stream": "stdout",
            "availability": "available",
            "ended": True,
            "truncated": False,
            "next_offset": 16384,
            "text": "",
        }, OID)
        self.assertEqual(empty_ended["action"], "READ_NEXT_PAGE")
        complete_fail = classify_output({
            "operation_id": OID,
            "stream": "stdout",
            "availability": "available",
            "ended": True,
            "truncated": False,
            "next_offset": 4,
            "text": "fail",
            "exit_code": 7,
        }, OID)
        self.assertEqual(complete_fail["action"], "GUEST_EXIT_NONZERO")
        self.assertFalse(complete_fail["guest_success"])
        blocked = classify_next({
            "code": "UNKNOWN_BLOCKER",
            "next_action": {"operation_id": OID},
        })
        self.assertEqual(blocked["action"], "INSPECT_UNKNOWN")
        pending = classify_next({
            "code": "OUTPUT_PENDING",
            "operation_id": OID,
        }, OID)
        self.assertEqual(pending["action"], "READ_OUTPUT")
        native = classify_next({
            "code": "CONTROLLER_OR_NATIVE_UNVERIFIED",
            "operation_id": OID,
        }, OID)
        self.assertEqual(native["action"], "STOP_ORIGINAL")
        self.assertFalse(native["retry"])
        readiness = classify_next({
            "operation_id": OID,
            "operation": {
                "operation_id": OID,
                "action": "box_wait_ready",
                "state": "TIMED_OUT",
            },
            "diagnostic": {"reason": "READINESS_DEADLINE_ELAPSED"},
        }, OID)
        self.assertEqual(readiness["action"], "CHECK_EXEC")
        self.assertFalse(readiness["unreadiness_proven"])
        self.assertFalse(readiness["replace_lab"])
        missing = classify_next({
            "code": "RESOURCE_NOT_FOUND_OR_NOT_OWNED",
            "operation_id": OID,
        }, OID)
        self.assertEqual(missing["action"], "STOP_ORIGINAL")
        interrupted = classify_next({
            "code": "REQUEST_INTERRUPTED",
            "operation_id": OID,
        }, OID)
        self.assertEqual(interrupted["action"], "INSPECT_ORIGINAL")
        resume = classify_transfer({
            "operation_id": OID,
            "operation": {"operation_id": OID, "state": "VERIFYING"},
            "transfer_progress": {
                "transfer_id": OID,
                "verified_prefix_bytes": 65536,
                "next_range": {"offset": 65536, "length": 65536},
            },
        }, OID)
        self.assertEqual(resume["action"], "RESUME_ORIGINAL")
        self.assertFalse(resume["begin_again"])
        commit = classify_transfer({
            "operation_id": OID,
            "operation": {"operation_id": OID, "state": "VERIFYING"},
            "transfer_progress": {
                "transfer_id": OID,
                "blocked_reason": "AWAITING_COMMIT",
                "verified_prefix_bytes": 131072,
            },
        }, OID)
        self.assertEqual(commit["action"], "COMMIT_ORIGINAL")


class InventoryAndEvidenceTests(unittest.TestCase):
    def test_inventory_parks_unknown_and_keeps_cursor(self):
        report = classify(
            {"boxes": [
                {"box_id": BOX, "name": "bob-lab-tools-9247", "native_state": "Running",
                 "nesting": True},
                {"box_id": "012e2395-8768-4916-b3f2-c8d985d3ff11", "name": "other",
                 "native_state": "Stopped", "nesting": False},
            ], "next_cursor": "more"},
            {"page": {"operations": [
                {"operation_id": OID, "state": "UNKNOWN", "action": "box_create",
                 "box_id": BOX, "work_ref": "lab-tools"},
            ]}},
            "bob-lab-")
        self.assertEqual(len(report["owned"]), 1)
        self.assertEqual(report["unknown"][0]["operation_id"], OID)
        self.assertEqual(report["verdict"], "INCOMPLETE")
        self.assertFalse(report["recover"])
        empty = classify({"boxes": [], "next_cursor": "more"}, None, "bob-lab-")
        self.assertEqual(empty["verdict"], "INCOMPLETE")
        self.assertEqual(empty["box_next_cursor"], "more")
        files = classify(files={"entries": [], "next_cursor": "more-files"})
        self.assertEqual(files["verdict"], "INCOMPLETE")
        self.assertEqual(files["file_next_cursor"], "more-files")
        partial = classify(files={
            "entries": [{"name": "helper.sh", "mode": "0644"}],
            "complete": False,
            "incomplete_reason": "result_budget",
        })
        self.assertEqual(partial["verdict"], "INCOMPLETE")
        running = classify_ready({
            "box_id": BOX,
            "native_state": "Running",
        }, claimed="PASS")
        self.assertEqual(running["verdict"], "OPEN")
        self.assertTrue(running["running_is_not_ready"])
        ready = classify_ready({
            "box_id": BOX,
            "native_state": "Running",
        }, {
            "operation_id": OID,
            "operation": {"operation_id": OID, "state": "SUCCEEDED"},
        })
        self.assertEqual(ready["verdict"], "PASS")
        activity = classify_activity({
            "activity": {
                "source": "SQLITE",
                "coverage": "bounded",
                "truncated": False,
                "attention_complete": False,
                "operations": [{
                    "operation_id": OID,
                    "state": "UNKNOWN",
                    "action": "box_create",
                    "box_id": BOX,
                }],
            },
        })
        self.assertEqual(activity["verdict"], "BLOCKED")
        self.assertFalse(activity["recover"])
        self.assertFalse(activity["absence_certified"])
        paged = classify_activity({
            "activity": {
                "attention_complete": False,
                "truncated": True,
                "next_cursor": "more-activity",
                "operations": [],
            },
        })
        self.assertEqual(paged["verdict"], "INCOMPLETE")
        self.assertEqual(paged["next_cursor"], "more-activity")

    def test_evidence_binds_saved_original_before_claiming_pass(self):
        args = dict(item="exec", commit="b" * 40, box_id=BOX, operation_id=OID,
                    guest_exit=0, identity={"verdict": "MATCH"}, claimed="PASS")
        for row in ({"state": "SUCCEEDED"}, {"operation_id": "b" * 32},
                    {"operation_id": OID, "box_uuid": "other"}):
            with self.assertRaises(ValueError):
                pack(**args, operation=dict(operation_id=OID, operation=row))
        for conflict in (dict(diagnostic={"guest_exit_code": 1}), dict(isError=True)):
            result = pack(**args, operation=dict(operation_id=OID, state="SUCCEEDED", **conflict))
            self.assertEqual(result["verdict"], "OPEN")

    def test_evidence_refuses_unsupported_pass(self):
        identity = check(observe(), expect_sha256=None)
        identity["verdict"] = "MISMATCH"
        result = pack(
            item="delivery", commit="b" * 40, box_id=BOX, operation_id=OID,
            guest_exit=0, identity=identity,
            operation={"operation_id": OID, "state": "SUCCEEDED"},
            claimed="PASS")
        self.assertEqual(result["verdict"], "OPEN")
        self.assertIn("claimed_pass", result["gaps"])
        reused = pack(
            item="reuse", commit="d" * 40, box_id=BOX, operation_id=OID,
            guest_exit=0,
            identity={"verdict": "MATCH",
                      "checkout": {"commit": "c" * 40},
                      "binary": {"sha256": "e" * 64,
                                 "build_info": {"commit": "c" * 40}}},
            operation={"operation_id": OID, "state": "SUCCEEDED"},
            claimed="PASS", product_head="d" * 40, installed_commit="c" * 40,
            installed_digest="e" * 64, hosted_digest="f" * 64)
        self.assertEqual(reused["verdict"], "PASS")
        hosted = pack(
            item="hosted", commit="c" * 40, box_id=BOX, operation_id=OID,
            guest_exit=0,
            identity={"verdict": "MATCH",
                      "binary": {"sha256": "f" * 64,
                                 "build_info": {"commit": "c" * 40}}},
            operation={"operation_id": OID, "state": "SUCCEEDED"},
            claimed="PASS", installed_digest="e" * 64, hosted_digest="f" * 64)
        self.assertEqual(hosted["verdict"], "OPEN")
        self.assertIn("hosted_digest_used_as_lab", hosted["gaps"])
        with tempfile.TemporaryDirectory() as tmp:
            identity_path = Path(tmp) / "identity.json"
            operation_path = Path(tmp) / "operation.json"
            identity_path.write_text(json.dumps({"verdict": "MISMATCH"}))
            operation_path.write_text(json.dumps({
                "operation_id": OID, "state": "SUCCEEDED"}))
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts/bob_lab_evidence.py"),
                 "--item", "delivery", "--commit", "b" * 40, "--box-id", BOX,
                 "--operation-id", OID, "--guest-exit", "0",
                 "--identity", str(identity_path),
                 "--operation", str(operation_path)],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn('"verdict": "OPEN"', proc.stdout)

    def test_build_commit_mismatch(self):
        report = {"binary": {"sha256": "c" * 64, "mode": "0755",
                             "build_info": {"commit": "d" * 40}}}
        checked = check(report, expect_build_commit="e" * 40)
        self.assertEqual(checked["verdict"], "MISMATCH")
        self.assertEqual(checked["mismatches"], ["build_commit"])

    def test_cli_rejects_relative_receipt(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/bob_lab_receipt.py"),
             "next", "--receipt", "relative.json"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("canonical absolute receipt path required", proc.stderr)


if __name__ == "__main__":
    unittest.main()
