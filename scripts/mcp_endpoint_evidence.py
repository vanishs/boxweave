"""Reusable endpoint state oracles for matrix and disposable fault acceptance.

The caller supplies an already authorized client and performs any separately
approved fault injection. These observations never mutate native state,
settle UNKNOWN, or infer ownership from a filesystem path.
"""
from __future__ import annotations

import copy
import errno
import re
import socket

from mcp_endpoint_payload import socket_identity, probe
from bob_fixture_handoff import controller_identity

MANAGED = "/var/lib/boxweave/endpoints/"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def exact_forward(client, box_id, forward_id, *, absent=False):
    require(isinstance(forward_id, str) and re.fullmatch("[0-9a-f]{32}", forward_id),
            "exact Forward original required")
    result = client.call("endpoint_forward_list", {"box_id": box_id, "limit": 50}).structured
    require(not result.get("next_cursor"), "incomplete Forward inventory")
    rows = [r for r in result["forwards"] if r.get("forward_id") == forward_id]
    if absent:
        require(not rows, "Forward still listed")
        return None
    require(len(rows) == 1, "Forward identity missing or ambiguous")
    row = rows[0]
    require(row.get("box_id") == box_id and row.get("incarnation") == box_id,
            "Forward Box identity mismatch")
    listen = row["endpoints"]["listen"]
    if listen["type"] == "unix":
        require(listen == {"type": "unix", "path": MANAGED + forward_id + ".sock"},
                "not a canonical managed listener")
    return row


def snapshot(client, box_id, forward_id, *, local_socket=False):
    identity = controller_identity(client.host_status())
    row = exact_forward(client, box_id, forward_id)
    listen = row["endpoints"]["listen"]
    observed = None
    if local_socket and listen["type"] == "unix":
        observed = socket_identity(listen["path"])
        require(observed["mode"] == 0o660, "unexpected managed socket mode")
    require(controller_identity(client.host_status()) == identity, "controller changed")
    return {"controller": identity, "box_id": box_id, "forward_id": forward_id,
            "endpoints": copy.deepcopy(row["endpoints"]), "state": row["state"],
            "native_verified": row["native_verified"], "socket": observed}


def compare(before, after):
    for field in ("controller", "box_id", "forward_id", "endpoints"):
        require(before[field] == after[field], "different Forward or controller")
    require(before["state"] == after["state"] == "CONFIRMED"
            and before["native_verified"] is True, "unverified initial Forward")
    require(before["socket"] is not None and after["socket"] is not None,
            "local Unix socket observations required")


def unchanged(before, after, *, payload=False):
    compare(before, after)
    require(after["native_verified"] is True and before["socket"] == after["socket"],
            "listener changed or is unverified")
    witness = {"identity": "UNCHANGED"}
    if payload:
        listen = after["endpoints"]["listen"]
        witness.update(probe("unix", listen["path"],
                             fd=after["endpoints"]["connect"]["type"] == "unix"))
    return witness


def drift_refused(before, drift, after, deletion):
    compare(before, drift)
    require(drift == after, "replacement changed during refused deletion")
    require(before["socket"] != drift["socket"] and drift["native_verified"] is False,
            "replacement identity not detected")
    require(deletion.get("action") == "endpoint_forward_delete"
            and deletion.get("state") == "FAILED"
            and deletion.get("box_uuid") == before["box_id"]
            and not deletion.get("native_operation_id")
            and deletion.get("error_class") == "FORWARD_ENDPOINT_ORIGINAL_EVIDENCE_UNVERIFIED",
            "delete refusal before native dispatch not proved")
    require(any(r.get("type") == "forward" and r.get("role") == "affected"
                and r.get("id") == before["forward_id"] for r in deletion.get("resources", [])),
            "delete original target mismatch")
    return {"identity": "DRIFT_DETECTED", "native_dispatch": "NOT_RECORDED"}


def stale_socket(path, original):
    """Point-in-time negative evidence only; never authorizes unlink."""
    require(socket_identity(path) == original, "stale socket identity changed")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(2)
        try:
            conn.connect(path)
        except OSError as exc:
            require(exc.errno == errno.ECONNREFUSED, "listener absence not proved")
        else:
            raise ValueError("listener still live")
    with open("/proc/net/unix", "r", encoding="utf-8") as stream:
        text = stream.read(4 * 1024 * 1024 + 1)
    lines = text.splitlines()
    require(len(text) <= 4 * 1024 * 1024 and bool(lines)
            and lines[0].lstrip().startswith("Num"), "kernel socket inventory unavailable")
    require(all(len(line.split()) >= 7 for line in lines[1:] if line.strip()),
            "kernel socket inventory malformed")
    require(not any(line.split(maxsplit=7)[-1] == path
                    for line in lines[1:] if line.strip()), "kernel socket path still present")
    require(socket_identity(path) == original, "stale socket identity changed during probe")
    return {"socket": "EXACT_STALE", "connect_errno": errno.ECONNREFUSED,
            "kernel_path_present": False, "cleanup_authorized": False}


def unknown_delete(client, original, before, *, local_socket=False):
    require(before["state"] == "CONFIRMED" and before["native_verified"] is True,
            "initial confirmed Forward required")
    op = client.operation_get(original)
    require(op.get("operation_id") == original and op.get("state") == "UNKNOWN"
            and op.get("action") == "endpoint_forward_delete"
            and op.get("box_uuid") == before["box_id"]
            and op.get("native_operation_id"), "durable original ACK/UNKNOWN not proved")
    require(any(r.get("type") == "forward" and r.get("id") == before["forward_id"]
                and r.get("role") == "affected" for r in op.get("resources", [])),
            "unknown delete original target mismatch")
    inspected = client.call("operation_recover", {"operation_id": original, "mode": "inspect"}).structured
    d = inspected["diagnosis"]
    require(d.get("original_operation_id") == original
            and d.get("original_native_operation_id") == op["native_operation_id"]
            and d.get("claim_protection") == "RETAINED" and d.get("disposition") == "BLOCKED"
            and d.get("unknown_incident", {}).get("synthetic") is False
            and d.get("unknown_incident", {}).get("unknown_source") == "SYSTEM"
            and inspected.get("native_retried") is False, "retained real UNKNOWN not proved")
    row = exact_forward(client, before["box_id"], before["forward_id"])
    require(row.get("state") == "PENDING" and row.get("operation_id") == original
            and row.get("endpoints") == before["endpoints"], "original claim changed")
    require(controller_identity(client.host_status()) == before["controller"], "controller changed")
    result = {"original": original, "native_id": op["native_operation_id"],
              "protection": "RETAINED", "native_retried": False,
              "reason": d["reason"]}
    if local_socket:
        result["residue"] = stale_socket(before["endpoints"]["listen"]["path"], before["socket"])
    return result


def chain_payload(layers):
    """Probe an already established chain, outermost first.

    Each tuple is (authorized_client, exact_box_id, exact_forward_id).
    The local caller is on the outer controller host. No connection or
    credential is created here. Endpoint linkage plus real payload is
    evidence, not a substitute for independent nested-host identity proof.
    """
    require(2 <= len(layers) <= 8, "bounded nested chain required")
    require(len({id(client) for client, _, _ in layers}) == len(layers),
            "independent authorized clients required")
    before = [snapshot(client, box, fid, local_socket=i == 0)
              for i, (client, box, fid) in enumerate(layers)]
    require(len({v["forward_id"] for v in before}) == len(before),
            "duplicate chain Forward")
    for i, value in enumerate(before):
        ep = value["endpoints"]
        require(value["state"] == "CONFIRMED" and value["native_verified"] is True
                and ep["listen"]["type"] == ep["connect"]["type"] == "unix",
                "unverified Unix chain")
        if i + 1 < len(before):
            require(ep["connect"] == before[i + 1]["endpoints"]["listen"],
                    "chain linkage mismatch")
    witness = probe("unix", before[0]["endpoints"]["listen"]["path"], fd=True)
    after = [snapshot(client, box, fid, local_socket=i == 0)
             for i, (client, box, fid) in enumerate(layers)]
    require(after == before, "chain identity changed during probe")
    return {"scope": "EXISTING_CHAIN_PAYLOAD_ONLY", "layers": after, **witness}
