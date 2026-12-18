#!/usr/bin/env python3
"""Negative/positive cases for R3 bridge-port lab acceptance (Ka 7830983904)."""
from __future__ import annotations

import unittest

from pr304_r3_bridge_port_lab_lib import (
    assert_brif_diff_exactly_foreign,
    assert_brif_matches_owned,
    classify_ready_refuse_create,
    classify_start_with_foreign,
    kernel_guard_tables_present,
    owned_active_host_ports_from_instances,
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

    def test_start_succeeded_needs_kernel_evidence(self):
        got = classify_start_with_foreign(state="SUCCEEDED", kernel_guard_present=False)
        self.assertFalse(got["pass"])
        got2 = classify_start_with_foreign(state="SUCCEEDED", kernel_guard_present=True)
        self.assertTrue(got2["pass"])
        self.assertEqual(got2["verdict"], "PASS_KERNEL_INDEPENDENT")

    def test_kernel_guard_detects_bw_lan_table(self):
        text = "table bridge bw_pg_06fe\ntable inet bw_lan_06fe7546881abc2d\n"
        self.assertTrue(kernel_guard_tables_present(text))
        self.assertFalse(kernel_guard_tables_present("table inet incus\n"))


if __name__ == "__main__":
    unittest.main()
