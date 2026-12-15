"""Capacity acceptance fixture: explicit uncertainty is not a PASS."""
import copy
import json
import subprocess
import unittest
from unittest.mock import Mock, patch

import pr188_h4b_installed as h4b


def observed():
    data = {
        "ready": True, "address_capacity_status": "OBSERVED",
        "project_capacity": {"limit": 1024, "owned": 0, "pending_creates": 0,
                             "remaining": 1024, "level": "AVAILABLE"},
        "address_capacity": {"ipv4_prefix": "10.0.0.1/21", "nominal_ipv4": 2045,
                             "blocked_ipv4": 2, "remaining_ipv4_upper_bound": 2043,
                             "durable_held_ipv4": 2, "native_only_blocked_ipv4": 0,
                             "level": "AVAILABLE"},
        "scoped_identity_capacity": {"limit": 8192, "owned": 0, "retired": 2,
                                     "pending_creates": 0, "remaining_new_identities": 8190,
                                     "level": "AVAILABLE"},
        "scoped_peer_capacity": {"retained_directions": 0, "active_directions": 0,
                                 "revoked_directions": 0, "pending_or_unknown": 0,
                                 "remaining_directions": 32, "direction_limit": 32,
                                 "direction_level": "AVAILABLE", "reserved_revoke_events": 0,
                                 "history_limit": 8192, "completed_ledger_events": 0,
                                 "remaining_grant_events_upper_bound": 4096,
                                 "grant_history_level": "AVAILABLE"},
    }
    doctor = copy.deepcopy(data)
    doctor["diagnostic"] = {
        "root_policy": {"state": "OBSERVED", "kernel_guard": "OBSERVED",
                        "remaining_grant_events_upper_bound": 4096},
        "address_capacity": {"state": "OBSERVED", "reason": "IPV4_UPPER_BOUND_NOT_ALLOCATION_PROOF"},
    }
    return data, doctor


def missing(value, reason="LEDGER_EPOCH_CHANGED"):
    result = copy.deepcopy(value)
    del result["address_capacity"]
    result["address_capacity_status"] = "UNVERIFIED"
    if "diagnostic" in result:
        result["diagnostic"]["address_capacity"] = {"state": "UNVERIFIED", "reason": reason}
    return result


class CapacityObservation(unittest.TestCase):
    def invoke(self, pairs, passes=True):
        c = Mock()
        c.host_status.side_effect = [status for status, _ in pairs]
        with patch.object(h4b.subprocess, "run",
                          side_effect=[subprocess.CompletedProcess([], 0, json.dumps(doctor), "")
                                       for _, doctor in pairs]) as read, \
                patch.object(h4b.time, "sleep") as sleep:
            if passes:
                self.assertEqual(h4b.live_check(c, "user-1001", 0, 2), pairs[-1][0])
            else:
                with self.assertRaises(AssertionError):
                    h4b.live_check(c, "user-1001", 0, 2)
        self.assertEqual(read.call_count, c.host_status.call_count)
        self.assertEqual(read.call_count, len(pairs))
        self.assertEqual(sleep.call_count, len(pairs) - 1)

    def test_doctor_not_ready_is_preserved_without_retry(self):
        status, doctor = observed()
        doctor["ready"] = False
        doctor["diagnostic"]["issues"] = [{"domain": "native", "code": "UNVERIFIED",
                                           "classification": "BLOCKER", "detail": "private"}]
        c = Mock()
        c.host_status.return_value = status
        result = subprocess.CompletedProcess([], 1, json.dumps(doctor), "")
        with patch.object(h4b.subprocess, "run", return_value=result) as read, \
                patch.object(h4b.time, "sleep") as sleep, \
                patch("builtins.print") as log:
            with self.assertRaises(subprocess.CalledProcessError):
                h4b.live_check(c, "user-1001", 0, 2)
        read.assert_called_once()
        sleep.assert_not_called()
        line = log.call_args.args[0]
        self.assertIn("PR188_H4B_DOCTOR_NOT_READY=", line)
        self.assertIn("UNVERIFIED", line)
        self.assertNotIn("private", line)

    def test_initial_observed_pair(self):
        self.invoke([observed()])

    def test_explicit_unverified_then_observed(self):
        mcp, doctor = observed()
        self.invoke([(mcp, missing(doctor)), (missing(mcp), doctor), observed()])
        self.invoke([(mcp, missing(doctor, "ADDRESS_CAPACITY_NOT_OBSERVED")), observed()])

    def test_persistent_unverified_is_failure(self):
        mcp, doctor = observed()
        self.invoke([(mcp, missing(doctor))] * 5, passes=False)

    def test_malformed_or_contradictory_observation_is_not_retried(self):
        mcp, doctor = observed()
        bad = missing(doctor)
        del bad["address_capacity_status"]
        self.invoke([(mcp, bad)], passes=False)
        bad = missing(doctor, "UNKNOWN_REASON")
        self.invoke([(mcp, bad)], passes=False)
        bad = copy.deepcopy(doctor)
        bad["address_capacity"]["native_only_blocked_ipv4"] = 1
        self.invoke([(mcp, bad)], passes=False)
        bad = missing(doctor)
        bad["scoped_identity_capacity"]["retired"] = 1
        self.invoke([(mcp, bad)], passes=False)
        bad = copy.deepcopy(mcp)
        bad["address_capacity"]["durable_held_ipv4"] = 1
        self.invoke([(bad, missing(doctor))], passes=False)


if __name__ == "__main__":
    unittest.main()
