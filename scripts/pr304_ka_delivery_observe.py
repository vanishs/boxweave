#!/usr/bin/env python3
"""Ka #304/#325 delivery + activated observe with split verdicts.

Requires root, active boxweave.service, private token file, mcp_testkit.

Usage:
  pr304_ka_delivery_observe.py <token-file> <label> [expect]
  expect: ordinary | activated  (default: ordinary unless label starts with
  activated)

Optional env:
  KA_RETAINED_BOX_ID   — probe this UUID instead of create/delete
  KA_LAN_HTTPS_URL     — private HTTPS URL with known body (default: start
                         a short-lived host fixture on the bridge gateway)
  KA_LAN_HTTPS_EXPECT  — exact response body substring (default: KA_LAN_HTTPS_OK)
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from mcp_testkit import LoopbackMCP

assert os.geteuid() == 0
assert 3 <= len(sys.argv) <= 4
token_path = pathlib.Path(sys.argv[1])
label = sys.argv[2]
assert re.fullmatch(r"[A-Za-z0-9._-]{1,64}", label)
expect = sys.argv[3] if len(sys.argv) == 4 else (
    "activated" if label.startswith("activated") else "ordinary"
)
assert expect in ("ordinary", "activated")
assert token_path.is_file() and token_path.stat().st_mode & 0o077 == 0
token = token_path.read_text(encoding="ascii").strip()
assert re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token)

uid = pwd.getpwnam("boxweave").pw_uid
project = "user-" + str(uid)
bridge = "incusbr-" + str(uid)
journal = pathlib.Path(
    "/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1"
)
policy_path = journal / "installed-policy-v1.json"
out_dir = pathlib.Path("/root/pr304-ka-delivery")
out_dir.mkdir(parents=True, exist_ok=True)
out = out_dir / (label + "-observe.json")

BOX_NAME = "pr304-ka-deliv-" + label[:12]
KEY = "pr304-ka-deliv-" + label[:12]
HTTPS_EXPECT = os.environ.get("KA_LAN_HTTPS_EXPECT", "KA_LAN_HTTPS_OK")
RETAINED = os.environ.get("KA_RETAINED_BOX_ID", "").strip()


def run(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def must_run(*argv: str, timeout: int = 60) -> str:
    result = run(*argv, timeout=timeout)
    assert result.returncode == 0, (argv, result.stdout, result.stderr)
    return result.stdout


evidence: dict[str, object] = {
    "label": label,
    "expect": expect,
    "project": project,
    "bridge": bridge,
    "policy_present": policy_path.is_file(),
    "retained_box_id": RETAINED or None,
    "markers": [],
    "inconclusive_reasons": [],
}

# --- Durable policy / doctor / nft / groups (pre Box) ---
if policy_path.is_file():
    evidence["policy"] = json.loads(policy_path.read_text(encoding="utf-8"))
    evidence["markers"].append("POLICY_PRESENT")
    pol = evidence["policy"]
    if isinstance(pol, dict):
        evidence["policy_identity"] = pol.get("Identity") or pol.get("identity")
        evidence["policy_table"] = pol.get("Table") or pol.get("table")
else:
    evidence["policy"] = None
    evidence["markers"].append("POLICY_ABSENT")

doctor = run("boxweave", "doctor", "--json", timeout=120)
evidence["doctor_exit"] = doctor.returncode
evidence["doctor_stdout"] = doctor.stdout[-8000:]
evidence["doctor_stderr"] = doctor.stderr[-2000:]
lan_egress = None
try:
    doc = json.loads(doctor.stdout)
    lan_egress = (
        ((doc.get("root_policy") or {}).get("lan_egress"))
        if isinstance(doc, dict)
        else None
    )
except json.JSONDecodeError:
    lan_egress = None
evidence["doctor_lan_egress"] = lan_egress

nft_tables = run("nft", "-a", "list", "tables", timeout=30)
evidence["nft_tables"] = nft_tables.stdout
bw_lan = [
    line.strip()
    for line in nft_tables.stdout.splitlines()
    if re.search(r"\bbw_lan_[0-9a-f]+\b", line)
]
evidence["bw_lan_tables"] = bw_lan
expected_table = evidence.get("policy_table")
if expected_table:
    exact = run("nft", "-a", "list", "table", "inet", str(expected_table), timeout=30)
    evidence["nft_scoped_table_exit"] = exact.returncode
    evidence["nft_scoped_table"] = (exact.stdout or "")[:12000]
    if exact.returncode == 0 and str(expected_table) in exact.stdout:
        evidence["markers"].append("BW_LAN_TABLE_EXACT")
    else:
        evidence["markers"].append("BW_LAN_TABLE_MISS")
        evidence["inconclusive_reasons"].append("scoped nft table list failed")
else:
    evidence["markers"].append("BW_LAN_TABLE_PRESENT" if bw_lan else "BW_LAN_TABLE_ABSENT")

links = json.loads(must_run("ip", "-j", "-d", "link", "show"))
groups = {
    x["ifname"]: x.get("group")
    for x in links
    if x.get("ifname") in (bridge, "eth0")
}
evidence["iface_groups"] = groups

# L3 positive control: default via eth0 (nested uplink).
route4 = must_run("ip", "-4", "route", "show", "default")
m4 = re.search(r"default via (\d+\.\d+\.\d+\.\d+) dev eth0\b", route4)
assert m4, route4
lan4 = m4.group(1)
ping_host = run("ping", "-c", "2", "-W", "3", lan4, timeout=20)
evidence["host_lan4_ping"] = {
    "target": lan4,
    "exit": ping_host.returncode,
    "stdout": ping_host.stdout[-500:],
}
if ping_host.returncode != 0:
    evidence["inconclusive_reasons"].append("host cannot reach lan4 fixture")
else:
    evidence["markers"].append("HOST_LAN4_REACHABLE")
evidence["lan4_fixture"] = lan4

# Private HTTPS fixture (known body), independent of ICMP gateway probe.
https_url = os.environ.get("KA_LAN_HTTPS_URL", "").strip()
https_server = None
https_thread = None
cert_dir = None


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = HTTPS_EXPECT.encode("ascii")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: object) -> None:
        return


def _bridge_ipv4() -> str | None:
    raw = run("ip", "-j", "-4", "addr", "show", "dev", bridge)
    if raw.returncode != 0:
        return None
    try:
        data = json.loads(raw.stdout)
    except json.JSONDecodeError:
        return None
    for link in data:
        for addr in link.get("addr_info") or []:
            if addr.get("family") == "inet" and addr.get("local"):
                return str(addr["local"])
    return None


if not https_url:
    bridge_ip = _bridge_ipv4()
    assert bridge_ip, "bridge IPv4 required for private HTTPS fixture"
    cert_dir = tempfile.mkdtemp(prefix="pr304-ka-https-")
    key = pathlib.Path(cert_dir) / "key.pem"
    crt = pathlib.Path(cert_dir) / "cert.pem"
    must_run(
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-keyout",
        str(key),
        "-out",
        str(crt),
        "-days",
        "1",
        "-nodes",
        "-subj",
        "/CN=pr304-ka-lan-https",
        timeout=60,
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=str(crt), keyfile=str(key))
    https_server = HTTPServer((bridge_ip, 8443), _Handler)
    https_server.socket = ctx.wrap_socket(https_server.socket, server_side=True)
    https_thread = threading.Thread(target=https_server.serve_forever, daemon=True)
    https_thread.start()
    https_url = "https://%s:8443/" % bridge_ip
    # Host positive control (independent of guest path).
    host_https = run(
        "curl",
        "-fk",
        "--max-time",
        "10",
        https_url,
        timeout=30,
    )
    evidence["host_lan_https"] = {
        "url": https_url,
        "exit": host_https.returncode,
        "stdout": (host_https.stdout or "")[:200],
    }
    if host_https.returncode != 0 or HTTPS_EXPECT not in (host_https.stdout or ""):
        evidence["inconclusive_reasons"].append("host private HTTPS positive control failed")
    else:
        evidence["markers"].append("HOST_LAN_HTTPS_OK")
else:
    evidence["markers"].append("HOST_LAN_HTTPS_EXTERNAL")

evidence["lan_https_url"] = https_url
evidence["lan_https_expect"] = HTTPS_EXPECT

box_id: str | None = None
created_new = False

try:
    with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
        if RETAINED:
            box_id = RETAINED
            evidence["markers"].append("RETAINED_BOX")
            # Resolve name for incus exec.
            got = m.call("box_get", {"box_id": box_id}).structured
            boxes = got.get("boxes") or ([got.get("box")] if got.get("box") else [])
            assert boxes and isinstance(boxes[0], dict), got
            name = boxes[0].get("name") or BOX_NAME
            evidence["box_name"] = name
            evidence["box_id"] = box_id
        else:
            page = m.call("box_list", {"name": BOX_NAME, "limit": 5}).structured
            for box in page.get("boxes") or []:
                if not isinstance(box, dict):
                    continue
                old = box.get("box_id")
                if not old:
                    continue
                stop = m.call(
                    "box_stop",
                    {
                        "box_id": old,
                        "idempotency_key": KEY + "-stop-old",
                        "work_ref": "pr304/ka-delivery",
                        "agent_ref": "pr304-ka",
                    },
                ).structured
                m.poll_operation(stop["operation_id"], seconds=180)
                delete = m.call(
                    "box_delete",
                    {
                        "box_id": old,
                        "idempotency_key": KEY + "-del-old",
                        "work_ref": "pr304/ka-delivery",
                        "agent_ref": "pr304-ka",
                    },
                ).structured
                m.poll_operation(delete["operation_id"], seconds=180)

            created = m.call(
                "box_create",
                {
                    "name": BOX_NAME,
                    "internet": True,
                    "cpu": 1,
                    "memory_mib": 512,
                    "disk_gib": 4,
                    "idempotency_key": KEY + "-create",
                    "work_ref": "pr304/ka-delivery",
                    "agent_ref": "pr304-ka",
                },
            ).structured
            op = m.poll_operation(created["operation_id"], seconds=300)
            evidence["create_operation_id"] = created["operation_id"]
            evidence["create_status"] = op.get("status")
            if op.get("state") != "SUCCEEDED":
                evidence["inconclusive_reasons"].append(
                    "box_create not SUCCEEDED: " + str(op.get("state"))
                )
            for res in op.get("resources") or []:
                if isinstance(res, dict) and res.get("type") in ("box", "Box"):
                    box_id = res.get("id")
                    break
            if not box_id:
                box_id = (op.get("box") or {}).get("box_id")
            assert box_id, op
            evidence["box_id"] = box_id
            evidence["box_name"] = BOX_NAME
            evidence["markers"].append("BOX_CREATE_OK")
            created_new = True
            name = BOX_NAME

            ready = m.call(
                "box_wait_ready",
                {
                    "box_id": box_id,
                    "timeout_seconds": 180,
                    "idempotency_key": KEY + "-ready",
                    "work_ref": "pr304/ka-delivery",
                    "agent_ref": "pr304-ka",
                },
            ).structured
            if ready.get("operation_id"):
                ready_op = m.poll_operation(ready["operation_id"], seconds=240)
                evidence["wait_ready_state"] = ready_op.get("state")
                if ready_op.get("state") != "SUCCEEDED":
                    evidence["inconclusive_reasons"].append(
                        "box_wait_ready not SUCCEEDED"
                    )
                else:
                    evidence["markers"].append("BOX_READY_OK")

        # Expanded NIC → actual ACL name (not UUID-prefix guess).
        cfg = must_run("incus", "config", "show", name, "--project", project)
        evidence["instance_config"] = cfg[:8000]
        nic_acl = None
        m_acl = re.search(
            r"(?m)^\s+security\.acls:\s+(\S+)\s*$", cfg
        )
        if m_acl:
            nic_acl = m_acl.group(1).strip().strip('"')
        evidence["expanded_nic_acl"] = nic_acl
        if nic_acl:
            acl_show = run(
                "incus", "network", "acl", "show", nic_acl, "--project", project
            )
            evidence["acl_show_exit"] = acl_show.returncode
            evidence["acl_show"] = (acl_show.stdout or "")[:8000]
            if acl_show.returncode == 0:
                evidence["markers"].append("NIC_ACL_EXPANDED")
            else:
                evidence["inconclusive_reasons"].append("acl show failed for expanded NIC")
        else:
            evidence["inconclusive_reasons"].append("security.acls missing on expanded NIC")

        def guest(*argv: str, timeout: int = 120) -> subprocess.CompletedProcess[str]:
            return run(
                "incus", "exec", name, "--project", project, "--", *argv, timeout=timeout
            )

        for _ in range(40):
            st = guest("ip", "-4", "addr", "show", "eth0", timeout=30)
            if st.returncode == 0 and "inet " in st.stdout:
                break
            time.sleep(2)
        else:
            evidence["inconclusive_reasons"].append("guest eth0 never got IPv4")

        lan_probe = guest("ping", "-c", "2", "-W", "3", lan4, timeout=30)
        evidence["guest_lan_ping"] = {
            "exit": lan_probe.returncode,
            "stdout": lan_probe.stdout[-1000:],
            "stderr": lan_probe.stderr[-1000:],
        }
        if lan_probe.returncode == 0:
            evidence["markers"].append("GUEST_LAN_ALLOW")
        else:
            evidence["markers"].append("GUEST_LAN_DENY")

        # Private HTTPS (known body). Failures distinguish tool/DNS/TLS/policy.
        https_script = (
            "set -e; "
            "if ! command -v curl >/dev/null; then "
            "  if command -v apk >/dev/null; then apk add --no-cache curl >/dev/null; "
            "  elif command -v apt-get >/dev/null; then apt-get update -qq && "
            "DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl >/dev/null; "
            "  else echo NO_CURL; exit 97; fi; "
            "fi; "
            "body=$(curl -fk --max-time 15 %s); "
            "echo BODY:$body; "
            "echo CURL_EXIT:$?"
        ) % json.dumps(https_url)[1:-1]
        https_probe = guest("sh", "-c", https_script, timeout=180)
        evidence["guest_lan_https"] = {
            "exit": https_probe.returncode,
            "stdout": https_probe.stdout[-2000:],
            "stderr": https_probe.stderr[-2000:],
        }
        if (
            https_probe.returncode == 0
            and "CURL_EXIT:0" in https_probe.stdout
            and ("BODY:" + HTTPS_EXPECT) in https_probe.stdout
        ):
            evidence["markers"].append("GUEST_LAN_HTTPS_ALLOW")
        elif https_probe.returncode == 97 or "NO_CURL" in https_probe.stdout:
            evidence["markers"].append("GUEST_LAN_HTTPS_INCONCLUSIVE")
            evidence["inconclusive_reasons"].append("guest curl unavailable")
        else:
            evidence["markers"].append("GUEST_LAN_HTTPS_DENY")

        wan_probe = guest(
            "sh",
            "-c",
            "set -e; "
            "if ! command -v curl >/dev/null; then echo NO_CURL; exit 97; fi; "
            "curl -fsS --max-time 15 -o /dev/null https://example.com/; "
            "echo CURL_EXIT:$?",
            timeout=120,
        )
        evidence["guest_wan_https"] = {
            "exit": wan_probe.returncode,
            "stdout": wan_probe.stdout[-1000:],
            "stderr": wan_probe.stderr[-1000:],
        }
        if wan_probe.returncode == 0 and "CURL_EXIT:0" in wan_probe.stdout:
            evidence["markers"].append("GUEST_WAN_ALLOW")
        elif wan_probe.returncode == 97:
            evidence["markers"].append("GUEST_WAN_INCONCLUSIVE")
            evidence["inconclusive_reasons"].append("guest curl unavailable for WAN")
        else:
            evidence["markers"].append("GUEST_WAN_FAIL")

        if created_new and box_id:
            stop = m.call(
                "box_stop",
                {
                    "box_id": box_id,
                    "idempotency_key": KEY + "-stop",
                    "work_ref": "pr304/ka-delivery",
                    "agent_ref": "pr304-ka",
                },
            ).structured
            m.poll_operation(stop["operation_id"], seconds=180)
            delete = m.call(
                "box_delete",
                {
                    "box_id": box_id,
                    "idempotency_key": KEY + "-del",
                    "work_ref": "pr304/ka-delivery",
                    "agent_ref": "pr304-ka",
                },
            ).structured
            m.poll_operation(delete["operation_id"], seconds=180)
            evidence["markers"].append("BOX_DELETED")
finally:
    if https_server is not None:
        https_server.shutdown()
    if cert_dir:
        subprocess.run(["rm", "-rf", cert_dir], check=False)

# Split verdicts: delivery (ordinary) vs activated expectation.
markers = evidence["markers"]
assert isinstance(markers, list)
inconclusive = list(evidence["inconclusive_reasons"])  # type: ignore[arg-type]

if expect == "ordinary":
    if evidence["policy"] is None and "GUEST_LAN_DENY" in markers:
        evidence["delivery_verdict"] = "LEGACY_AFTER_ORDINARY_PATH"
        markers.append("DELIVERY_GAP_CONFIRMED")
    elif evidence["policy"] is not None:
        evidence["delivery_verdict"] = "TOPOLOGY_PRESENT_ON_ORDINARY_EXPECT"
        markers.append("DELIVERY_UNEXPECTED_TOPOLOGY")
    else:
        evidence["delivery_verdict"] = "INCONCLUSIVE"
        markers.append("DELIVERY_INCONCLUSIVE")
    evidence["activated_verdict"] = "NOT_APPLICABLE"
elif expect == "activated":
    if (
        evidence["policy"] is not None
        and "GUEST_LAN_ALLOW" in markers
        and "GUEST_LAN_HTTPS_ALLOW" in markers
    ):
        evidence["activated_verdict"] = "TOPOLOGY_ACTIVE_LAN_OK"
        markers.append("ACTIVATED_LAN_CONFIRMED")
    elif evidence["policy"] is None:
        evidence["activated_verdict"] = "POLICY_MISSING_ON_ACTIVATED_EXPECT"
        markers.append("ACTIVATED_UNEXPECTED_ABSENT")
    else:
        evidence["activated_verdict"] = "INCONCLUSIVE"
        markers.append("ACTIVATED_INCONCLUSIVE")
    evidence["delivery_verdict"] = "NOT_APPLICABLE"

if inconclusive:
    evidence["result"] = "INCONCLUSIVE"
    markers.append("OBSERVE_INCONCLUSIVE")
elif expect == "ordinary" and evidence.get("delivery_verdict") == "LEGACY_AFTER_ORDINARY_PATH":
    evidence["result"] = "PASS"
elif expect == "activated" and evidence.get("activated_verdict") == "TOPOLOGY_ACTIVE_LAN_OK":
    evidence["result"] = "PASS"
else:
    evidence["result"] = "FAIL"

out.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_DELIVERY_OBSERVE_JSON=" + str(out), flush=True)
print("KA_EXPECT=" + expect, flush=True)
print("KA_RESULT=" + str(evidence["result"]), flush=True)
print("KA_DELIVERY_VERDICT=" + str(evidence.get("delivery_verdict")), flush=True)
print("KA_ACTIVATED_VERDICT=" + str(evidence.get("activated_verdict")), flush=True)
for marker in markers:
    print("KA_MARKER=" + str(marker), flush=True)
if evidence["result"] == "PASS":
    print("KA_DELIVERY_OBSERVE_PASS", flush=True)
elif evidence["result"] == "INCONCLUSIVE":
    print("KA_DELIVERY_OBSERVE_INCONCLUSIVE", flush=True)
    sys.exit(2)
else:
    print("KA_DELIVERY_OBSERVE_FAIL", flush=True)
    sys.exit(1)
