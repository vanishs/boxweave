#!/usr/bin/env python3
"""Read-only candidate capacity parity on independently installed CI fixtures."""
import json
import subprocess
import time

def level(limit, remaining):
    return "EXHAUSTED" if not remaining else "LOW" if remaining*5<=limit else "AVAILABLE"

def check(status, doctor, scoped):
    for key in ("project_capacity","address_capacity"):
        assert key in status and key in doctor, (key, status.get("address_capacity_status"), doctor.get("address_capacity_status"))
        assert status[key]==doctor[key],(key,status[key],doctor[key])
    a=status["address_capacity"]
    assert a["ipv4_prefix"] and a["blocked_ipv4"]+a["remaining_ipv4_upper_bound"]==a["nominal_ipv4"],a
    assert a["durable_held_ipv4"]+a["native_only_blocked_ipv4"]==a["blocked_ipv4"],a
    assert a["level"]==level(a["nominal_ipv4"],a["remaining_ipv4_upper_bound"]),a
    p=status["project_capacity"]
    assert p["remaining"]==max(0,p["limit"]-p["owned"]-p["pending_creates"])
    assert p["level"]==level(p["limit"],p["remaining"])
    if scoped:
        for key in ("scoped_identity_capacity","scoped_peer_capacity"):
            assert status[key]==doctor[key],(key,status[key],doctor[key])
        i=status["scoped_identity_capacity"];g=status["scoped_peer_capacity"]
        assert i["remaining_new_identities"]==i["limit"]-i["retired"]-i["owned"]-i["pending_creates"],i
        assert i["level"]==level(i["limit"],i["remaining_new_identities"])
        assert g["retained_directions"]==g["active_directions"]+g["revoked_directions"]+g["pending_or_unknown"],g
        assert g["remaining_directions"]==g["direction_limit"]-g["retained_directions"],g
        assert g["direction_level"]==level(g["direction_limit"],g["remaining_directions"])
        assert g["reserved_revoke_events"]==g["active_directions"],g
        assert g["remaining_grant_events_upper_bound"]==max(0,(g["history_limit"]-g["completed_ledger_events"]-g["active_directions"])//2),g
        assert g["grant_history_level"]==level(g["history_limit"]//2,g["remaining_grant_events_upper_bound"])
        r=doctor["diagnostic"]["root_policy"]
        assert r["state"]=="OBSERVED" and r["kernel_guard"]=="OBSERVED"
        assert r["remaining_grant_events_upper_bound"]==g["remaining_grant_events_upper_bound"],(r,g)
    else:
        assert "scoped_identity_capacity" not in status and "scoped_peer_capacity" not in status

def address_observation(value, *, doctor=False):
    """Classify only the documented fail-closed absence, never a mismatch."""
    state = value.get("address_capacity_status")
    if "address_capacity" in value:
        assert state in ("OBSERVED", "EXHAUSTED"), state
        assert isinstance(value["address_capacity"], dict), state
        return "OBSERVED"
    assert state == "UNVERIFIED", ("missing address capacity without explicit uncertainty", state)
    if doctor:
        source = value["diagnostic"]["address_capacity"]
        assert source["state"] == "UNVERIFIED", source
        assert source["reason"] in ("LEDGER_EPOCH_CHANGED", "ADDRESS_CAPACITY_NOT_OBSERVED"), source
        return source["reason"]
    return "UNVERIFIED"


def live_check(c, project, expected_owned, expected_retired):
    # A terminal Delete does not establish an atomic native/SQLite/Doctor
    # observation. The product deliberately omits capacity if its bounded
    # read cannot prove the epoch. Re-observe only that explicit uncertainty;
    # never replay a mutation or retry a contradictory observed capacity.
    for attempt in range(1, 6):
        status = c.host_status()
        observed = subprocess.run(
            ["/usr/local/bin/boxweave", "doctor", "-project", project],
            text=True, timeout=60, capture_output=True)
        doctor = json.loads(observed.stdout)
        if observed.returncode:
            # Preserve the original failure and bounded redacted reasons.
            # check_output previously discarded Doctor's JSON on exit 1.
            d = doctor.get("diagnostic", {})
            installation = d.get("installation", {})
            print("PR188_H4B_DOCTOR_NOT_READY=" + json.dumps({
                "schema_version": doctor.get("schema_version"),
                "mcp_ready": doctor.get("mcp_ready"),
                "sources": {k: {field: d.get(k, {}).get(field) for field in ("state", "reason")}
                            for k in ("database", "native", "mcp", "address_capacity", "root_policy")},
                "installation": {k: installation.get(k) for k in (
                    "mode", "runtime", "manifest", "installed_identity", "root_proof",
                    "guard_unit", "lifecycle_unit", "service_unit", "reason")},
                "issues": [{k: item.get(k) for k in ("domain", "code", "classification")}
                           for item in d.get("issues", [])],
            }, sort_keys=True), flush=True)
            observed.check_returncode()
        assert status["ready"] and doctor["ready"], "controller not ready"
        mcp_state = address_observation(status)
        doctor_state = address_observation(doctor, doctor=True)
        # Independent durable evidence must already agree with the exact
        # lifecycle outcome even when address observation is unavailable.
        for key in ("project_capacity", "scoped_identity_capacity", "scoped_peer_capacity"):
            assert status[key] == doctor[key], (key, status[key], doctor[key])
        i = status["scoped_identity_capacity"]
        assert i["owned"] == expected_owned and i["retired"] == expected_retired, i
        for value, observed in ((status, mcp_state), (doctor, doctor_state)):
            if observed == "OBSERVED":
                a = value["address_capacity"]
                assert a["durable_held_ipv4"] == expected_owned + expected_retired, a
        if mcp_state == doctor_state == "OBSERVED":
            check(status, doctor, True)
            return status
        print("PR188_H4B_ADDRESS_OBSERVATION_UNVERIFIED"
              f" attempt={attempt} mcp={mcp_state} doctor={doctor_state}", flush=True)
        if attempt < 5:
            time.sleep(1)
    raise AssertionError("address capacity still unverified after five independent read-only observations")
