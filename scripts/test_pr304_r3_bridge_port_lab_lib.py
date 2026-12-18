#!/usr/bin/env python3
"""Negative/positive cases for R3 bridge-port lab acceptance (Ka 7830983904)."""
from __future__ import annotations

import unittest

from pr304_r3_bridge_port_lab_lib import (
    assert_brif_diff_exactly_foreign,
    assert_brif_matches_owned,
    classify_create_root_unknown,
    classify_ready_refuse_create,
    classify_start_with_foreign,
    kernel_guard_tables_present,
    owned_active_host_ports_from_instances,
    summarize_owned_nft_rule_readback,
)


class ReadyRefuseClassificationTests(unittest.TestCase):
    def test_unknown_cannot_pass(self):
        got = classify_ready_refuse_create(state="UNKNOWN", operation={"error_class": "X"})
        self.assertFalse(got["pass"])
        self.assertTrue(got["product_fault"])

    def test_mcp_tool_error_cannot_pass(self):
        got = classify_ready_refuse_create(
            mcp_tool_error="MCP tool failed",
            mcp_diagnostic={"code": "UNKNOWN_BLOCKER"},
        )
        self.assertFalse(got["pass"])

    def test_failed_without_brif_attribution_cannot_pass(self):
        got = classify_ready_refuse_create(
            state="FAILED",
            operation={"error_class": "DISK_FULL", "diagnostic": {"message": "no space"}},
        )
        self.assertFalse(got["pass"])

    def test_failed_with_foreign_brif_passes(self):
        got = classify_ready_refuse_create(
            state="FAILED",
            operation={
                "error_class": "READY_REFUSED",
                "diagnostic": {
                    "message": 'foreign or uncertain live owned bridge port "vethR3f1"'
                },
            },
        )
        self.assertTrue(got["pass"])
        self.assertEqual(got["attribution"], "owned_bridge_brif_ready")

    def test_succeeded_cannot_pass_refuse_row(self):
        got = classify_ready_refuse_create(state="SUCCEEDED", operation={})
        self.assertFalse(got["pass"])


class OwnedHostPortTests(unittest.TestCase):
    def _running(self, name: str, host: str, bridge: str = "incusbr-1001"):
        return {
            "name": name,
            "status": "Running",
            "config": {f"volatile.eth0.host_name": host},
            "expanded_devices": {
                "eth0": {"type": "nic", "network": bridge, "nictype": "bridged"},
            },
        }

    def test_empty_active_set_cannot_pass(self):
        with self.assertRaisesRegex(AssertionError, "no active owned"):
            owned_active_host_ports_from_instances(
                [{"name": "a", "status": "Stopped", "config": {}, "expanded_devices": {}}],
                bridge="incusbr-1001",
                project="user-1001",
            )

    def test_device_host_name_fallback_refused(self):
        inst = {
            "name": "a",
            "status": "Running",
            "config": {},  # missing volatile
            "expanded_devices": {
                "eth0": {
                    "type": "nic",
                    "network": "incusbr-1001",
                    "host_name": "vethFAKE0001",
                },
            },
        }
        with self.assertRaisesRegex(AssertionError, "refusing device cfg.host_name"):
            owned_active_host_ports_from_instances(
                [inst], bridge="incusbr-1001", project="user-1001"
            )

    def test_volatile_host_name_ok(self):
        got = owned_active_host_ports_from_instances(
            [self._running("a", "vethOWNED0001")],
            bridge="incusbr-1001",
            project="user-1001",
        )
        self.assertEqual(got["owned_host_ports"], ["vethOWNED0001"])

    def test_list_error_empty_instances_cannot_baseline(self):
        with self.assertRaisesRegex(AssertionError, "no active owned"):
            owned_active_host_ports_from_instances(
                [], bridge="incusbr-1001", project="user-1001"
            )


class BrifDiffTests(unittest.TestCase):
    def test_baseline_mismatch_fails(self):
        with self.assertRaisesRegex(AssertionError, "brif="):
            assert_brif_matches_owned(
                ["vethA", "vethEXTRA"],
                ["vethA"],
                window="baseline",
            )

    def test_empty_owned_baseline_fails(self):
        with self.assertRaisesRegex(AssertionError, "owned set empty"):
            assert_brif_matches_owned([], [], window="baseline")

    def test_foreign_diff_must_be_exact(self):
        with self.assertRaisesRegex(AssertionError, "want exactly"):
            assert_brif_diff_exactly_foreign(
                ["vethA", "vethF", "vethX"],
                ["vethA"],
                foreign="vethF",
                window="attach",
            )

    def test_foreign_diff_ok(self):
        extra = assert_brif_diff_exactly_foreign(
            ["vethA", "vethF"],
            ["vethA"],
            foreign="vethF",
            window="attach",
        )
        self.assertEqual(extra, ["vethF"])


class StartWithForeignTests(unittest.TestCase):
    def test_start_unknown_not_pass(self):
        got = classify_start_with_foreign(state="UNKNOWN")
        self.assertFalse(got["pass"])

    def test_start_succeeded_table_only_is_open_not_pass(self):
        got = classify_start_with_foreign(
            state="SUCCEEDED",
            nft_tables_present=True,
            nft_rule_readback={"inet_drop_rules": 5, "isolation_pass": False},
        )
        self.assertFalse(got["pass"])
        self.assertEqual(got["verdict"], "OPEN")

    def test_start_succeeded_traffic_pass_elevates(self):
        got = classify_start_with_foreign(
            state="SUCCEEDED",
            nft_tables_present=True,
            traffic_isolation={"pass": True},
        )
        self.assertTrue(got["pass"])
        self.assertEqual(got["verdict"], "PASS")

    def test_kernel_guard_detects_bw_lan_table(self):
        text = "table bridge bw_pg_06fe\ntable inet bw_lan_06fe7546881abc2d\n"
        self.assertTrue(kernel_guard_tables_present(text))
        self.assertFalse(kernel_guard_tables_present("table inet incus\n"))

    def test_empty_nft_rules_cannot_isolation_pass(self):
        got = summarize_owned_nft_rule_readback({"nftables": []})
        self.assertTrue(got["empty_or_missing_owned_rules"])
        self.assertFalse(got["isolation_pass"])


class CreateRootUnknownTests(unittest.TestCase):
    def test_unexplained_inventory_not_foreign_refuse(self):
        got = classify_create_root_unknown(
            unknown_reason="VERIFY_CREATE_ROOT_CALL_UNVERIFIED",
            inventory_read_failed_unexplained=True,
        )
        self.assertEqual(got["verdict"], "RETAIN_UNKNOWN")
        self.assertFalse(got["may_converge_failed"])

    def test_no_auto_map_to_failed_without_owner(self):
        got = classify_create_root_unknown(
            unknown_reason="VERIFY_CREATE_ROOT_CALL_UNVERIFIED",
            root_journal_mentions_foreign_brif=True,
            safe_terminal_proved=True,
            pending_native_ops=False,
        )
        self.assertEqual(got["verdict"], "PENDING_SETTLEMENT_SEMANTICS")
        self.assertTrue(got["may_converge_failed"])


if __name__ == "__main__":
    unittest.main()
