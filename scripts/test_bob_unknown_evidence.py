"""Offline fixtures using the real loopback client's page walkers."""
import unittest
from types import SimpleNamespace

import bob_lab_activity as activity
import bob_lab_receipt as receipt
from bob_unknown_evidence import (
    RELEASED, RELEASE_LIMIT, RETAINED, UNVERIFIED,
    require_interrupted, require_released_history, require_succeeded, wait_operation,
)
from mcp_testkit import LoopbackMCP, MCPProtocolError

ORIGINAL = "a" * 32
UNLOCK = "b" * 32
BOX = "00000000-0000-0000-0000-000000000001"


def view(released=True):
    step = (dict(kind="READ_EVIDENCE", tool="box_activity_get", view="evidence") if released
            else dict(kind="INSPECT_RECOVERY", tool="operation_recover", mode="inspect"))
    step["operation_id"] = ORIGINAL
    return dict(operation_id=ORIGINAL, recovery_snapshot_matches_operation=True,
                operation=dict(operation_id=ORIGINAL, box_uuid=BOX, state="UNKNOWN",
                               action="box_exec", next_action=step),
                diagnostic=dict(next_action=step),
                recovery_navigation=dict(source="SQLITE_SNAPSHOT", operation_state="UNKNOWN",
                                         claim_protection=RELEASED if released else RETAINED,
                                         disposition=RELEASE_LIMIT if released else "INSPECT_REQUIRED",
                                         next_action=step))


class Saved(LoopbackMCP):
    def __init__(self):
        self.original = view()
        self.row = view()["operation"]
        self.evidence = dict(original=self.row, recovery_navigation=view()["recovery_navigation"],
                             limitations=[RELEASE_LIMIT])
        self.link = dict(operation_id=UNLOCK, original_operation_id=ORIGINAL, state="SUCCEEDED",
                         disposition="UNKNOWN_UNLOCKED")
        self.repeat_cursor = False

    def call(self, name, arguments):
        if name == "operation_get":
            data = {ORIGINAL: self.original, UNLOCK: dict(
                operation_id=UNLOCK, recovery_snapshot_matches_operation=True,
                operation=dict(operation_id=UNLOCK, action="operation_recover", state="SUCCEEDED"),
                recovery_navigation=dict(source="SQLITE_SNAPSHOT", operation_state="SUCCEEDED",
                                         original_link=self.link, disposition="UNKNOWN_UNLOCKED"),
            )}[arguments["operation_id"]]
        elif name == "box_activity_get" and arguments["view"] == "evidence":
            assert arguments["operation_id"] == ORIGINAL
            data = dict(activity=dict(evidence=self.evidence))
        else:
            page = (dict(operations=[], next_cursor="continue", truncated=True)
                    if self.repeat_cursor or "cursor" not in arguments else dict(operations=[self.row]))
            data = {"operation_list": dict(page=page), "box_activity_get": dict(activity=page)}[name]
        return SimpleNamespace(structured=data)


class UnknownEvidenceTests(unittest.TestCase):
    def test_only_matching_snapshots_change_unknown_navigation(self):
        for released, expected in ((True, "READ_EVIDENCE"), (False, "INSPECT_UNKNOWN")):
            result = receipt.classify_next(view(released), ORIGINAL)
            self.assertEqual(result["action"], expected)
            self.assertFalse(result["retry"] or result["dispatch"])
        for override in (dict(recovery_snapshot_matches_operation=False), dict(diagnostic={"next_action": {}})):
            self.assertEqual(receipt.classify_next({**view(), **override})["action"], "POLL_ORIGINAL")
        with self.assertRaises(ValueError):
            receipt.classify_next(dict(view(), operation_id=UNLOCK))

    def test_history_hint_is_not_evidence(self):
        saved = Saved()
        page = activity.classify(dict(operations=[saved.row], attention_complete=True))
        self.assertEqual(page["verdict"], "OPEN")
        self.assertEqual(page["unknown_history"][0]["claim_protection"], UNVERIFIED)
        evidence = dict(activity=dict(evidence=saved.evidence, next_cursor="more"))
        result = activity.classify(evidence)
        self.assertEqual(result["unknown_history"][0]["claim_protection"], RELEASED)
        self.assertEqual(result["verdict"], "INCOMPLETE")
        self.assertFalse(result["absence_certified"])
        saved.evidence["limitations"] = []
        self.assertEqual(activity.classify(evidence)["verdict"], "BLOCKED")

    def test_no_substitution_for_interrupted_exec(self):
        self.assertEqual(require_interrupted(view(False), ORIGINAL, BOX)["operation_id"], ORIGINAL)
        for sample, oid, box in ((view(), ORIGINAL, BOX), (view(False), UNLOCK, BOX),
                                 (view(False), ORIGINAL, "other")):
            with self.assertRaises(ValueError):
                require_interrupted(sample, oid, box)

    def test_wait_requires_exact_terminal_original(self):
        saved = Saved()
        self.assertEqual(wait_operation(saved, ORIGINAL), saved.original)
        with self.assertRaisesRegex(ValueError, "terminal receipt"):
            wait_operation(saved, ORIGINAL, seconds=0)
        saved.original["operation"]["operation_id"] = UNLOCK
        with self.assertRaisesRegex(ValueError, "different original"):
            wait_operation(saved, ORIGINAL)

    def test_positive_history_across_empty_first_pages(self):
        def check(saved):
            require_released_history(saved, ORIGINAL, "fixture", unlock_id=UNLOCK,
                                     box_id=BOX, replay=view()["operation"])

        check(Saved())
        for tamper in (lambda s: s.evidence.update(limitations=[]),
                       lambda s: s.row.pop("next_action"),
                       lambda s: s.original.pop("diagnostic"),
                       lambda s: s.link.update(original_operation_id=UNLOCK),
                       lambda s: s.original["recovery_navigation"].update(claim_protection=RETAINED)):
            saved = Saved()
            tamper(saved)
            with self.assertRaises(ValueError):
                check(saved)
        saved = Saved()
        saved.repeat_cursor = True
        with self.assertRaises(MCPProtocolError):
            check(saved)

    def test_guest_exit_is_independent(self):
        for value in (None, False, 1, 0):
            sample = dict(operation=dict(operation_id=ORIGINAL, action="box_exec", state="SUCCEEDED",
                                         next_action={"kind": "READ_OUTPUT"}),
                          diagnostic={"guest_exit_code": value})
            success = type(value) is int and value == 0
            self.assertIs(receipt.classify_next(sample)["guest_success"], success)
            if success:
                require_succeeded(sample, "follow-up")
            else:
                with self.assertRaises(ValueError):
                    require_succeeded(sample, "follow-up")

    def test_begin_success_is_not_commit(self):
        for stage, blocked, expected in (
                ("UNKNOWN", "EFFECT_UNVERIFIED", "PARK_UNKNOWN"),
                ("OPEN", "RANGE_PENDING", "POLL_ORIGINAL"),
                ("OPEN", "TRANSFER_EXPIRED", "STOP_ORIGINAL"),
                ("OPEN", "AWAITING_COMMIT", "COMMIT_ORIGINAL"),
                ("FINALIZING", "FINAL_OPERATION_PENDING", "POLL_ORIGINAL"),
                ("ABORTED", "STAGE_RELEASED", "STOP_TERMINAL"),
                ("COMMITTED", "STAGE_RELEASED", "VERIFY_DEST")):
            progress = dict(transfer_id=ORIGINAL, state=stage, blocked_reason=blocked,
                            snapshot_matches_operation=True, stage_released=blocked == "STAGE_RELEASED")
            sample = dict(operation_id=ORIGINAL, state="SUCCEEDED", transfer_progress=progress)
            self.assertEqual(receipt.classify_transfer(sample)["action"], expected)
            progress["snapshot_matches_operation"] = False
            self.assertEqual(receipt.classify_transfer(sample)["action"], "POLL_ORIGINAL")

    def test_resume_needs_matching_progress(self):
        progress = dict(transfer_id=ORIGINAL, state="OPEN", verified_prefix_bytes=8,
                        next_range=dict(offset=8, length=8))
        sample = dict(operation_id=ORIGINAL, state="SUCCEEDED", transfer_progress=progress)
        self.assertEqual(receipt.classify_transfer(sample)["action"], "POLL_ORIGINAL")
        progress["snapshot_matches_operation"] = True
        self.assertEqual(receipt.classify_transfer(sample)["action"], "RESUME_ORIGINAL")
        progress["next_range"]["offset"] = 0
        with self.assertRaises(ValueError):
            receipt.classify_transfer(sample)
