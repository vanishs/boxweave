import copy
import unittest
from unittest import mock

import uninstall_core as u


class ScopedDrainPlanTests(unittest.TestCase):
    def setUp(self):
        self.a = "11111111-1111-4111-8111-111111111111"
        self.b = "22222222-2222-4222-8222-222222222222"
        self.scope = {"boxes": [{"uuid": x, "incarnation": x, "name": n,
                                 "create_proof": True, "binding_state": "PINNED"}
                                for x, n in ((self.a, "a"), (self.b, "b"))],
                      "retired": [],
                      "peers": [{"source": self.a, "source_incarnation": self.a,
                                 "target": self.b, "target_incarnation": self.b,
                                 "state": "CONFIRMED", "last_verified_original": "a" * 32}],
                      "forwards": [{"box": self.a, "incarnation": self.a,
                                    "state": "CONFIRMED", "id": "b" * 32}],
                      "power": {self.a: "Running", self.b: "Stopped"}}

    def test_root_inventory_scopes_foreign_and_refuses_conflicts_before_dispatch(self):
        import json
        for b in self.scope["boxes"]:
            b["acl"] = "bw-peer-" + b["name"]
        acls = [{"name": "bw-peer-quarantine"}] + [{"name": b["acl"]} for b in self.scope["boxes"]]
        instances = [{"project": "user-1001", "name": b["name"],
                      "config": {"volatile.uuid": b["uuid"]}, "expanded_devices": {}}
                     for b in self.scope["boxes"]]

        def response(a, i):
            return [(json.dumps(a), 0), (json.dumps(i), 0)]

        foreign = {"project": "other", "name": "foreign", "config": {"volatile.uuid": "f" * 36},
                   "expanded_devices": {"eth0": {"type": "nic", "network": "other-bridge"}}}
        with mock.patch.object(u, "command", side_effect=response(acls, instances)):
            u.scoped_drain_global_inventory("user-1001", self.scope)
        with mock.patch.object(u, "command", side_effect=response(
                acls + [{"name": "foreign"}], instances + [foreign])):
            u.scoped_drain_global_inventory("user-1001", self.scope)
        with mock.patch.object(u, "command", side_effect=response(
                acls + [{"name": "bw-unowned"}], instances)) as call:
            with self.assertRaisesRegex(u.UninstallError, "ACL_INVENTORY_NOT_EXCLUSIVE"):
                u.scoped_drain_global_inventory("user-1001", self.scope)
            self.assertEqual(call.call_count, 1)
        for conflict in (
                dict(foreign, config={"volatile.uuid": self.scope["boxes"][0]["uuid"]}),
                dict(foreign, expanded_devices={"eth0": {"type": "nic", "parent": "incusbr-1001"}})):
            with mock.patch.object(u, "command", side_effect=response(acls, instances + [conflict])):
                with self.assertRaisesRegex(u.UninstallError, "DRAIN_FOREIGN_SCOPE_CONFLICT"):
                    u.scoped_drain_global_inventory("user-1001", self.scope)
        with mock.patch.object(u, "command", side_effect=response(acls, instances + [{"project": "foreign"}])):
            with self.assertRaisesRegex(u.UninstallError, "INSTANCE_INVENTORY_UNVERIFIED"):
                u.scoped_drain_global_inventory("user-1001", self.scope)
        with mock.patch.object(u, "command", side_effect=response(acls, instances[:-1])):
            with self.assertRaisesRegex(u.UninstallError, "INSTANCE_INVENTORY_NOT_EXCLUSIVE"):
                u.scoped_drain_global_inventory("user-1001", self.scope)

    def test_capture_requires_supported_schema_and_settled_originals(self):
        # Read-only capture with synthetic observer inputs; no host calls.
        from contextlib import ExitStack
        from types import SimpleNamespace

        digest = "a" * 64
        local = {key: {"state": "ABSENT"} for key in (
            "backup", "scriptlet", "legacy_root_operations", "scoped_fence",
            "purge_fence", "audit")}
        local["state"] = {"state": "OBSERVED", "files": [
            {"name": name, "identity": {}, "safe": True}
            for name in ("ledger.sqlite", "install-manifest.json", u.SERVE_LOCK_NAME)]}
        local["scoped_journal"] = {"tree": {"sha256": digest}}
        report = {
            "coverage": "BOUNDED_SOURCES_OBSERVED",
            "ledger_observation_sha256": digest,
            "installation": {"adapter": "EXACT_RUNNING_OBSERVER_BINARY",
                "mode": "SCOPED_V2", "identity": {"static_contract": "VERIFIED",
                    "service_unit": "ACTIVE", "runtime": "VERIFIED",
                    "guard_unit": "ACTIVE", "lifecycle_unit": "ACTIVE"},
                "installed_sha256": digest, "manifest_sha256": digest,
                "unit_sha256": digest, "preimage": {"sha256": digest}},
            "native": {"base_acl_config": "RECORDED_PREIMAGE_MATCH",
                "bridge_config": "RECORDED_PREIMAGE_MATCH",
                "evidence": {"sha256": digest}}}
        patches = {
            "machine_sha": digest, "maintenance_local_inventory": local,
            "maintenance_observe": report, "maintenance_preview": {"blockers": []},
            "scoped_drain_scope": self.scope, "scoped_drain_global_inventory": None,
            "inspect_exec_archive": {}, "scoped_effective_reviews": {},
            "scoped_units": {}, "scoped_incus_active": 123, "command": ("", 0)}
        for active in (True, False):
            report["installation"]["identity"]["service_unit"] = "ACTIVE" if active else "INACTIVE"
            report["installation"]["identity"]["runtime"] = "VERIFIED" if active else "UNVERIFIED"
            for version, unresolved, expected in ((8, 0, []), (7, 0, ["DRAIN_UNSETTLED_ORIGINALS"]),
                    (9, 0, []), (10, 0, []), (10, 1, ["DRAIN_UNSETTLED_ORIGINALS"]),
                    (11, 0, ["DRAIN_UNSETTLED_ORIGINALS"]), (8, 1, ["DRAIN_UNSETTLED_ORIGINALS"])):
                with self.subTest(active=active, version=version, unresolved=unresolved), ExitStack() as stack:
                    stack.enter_context(mock.patch.object(u.pwd, "getpwnam",
                        return_value=SimpleNamespace(pw_uid=1001)))
                    for name, result in patches.items():
                        stack.enter_context(mock.patch.object(u, name, return_value=result))
                    reader = stack.enter_context(mock.patch.object(u, "inspect_sqlite",
                        return_value={"version": version, "unresolved_operations": unresolved,
                                      "operations": 5, "blockers": []}))
                    capture = u.scoped_drain_capture("user-1001", active, offline_entry=not active)
                    self.assertEqual(capture["blockers"], expected)
                    self.assertTrue(reader.call_args.kwargs["scoped"])
                    self.assertEqual(reader.call_args.kwargs["cold"], not active)

    def test_reviewed_update_history_requires_exact_observer_and_sql_originals(self):
        op = "a" * 32
        history = {"id": op, "box_uuid": self.a, "incarnation": self.a,
                   "action": "box_update", "state": "UNKNOWN",
                   "claim_protection": "REVIEWED_RELEASED", "recorded_claims": 1,
                   "native_receipt": True, "reviewed_contained_update": True,
                   "retirement_scope": "REVIEWED_CONTAINED_UPDATE_HISTORY",
                   "reviewed_update_retirement_sha256": "b" * 64}
        self.assertTrue(u.reviewed_update_retirement_history(history))
        for field, value in (("state", "SUCCEEDED"), ("action", "box_start"),
                             ("claim_protection", "RETAINED"), ("recorded_claims", 2),
                             ("native_receipt", False), ("reviewed_contained_update", False),
                             ("retirement_scope", "UNPROVEN"), ("incarnation", self.b),
                             ("reviewed_update_retirement_sha256", "bad")):
            self.assertFalse(u.reviewed_update_retirement_history(dict(history, **{field: value})))
        scope = dict(self.scope, reviewed_updates=[{"id": op, "box_uuid": self.a, "proof": "b" * 64}])
        sql = {"version": 8, "unresolved_operations": 1,
               "blockers": ["OPERATION_UNKNOWN:" + op + ":native=original"]}
        self.assertEqual(u.scoped_drain_sql_blockers(sql, scope), [])
        self.assertTrue(u.scoped_drain_sql_blockers(sql, self.scope))
        for change in ({"unresolved_operations": 2}, {"version": 7},
                       {"blockers": ["OPERATION_UNKNOWN:" + op + ":native=unverified"]},
                       {"blockers": []}, {"blockers": sql["blockers"] + ["exec_output_gc_NOT_RELEASED:1"]}):
            self.assertTrue(u.scoped_drain_sql_blockers(dict(sql, **change), scope))
        retired = {"version": 8, "unresolved_operations": 0, "blockers": [],
                   "historical_released_other": [[op, self.a, "c" * 32, 1, "d" * 64, "box_update"]]}
        self.assertEqual(u.scoped_drain_sql_blockers(retired, scope), [])
        self.assertTrue(u.scoped_drain_sql_blockers(dict(retired, historical_released_other=[]), scope))

    def test_typed_local_history_missing_ack_requires_typed_schema_and_exact_observer(self):
        op = "a" * 32
        history = {"id": op, "box_uuid": self.a, "incarnation": self.a,
                   "action": "box_restart", "state": "UNKNOWN",
                   "claim_protection": "REVIEWED_RELEASED", "recorded_claims": 1,
                   "native_receipt": False, "reviewed_local_closure": True,
                   "retirement_scope": "REVIEWED_CONTAINED_LOCAL_HISTORY",
                   "reviewed_local_retirement_sha256": "b" * 64}
        self.assertTrue(u.reviewed_local_retirement_history(history))
        for field, value in (("reviewed_local_closure", False), ("claim_protection", "RETAINED"),
                             ("recorded_claims", 2), ("action", "box_peer_set"),
                             ("incarnation", self.b), ("reviewed_local_retirement_sha256", "bad")):
            self.assertFalse(u.reviewed_local_retirement_history(dict(history, **{field: value})))
        scope = dict(self.scope, reviewed_updates=[{"id": op, "box_uuid": self.a,
                                                    "proof": "b" * 64, "typed_local": True}])
        sql = {"version": 9, "unresolved_operations": 1,
               "blockers": ["OPERATION_UNKNOWN:" + op + ":native=unverified"]}
        self.assertEqual(u.scoped_drain_sql_blockers(sql, scope), [])
        self.assertTrue(u.scoped_drain_sql_blockers(dict(sql, version=8), scope))
        self.assertTrue(u.scoped_drain_sql_blockers(sql, self.scope))
        self.assertTrue(u.scoped_drain_sql_blockers(dict(sql, unresolved_operations=2), scope))
        retired = {"version": 9, "unresolved_operations": 0, "blockers": [],
                   "historical_released_other": [[op, self.a, "c" * 32, 1, "d" * 64, "box_restart"]]}
        self.assertEqual(u.scoped_drain_sql_blockers(retired, scope), [])
        for version in (9, 10):
            self.assertEqual(u.scoped_drain_sql_blockers(dict(sql, version=version), scope), [])
            self.assertTrue(u.scoped_drain_sql_blockers(dict(sql, version=version), self.scope))
            self.assertEqual(u.scoped_drain_sql_blockers(dict(retired, version=version), scope), [])
        self.assertTrue(u.scoped_drain_sql_blockers(dict(sql, version=11), scope))

    def test_unlocked_unknown_peer_and_forward_leave_drain_scope(self):
        op = "c" * 32
        report = {
            "ledger": {
                "boxes": self.scope["boxes"],
                "retired_boxes": [],
                "peers": [dict(self.scope["peers"][0], state="UNKNOWN", original=op)],
                "forwards": [dict(self.scope["forwards"][0], state="UNKNOWN", original=op)],
                "nonterminal_or_unknown_originals": [{
                    "id": op, "box_uuid": self.a, "state": "UNKNOWN",
                    "claim_protection": "REVIEWED_RELEASED",
                }],
            },
            "native": {"owned_power": self.scope["power"]},
        }
        scope = u.scoped_drain_scope(report)
        self.assertEqual(scope["peers"], [])
        self.assertEqual(scope["forwards"], [])
        self.assertEqual(scope["reviewed_updates"][0]["proof"], "UNKNOWN_UNLOCKED")

    def test_offline_plan_binds_stopped_entry_and_original_scope(self):
        capture = {"scope": self.scope, "immutable": {"host": "h"},
                   "witness": {"ledger": "a"}, "blockers": []}
        with mock.patch.object(u.os.path, "lexists", return_value=False), \
                mock.patch.object(u, "machine_sha", return_value="a" * 64), \
                mock.patch.object(u, "scoped_inactive") as inactive, \
                mock.patch.object(u, "scoped_incus_active"), \
                mock.patch.object(u, "scoped_drain_capture", side_effect=lambda *args, **kwargs: copy.deepcopy(capture)) as read:
            offline = u.scoped_drain_plan("user-1001", offline=True)
            self.assertTrue(offline["ready"])
            self.assertIs(offline["offline_entry"], True)
            self.assertEqual(read.call_args.args[1], False)
            self.assertEqual(inactive.call_count, 2)
            normal = u.scoped_drain_plan("user-1001")
            self.assertTrue(normal["ready"])
            self.assertNotIn("offline_entry", normal)
            self.assertNotEqual(offline["review_sha256"], normal["review_sha256"])
            self.assertEqual(offline["steps"], normal["steps"])

    def test_offline_entry_refuses_active_or_unverified_controller(self):
        with mock.patch.object(u.os.path, "lexists", return_value=False), \
                mock.patch.object(u, "scoped_inactive", side_effect=u.UninstallError("not inactive")), \
                mock.patch.object(u, "scoped_drain_capture") as read:
            with self.assertRaisesRegex(u.UninstallError, "not inactive"):
                u.scoped_drain_plan("user-1001", offline=True)
            read.assert_not_called()

    def test_offline_resume_does_not_adopt_normal_receipt_or_stop_restarted_controller(self):
        record = {"project": "user-1001", "phase": "APPROVED", "approved_plan": {}}
        with mock.patch.object(u, "scoped_drain_read", return_value=record), \
                mock.patch.object(u, "scoped_drain_verify") as verify:
            with self.assertRaisesRegex(u.UninstallError, "OFFLINE_ORIGINAL_REQUIRED"):
                u.scoped_drain_resume_preview("user-1001", offline=True)
            verify.assert_not_called()
        record["approved_plan"]["offline_entry"] = True
        with mock.patch.object(u, "scoped_drain_read", return_value=record), \
                mock.patch.object(u, "scoped_inactive", side_effect=u.UninstallError("not inactive")), \
                mock.patch.object(u, "command") as command:
            with self.assertRaisesRegex(u.UninstallError, "not inactive"):
                u.scoped_drain_continue(record)
            command.assert_not_called()

    def test_offline_blockers_remain_no_approval(self):
        capture = {"scope": self.scope, "immutable": {"host": "h"}, "witness": {"ledger": "a"},
                   "blockers": ["DRAIN_UNSETTLED_ORIGINALS", "FOREIGN_LEDGER_SCOPE:ledger"]}
        with mock.patch.object(u.os.path, "lexists", return_value=False), \
                mock.patch.object(u, "machine_sha", return_value="a"*64), \
                mock.patch.object(u, "scoped_inactive"), mock.patch.object(u, "scoped_incus_active"), \
                mock.patch.object(u, "scoped_drain_capture", return_value=capture), \
                mock.patch("builtins.open") as terminal, mock.patch.object(u, "scoped_drain_begin") as begin:
            plan = u.scoped_drain_plan("user-1001", offline=True)
            self.assertFalse(plan["ready"])
            self.assertEqual(plan["blockers"], capture["blockers"])
            with self.assertRaisesRegex(u.UninstallError, "retirement blocked"):
                u.scoped_drain_approve("user-1001", plan, offline=True)
            terminal.assert_not_called()
            begin.assert_not_called()

    def test_offline_approval_rejects_normal_confirmation_and_stale_plan(self):
        import contextlib
        import io
        plan = {"ready": True, "offline_entry": True}
        for answer, error in (("REMOVE SCOPED user-1001", "OPERATOR_APPROVAL_REQUIRED"),
                              ("REMOVE SCOPED OFFLINE user-1001", "changed after approval")):
            with self.subTest(answer=answer), \
                    mock.patch("builtins.open", side_effect=[io.StringIO(answer+"\n"), io.StringIO()]), \
                    mock.patch.object(u, "scoped_lock", side_effect=lambda _: contextlib.nullcontext()), \
                    mock.patch.object(u, "scoped_drain_plan", return_value={**plan, "ready": False}), \
                    mock.patch.object(u, "scoped_drain_begin") as begin:
                with self.assertRaisesRegex(u.UninstallError, error):
                    u.scoped_drain_approve("user-1001", plan, offline=True)
                begin.assert_not_called()

    def test_explicit_review_drain_and_resume_share_locked_recheck(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        project = "user-1001"
        for resume in (False, True):
            for offline in (False, True):
                action = ("offline-" if offline else "") + ("resume" if resume else "full")
                snapshot = {"ready": True, "project": project, "review_sha256": "a" * 64}
                if offline:
                    snapshot["offline_entry"] = True
                with mock.patch.object(u.os, "geteuid", return_value=0), \
                        mock.patch.object(u, "machine_sha", return_value="b" * 64), \
                        mock.patch.object(u, "lifecycle_terminal_approval") as tty, \
                        mock.patch.object(u, "scoped_lock", side_effect=lambda _: nullcontext()), \
                        mock.patch.object(u, "scoped_drain_plan", return_value=snapshot) as plan, \
                        mock.patch.object(u, "scoped_drain_resume_preview", return_value=snapshot) as preview, \
                        mock.patch.object(u, "scoped_drain_begin", return_value={"original": "begin"}) as begin, \
                        mock.patch.object(u, "scoped_drain_read", return_value={"original": "resume"}) as read, \
                        mock.patch.object(u, "scoped_drain_continue", return_value={"status": "COMPLETE"}) as go:
                    view = u.lifecycle_review_view(project, action, snapshot)
                    approval = SimpleNamespace(approve_local=True, project=project,
                        confirm_host_sha256=view["host_machine_id_sha256"],
                        confirm_review_sha256=view["review_sha256"],
                        expect_snapshot_sha256=view["snapshot_sha256"])
                    current = preview if resume else plan
                    current.return_value = {**snapshot, "ready": False}
                    with self.assertRaisesRegex(u.UninstallError, "changed after approval"):
                        u.scoped_drain_approve(project, snapshot, resume=resume, offline=offline, approval=approval)
                    go.assert_not_called()
                    begin.assert_not_called()
                    read.assert_not_called()
                    current.return_value = snapshot
                    self.assertEqual(u.scoped_drain_approve(project, snapshot, resume=resume, offline=offline,
                                                           approval=approval), {"status": "COMPLETE"})
                    go.assert_called_once_with({"original": "resume" if resume else "begin"})
                    tty.assert_not_called()

    def test_exact_dependency_order(self):
        steps = u.scoped_drain_steps(self.scope)
        self.assertEqual([s["action"] for s in steps],
                         ["box_peer_set", "endpoint_forward_delete", "box_stop",
                          "box_delete", "box_stop", "box_delete"])
        self.assertEqual(steps[0]["target"], self.b)
        self.assertEqual(steps[1]["forward"], "b" * 32)

    def test_uncertain_dependencies_and_mismatched_incarnation_refused(self):
        for field, key, val in (("peers", "state", "UNKNOWN"),
                                ("forwards", "incarnation", self.b),
                                ("boxes", "create_proof", False)):
            bad = copy.deepcopy(self.scope)
            bad[field][0][key] = val
            with self.assertRaises(u.UninstallError):
                u.scoped_drain_steps(bad)

    def test_prefix_preserves_unrelated_identity(self):
        rec = {"approved_plan": {"capture": {"scope": self.scope}},
               "steps": u.scoped_drain_steps(self.scope), "completed": [
                   {"id": "1"*32}, {"id": "2"*32}, {"id": "3"*32}]}
        after = u.scoped_drain_expected(rec, {"id": "4"*32})
        self.assertEqual(after["boxes"], [self.scope["boxes"][1]])
        self.assertEqual(after["retired"][0]["uuid"], self.a)
        self.assertEqual(after["retired"][0]["delete_original"], "4"*32)
        self.assertEqual(after["power"], {self.b: "Stopped"})
        self.assertEqual(after["peers"], [])
        self.assertEqual(after["forwards"], [])

    def test_original_unknown_cannot_be_used_as_success(self):
        rec = {"steps": [{"action": "box_stop", "box": self.a}],
               "index": 0, "actor": {"id": "c"*32}}
        original = {"found": True, "receipt": {"state": "UNKNOWN", "action": "box_stop",
                    "box_uuid": self.a, "incarnation": self.a,
                    "work_ref": "scoped-drain-"+"c"*32, "operation_id": "d"*32}}
        import json
        with mock.patch.object(u, "command", return_value=(json.dumps(original), 1)) as call:
            with self.assertRaisesRegex(u.UninstallError, "UNSETTLED"):
                u.scoped_drain_call(rec, True)
            self.assertEqual(call.call_count, 1)

    def test_exact_original_read_only(self):
        rec = {"steps": [{"action": "box_stop", "box": self.a}],
               "index": 0, "actor": {"id": "c"*32}}
        import json
        receipt = {"found": True, "receipt": {"state": "SUCCEEDED", "action": "box_stop",
                    "box_uuid": self.a, "incarnation": self.a,
                    "work_ref": "scoped-drain-"+"c"*32, "operation_id": "d"*32}}
        with mock.patch.object(u, "command", return_value=(json.dumps(receipt), 0)) as call:
            self.assertEqual(u.scoped_drain_call(rec, True), {"id": "d"*32})
            self.assertIn("--read-only", call.call_args.args[0])
            self.assertEqual(call.call_count, 1)

    def test_predispatch_blocker_is_preserved_in_probe_and_apply(self):
        import json
        rec = {"steps": [{"action": "box_stop", "box": self.a}],
               "index": 0, "actor": {"id": "c"*32}}
        for probe in (True, False):
            for blocker in ("SCOPED_DRAIN_CURRENT_PROOF_UNVERIFIED",
                            "SCOPED_DRAIN_EFFECTIVE_UNIT_UNVERIFIED",
                            "SCOPED_DRAIN_CONTROLLER_PROTECTION_DRIFT",
                            "SCOPED_DRAIN_APPROVED_POLICY_DRIFT"):
                with self.subTest(probe=probe, blocker=blocker), mock.patch.object(
                        u, "command", return_value=(json.dumps({"found": False, "blocker": blocker}), 1)) as call:
                    with self.assertRaisesRegex(u.UninstallError, blocker):
                        u.scoped_drain_call(rec, probe)
                    self.assertEqual(call.call_count, 1)
        for response, code in (({"found": False, "blocker":"SCOPED_DRAIN_EFFECTIVE_UNIT_UNVERIFIED"}, 0),
                               ({"found": False, "blocker":"not a typed blocker"},1),
                               ({"found": True, "blocker":"SCOPED_DRAIN_EFFECTIVE_UNIT_UNVERIFIED"},1)):
            with mock.patch.object(u, "command", return_value=(json.dumps(response), code)):
                with self.assertRaises(u.UninstallError):
                    u.scoped_drain_call(rec, True)

    def test_drift_blocks_next_effect(self):
        rec = {"project": "user-1001", "approved_plan": {"capture": {"immutable": {"host": "h"},
                "scope": self.scope}}, "steps": u.scoped_drain_steps(self.scope),
                "completed": [], "last_witness": {"ledger": "a"}}
        fresh = {"blockers": [], "immutable": {"host": "h"},
                 "scope": self.scope, "witness": {"ledger": "b"}}
        with mock.patch.object(u, "scoped_drain_capture", return_value=fresh):
            with self.assertRaisesRegex(u.UninstallError, "WITNESS_DRIFT"):
                u.scoped_drain_verify(rec)


if __name__ == "__main__":
    unittest.main()
