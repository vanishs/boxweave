"""Local installed endpoint payload acceptance using the existing scenario journal.

Only called with an already authorized client and an exact disposable Box.
No native configuration changes, credential handling, arbitrary host paths,
or automatic cleanup/replay after an uncertain result.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import uuid

from mcp_endpoint_payload import PAIRS, probe, socket_identity, sock
from mcp_endpoint_evidence import MANAGED, require
from mcp_suite import read_json
from mcp_suite_batch import exclusive_json, run_many
from mcp_testkit import MCPError

PAYLOAD = Path(__file__).with_name("mcp_endpoint_payload.py")

# These strings are fixed test workload code; arguments contain only
# generated run-local identities and the repository payload module.
SETUP = """import json,pathlib,subprocess,sys,time
root=pathlib.Path(sys.argv[1])
unit=sys.argv[2]
root.mkdir(mode=0o700)
p=root/'mcp_endpoint_payload.py'
with p.open('x') as f: f.write(sys.argv[3])
subprocess.run(['systemd-run','--quiet','--unit='+unit,'--property=Restart=no',
                '/usr/bin/python3',str(p),'serve',str(root)],check=True)
sys.path.insert(0,str(root))
from mcp_endpoint_payload import probe
for _ in range(100):
    try:
        endpoints=json.loads((root/'ready.json').read_text())
        break
    except (FileNotFoundError,json.JSONDecodeError): time.sleep(.1)
else: raise RuntimeError('payload service readiness not proved')
for endpoint in endpoints.values():
    kind=endpoint['type']
    probe(kind,endpoint.get('path',endpoint.get('port')),fd=kind=='unix',datagrams=kind=='udp')
print(json.dumps(endpoints,sort_keys=True))
"""
STOP = """import pathlib,subprocess,sys
root=pathlib.Path(sys.argv[1])
subprocess.run(['systemctl','stop',sys.argv[2]],check=True)
for name in ('ready.json','mcp_endpoint_payload.py','echo.sock'):
    (root/name).unlink(missing_ok=True)
root.rmdir()
"""


def valid_guest_endpoints(endpoints, root):
    if not isinstance(endpoints, dict) or set(endpoints) != {"tcp", "udp", "pathname", "abstract"}:
        raise ValueError("invalid guest endpoint inventory")
    for kind in ("tcp", "udp"):
        ep = endpoints[kind]
        if (not isinstance(ep, dict) or set(ep) != {"type", "port"} or ep["type"] != kind
                or type(ep["port"]) is not int or not 1 <= ep["port"] <= 65535):
            raise ValueError("invalid guest network endpoint")
    require(endpoints["pathname"] == {"type": "unix", "path": root + "/echo.sock"}
            and endpoints["abstract"] == {"type": "unix", "path": "@" + Path(root).name},
            "invalid guest Unix endpoint")
    return endpoints


def free_port(kind):
    with sock(kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_matrix(client, box_id, root, *, check, evidence_kind, revoke_ids=()):
    from mcp_suite_ci import mutation

    if getattr(client, "allow_mutations", False) is not True:
        raise ValueError("explicit authorized mutation client required")
    if (not isinstance(revoke_ids, (tuple, list)) or len(revoke_ids) > 8
            or any(not isinstance(fid, str) or not re.fullmatch('[0-9a-f]{32}', fid) for fid in revoke_ids)
            or len(set(revoke_ids)) != len(revoke_ids)):
        raise ValueError('bounded distinct exact Forward IDs required')
    root.mkdir(mode=0o700, exist_ok=False)
    tag = "bw-accept-" + uuid.uuid4().hex[:16]
    guest_root = "/run/" + tag
    started = time.monotonic()
    report = {"schema_version": 1, "verdict": "ERROR", "box_id": box_id,
              "evidence_kind": evidence_kind, "test_unit": tag,
              "payload_sha256": hashlib.sha256(PAYLOAD.read_bytes()).hexdigest(),
              "tool_calls": 0, "stages": [], "payloads": [], "prior_revocations": []}

    def one(name, tool, args, guest=False):
        step = mutation(name, tool, args)
        if guest:
            step["assert"].append({"path": "/diagnostic/guest_exit_code", "equals": 0})
        case = {"schema_version": 1, "id": name, "steps": [step]}
        summary = run_many([case], client, inputs={name: {}}, output_dir=root / name,
                           evidence_kind=evidence_kind)
        report["stages"].append({"id": name, "verdict": summary["verdict"]})
        report["tool_calls"] += summary["tool_calls"]
        if summary["verdict"] != "PASS":
            report["verdict"] = summary["verdict"]
            raise ValueError("matrix stage not passed")
        row = read_json(root / name / (name + ".json"))["records"][0]
        oid = row["receipt"]["operation_id"]
        require(bool(re.fullmatch("[0-9a-f]{32}", oid)), "invalid original")
        return oid

    def call(name, args):
        report["tool_calls"] += 1
        return client.call(name, args).structured

    def listing():
        result = call("endpoint_forward_list", {"box_id": box_id, "limit": 50})
        require(not result.get("next_cursor"), "incomplete forward inventory")
        rows = result["forwards"]
        require(isinstance(rows, list), "invalid forward inventory")
        return rows

    try:
        check(client.host_status())
        initial = listing()
        require({r["forward_id"] for r in initial} == set(revoke_ids)
                and len(initial) == len(revoke_ids), "matrix requires empty or explicitly listed fixture forwards")
        # Review the whole set before revoking any. This is normal Delete of
        # confirmed, owned Unix listeners, not stale-socket/UNKNOWN recovery.
        pending = {}
        for row in initial:
            fid = row["forward_id"]
            require(row.get("box_id") == box_id and row.get("incarnation") == box_id
                    and row.get("state") == "CONFIRMED" and row.get("native_verified") is True
                    and row.get("operation_id") == fid
                    and row["endpoints"]["listen"] == {"type":"unix","path":MANAGED+fid+".sock"},
                    "prior Forward is not an exact confirmed managed Unix listener")
            identity = socket_identity(MANAGED+fid+".sock")
            require(identity["mode"] == 0o660, "unexpected prior socket mode")
            pending[fid] = (row, identity)
        exclusive_json(root / "prior-forward-review.json",
                       {"forwards": [{"claim": r, "socket": s} for r,s in pending.values()]})
        for i, fid in enumerate(revoke_ids):
            row, identity = pending[fid]
            path = MANAGED+fid+".sock"
            check(client.host_status())
            require({r["forward_id"]:r for r in listing()} ==
                    {k:v[0] for k,v in pending.items()}, "prior Forward inventory changed")
            require(socket_identity(path) == identity, "prior socket identity changed")
            oid = one("prior-"+str(i)+"-delete", "endpoint_forward_delete", {"forward_id":fid})
            del pending[fid]
            require({r["forward_id"]:r for r in listing()} ==
                    {k:v[0] for k,v in pending.items()}, "unexpected inventory after prior revoke")
            require(not os.path.lexists(path), "prior listener remains")
            entry = {"forward_id":fid, "original":oid, "socket":identity, "revoked":True}
            exclusive_json(root / ("prior-"+str(i)+"-revoked.json"), entry)
            report["prior_revocations"].append(entry)
        require(not listing(), "matrix requires no remaining fixture forwards")
        source = PAYLOAD.read_text(encoding="utf-8")
        oid = one("guest-setup", "box_exec",
                  {"box_id": box_id, "argv": ["python3", "-B", "-c", SETUP, guest_root, tag, source],
                   "timeout_ms": 30000}, guest=True)
        result = call("operation_output_get", {"operation_id": oid, "stream": "stdout", "format": "text", "limit": 8192})
        require(result.get("command_success") is True and result.get("ended") is True
                and not result.get("truncated") and result.get("offset") == 0, "guest payload output incomplete")
        endpoints = valid_guest_endpoints(json.loads(result["text"]), guest_root)
        report["guest_endpoints"] = endpoints
        for i, (listen_kind, target_kind, abstract) in enumerate(PAIRS):
            name = "pair-" + str(i)
            listen = {"type": listen_kind}
            if listen_kind != "unix":
                listen["port"] = free_port(listen_kind)
            connect = endpoints["abstract" if abstract else "pathname" if target_kind == "unix" else target_kind]
            fid = one(name + "-create", "endpoint_forward_create",
                      {"box_id": box_id, "endpoints": {"listen": listen, "connect": connect}})
            expected_listen = ({"type": "unix", "path": MANAGED + fid + ".sock"} if listen_kind == "unix"
                               else dict(listen, address="127.0.0.1"))
            expected_connect = connect if target_kind == "unix" else dict(connect, address="127.0.0.1")
            rows = listing()
            require(len(rows) == 1, "unexpected fixture Forward inventory")
            row = rows[0]
            require(row.get("forward_id") == fid and row.get("box_id") == box_id
                    and row.get("incarnation") == box_id and row.get("state") == "CONFIRMED"
                    and row.get("native_verified") is True
                    and row.get("endpoints") == {"listen": expected_listen, "connect": expected_connect},
                    "Forward identity not proved")
            target = expected_listen.get("path", expected_listen.get("port"))
            identity = socket_identity(target) if listen_kind == "unix" else None
            if identity is not None:
                require(identity["mode"] == 0o660, "unexpected managed socket mode")
            witness = probe(listen_kind, target, fd=listen_kind == target_kind == "unix",
                            datagrams=listen_kind == target_kind == "udp")
            entry = {"id": name, "forward_id": fid, "endpoints": row["endpoints"],
                     "identity": identity, **witness}
            # Persist payload before issuing the separate revoke original.
            exclusive_json(root / (name + "-payload.json"), entry)
            report["payloads"].append(entry)
            check(client.host_status())
            require(listing() == rows, "Forward changed before revoke")
            if identity is not None:
                require(socket_identity(target) == identity, "managed socket changed before revoke")
            one(name + "-delete", "endpoint_forward_delete", {"forward_id": fid})
            require(not listing(), "Forward remains after revoke")
            if identity is not None:
                require(not os.path.lexists(target), "managed socket remains after revoke")
            if identity is None:
                # Independent bind observation; never remove or replace a listener.
                with sock(listen_kind) as listener:
                    listener.bind(("127.0.0.1", target))
            entry["revoked"] = True
            exclusive_json(root / (name + "-revoked.json"), {"forward_id": fid, "revoked": True})
        one("guest-stop", "box_exec", {"box_id": box_id,
            "argv": ["python3", "-B", "-c", STOP, guest_root, tag]}, guest=True)
        check(client.host_status())
        report["verdict"] = "PASS"
    except KeyboardInterrupt:
        report["verdict"] = "INTERRUPTED"
    except (MCPError, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        report["error_type"] = type(exc).__name__
    finally:
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        exclusive_json(root / "index.json", report)
    return report
