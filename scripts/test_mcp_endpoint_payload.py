"""Kernel-local payload oracles and generic installed orchestration tests."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from mcp_endpoint_payload import PAIRS, probe, socket_identity
from mcp_endpoint_matrix import run_matrix, valid_guest_endpoints


class PayloadTests(unittest.TestCase):
    def test_real_kernel_payloads(self):
        with tempfile.TemporaryDirectory(prefix="bw-accept-", dir="/tmp") as d:
            root = Path(d)
            script = Path(__file__).with_name("mcp_endpoint_payload.py")
            with subprocess.Popen([sys.executable, str(script), "serve", d],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
                try:
                    for _ in range(100):
                        if process.poll() is not None:
                            self.fail(process.stderr.read().decode())
                        try:
                            endpoints = json.loads((root / "ready.json").read_text())
                            break
                        except (FileNotFoundError, json.JSONDecodeError):
                            time.sleep(.05)
                    else:
                        self.fail("test server not ready")
                    valid_guest_endpoints(endpoints, d)
                    for name, endpoint in endpoints.items():
                        with self.subTest(name=name):
                            kind = endpoint["type"]
                            result = probe(kind, endpoint.get("path", endpoint.get("port")),
                                           fd=kind == "unix", datagrams=kind == "udp")
                            self.assertEqual(result["payload"], "PASS")
                    self.assertEqual(socket_identity(endpoints["pathname"]["path"])["mode"], 0o660)
                    with self.assertRaises(ValueError):
                        valid_guest_endpoints(dict(endpoints, pathname={"type":"unix","path":"/tmp/foreign"}), d)
                finally:
                    process.terminate()
                    process.wait(timeout=5)

    def test_invalid_oracles(self):
        with self.assertRaises(ValueError):
            probe("tcp", 12345, fd=True)
        with self.assertRaises(ValueError):
            probe("unix", "/tmp/no-test", datagrams=True)

    def test_matrix_retains_failed_case_and_revokes_success(self):
        for failed in (False, True):
            with self.subTest(failed=failed), tempfile.TemporaryDirectory() as d:
                root = Path(d) / "payload"
                client = Mock()
                client.allow_mutations = True
                client.host_status.return_value = {}
                calls, forwards = [], []
                guest_endpoints = None
                box = "11111111-1111-4111-8111-111111111111"

                def runner(cases, _client, *, inputs, output_dir, evidence_kind):
                    nonlocal guest_endpoints
                    step = cases[0]["steps"][0]
                    tool, args = step["tool"], step["args"]
                    calls.append(tool)
                    oid = "%032x" % len(calls)
                    if tool == "box_exec" and guest_endpoints is None:
                        guest = args["argv"][4]
                        guest_endpoints = {"tcp":{"type":"tcp","port":1234}, "udp":{"type":"udp","port":1235},
                            "pathname":{"type":"unix","path":guest+"/echo.sock"},
                            "abstract":{"type":"unix","path":"@"+Path(guest).name}}
                    elif tool == "endpoint_forward_create":
                        ep = args["endpoints"]
                        listen, connect = ep["listen"], ep["connect"]
                        listen = ({"type":"unix","path":"/var/lib/boxweave/endpoints/"+oid+".sock"}
                                  if listen["type"] == "unix" else dict(listen,address="127.0.0.1"))
                        connect = connect if connect["type"]=="unix" else dict(connect,address="127.0.0.1")
                        forwards.append({"forward_id":oid,"box_id":box,"incarnation":box,
                                         "state":"CONFIRMED","native_verified":True,
                                         "endpoints":{"listen":listen,"connect":connect}})
                    elif tool == "endpoint_forward_delete":
                        self.assertEqual(args["forward_id"],forwards[0]["forward_id"])
                        forwards.clear()
                    output_dir.mkdir()
                    (output_dir / (cases[0]["id"]+".json")).write_text(json.dumps(
                        {"records":[{"receipt":{"operation_id":oid}}]}))
                    return {"verdict":"PASS","tool_calls":1}

                def call(tool,args):
                    if tool == "endpoint_forward_list":
                        return Mock(structured={"forwards":list(forwards)})
                    if tool == "operation_output_get":
                        return Mock(structured={"command_success":True,"ended":True,"offset":0,
                                               "text":json.dumps(guest_endpoints)})
                    raise AssertionError(tool)

                client.call.side_effect = call
                with patch("mcp_endpoint_matrix.run_many",side_effect=runner), \
                     patch("mcp_endpoint_matrix.socket_identity",return_value={"mode":0o660}), \
                     patch("mcp_endpoint_matrix.os.path.lexists",return_value=False), \
                     patch("mcp_endpoint_matrix.probe",side_effect=ValueError("bad payload") if failed else None,
                           return_value={"payload":"PASS","fd":False,"datagrams":False}) as payload:
                    result = run_matrix(client,box,root,check=lambda _:None,evidence_kind="SYNTHETIC")
                self.assertEqual(result["verdict"],"ERROR" if failed else "PASS")
                self.assertEqual(calls.count("endpoint_forward_create"),1 if failed else len(PAIRS))
                self.assertEqual(calls.count("endpoint_forward_delete"),0 if failed else len(PAIRS))
                self.assertEqual(calls.count("box_exec"),1 if failed else 2)
                self.assertEqual(payload.call_count,1 if failed else len(PAIRS))
                self.assertEqual(bool(forwards),failed)
                self.assertTrue((root/"index.json").exists())
                self.assertEqual(len(list(root.glob('*-revoked.json'))),0 if failed else len(PAIRS))


if __name__=="__main__":
    unittest.main()
