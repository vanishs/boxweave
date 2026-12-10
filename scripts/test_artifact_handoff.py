#!/usr/bin/env python3
"""Local publication and protocol-contract regressions for Artifact handoff."""
import base64
from contextlib import redirect_stderr
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from artifact_handoff import HandoffError, handoff, main
from mcp_testkit import (LoopbackMCP, MCPHTTPError, MCPProtocolError,
                         MCPToolError, MCPTransportError)

ID = "a" * 32
PROJECT = "user-1001"


class Client:
    def __init__(self, data, *, fault="", page=8):
        self.data = data
        self.digest = hashlib.sha256(data).hexdigest()
        self.fault = fault
        self.page = page
        self.calls = []
        self.details = 0

    def host_status(self):
        return {"native": {"project": "foreign" if self.fault == "project" else PROJECT}}

    def call(self, name, args):
        assert name == "artifact_read"
        self.calls.append(args.copy())
        if self.fault == "revoked":
            raise MCPToolError("refused")
        if args["mode"] == "detail":
            self.details += 1
            item = {"artifact_id": ID, "kind": "file", "state": "SEALED",
                    "size": len(self.data), "sha256": self.digest, "verified_bytes": len(self.data)}
            if self.fault == "unsealed":
                item["state"] = "OPEN"
            if self.fault == "archive":
                item["kind"] = "image"
            if self.fault == "changed" and self.details == 2:
                item["sha256"] = "0" * 64
            return SimpleNamespace(structured={"artifacts": [item], "max_read_chunk_bytes": self.page})
        start = args["offset"]
        data = self.data[start:start + args["length"]]
        end = start + len(data)
        if self.fault == "interrupt" and start:
            raise KeyboardInterrupt
        if self.fault == "deleted" and start:
            raise MCPToolError("missing")
        if self.fault == "whole":
            data = bytes([data[0] ^ 1]) + data[1:]
        result = {"artifact_id": ID, "offset": start, "next_offset": end,
                  "eof": end == len(self.data), "sha256": hashlib.sha256(data).hexdigest(),
                  "content_base64": base64.b64encode(data).decode("ascii")}
        if self.fault == "range":
            result["sha256"] = "0" * 64
        if self.fault == "offset":
            result["next_offset"] = start
        if self.fault == "eof":
            result["eof"] = not result["eof"]
        return SimpleNamespace(structured={"range": result})


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.data = b"\x00artifact\xff" * 5

    def run_copy(self, client, **overrides):
        args = dict(project=PROJECT, artifact_id=ID, size=len(client.data),
                    digest=client.digest, directory=self.directory)
        args.update(overrides)
        return handoff(client, **args)

    def test_verified_multiple_pages_and_no_overwrite(self):
        client = Client(self.data)
        result = self.run_copy(client)
        destination = self.directory / (ID + ".bin")
        self.assertEqual(result["status"], "VERIFIED_COPY")
        self.assertEqual(destination.read_bytes(), self.data)
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        self.assertGreater(len(client.calls), 3)
        self.assertEqual(list(self.directory.iterdir()), [destination])
        with self.assertRaises(HandoffError):
            self.run_copy(client)
        self.assertEqual(destination.read_bytes(), self.data)

    def test_postpublication_cleanup_failure_preserves_uncertainty(self):
        client = Client(self.data)
        original_unlink = os.unlink

        def fail_cleanup(path, *args, **kwargs):
            if isinstance(path, str) and path.endswith(".partial") and kwargs.get("dir_fd") is not None:
                raise OSError("synthetic local cleanup failure")
            return original_unlink(path, *args, **kwargs)

        with patch("artifact_handoff.os.unlink", side_effect=fail_cleanup):
            with self.assertRaises(HandoffError) as error:
                self.run_copy(client)
        self.assertEqual(error.exception.code, "HANDOFF_PUBLICATION_UNCONFIRMED")
        destination = self.directory / (ID + ".bin")
        self.assertEqual(destination.read_bytes(), self.data)
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(list(self.directory.glob("*.partial"))), 1)
        with self.assertRaises(HandoffError) as error:
            self.run_copy(client)
        self.assertEqual(error.exception.code, "HANDOFF_DESTINATION_EXISTS")
        self.assertEqual(destination.read_bytes(), self.data)

    def test_empty_file(self):
        client = Client(b"")
        result = self.run_copy(client)
        self.assertEqual(Path(result["path"]).read_bytes(), b"")
        self.assertTrue(any(call["mode"] == "read" for call in client.calls))

    def test_bad_remote_evidence_or_interruption_leaves_no_file(self):
        for fault in ("project", "unsealed", "archive", "changed", "range", "offset",
                      "eof", "whole", "deleted", "revoked", "interrupt"):
            with self.subTest(fault=fault):
                with self.assertRaises((HandoffError, MCPToolError, KeyboardInterrupt)):
                    self.run_copy(Client(self.data, fault=fault))
                self.assertEqual(list(self.directory.iterdir()), [])

    def test_expected_identity(self):
        for invalid in ({"size": 1}, {"digest": "0" * 64}, {"artifact_id": "b" * 32},
                        {"size": 129 << 20}):
            with self.subTest(invalid=invalid):
                with self.assertRaises(HandoffError):
                    self.run_copy(Client(self.data), **invalid)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_existing_symlink_and_nonprivate_destination(self):
        victim = self.directory / "victim"
        victim.write_bytes(b"unchanged")
        target = self.directory / (ID + ".bin")
        target.symlink_to(victim)
        with self.assertRaises(HandoffError):
            self.run_copy(Client(self.data))
        self.assertEqual(victim.read_bytes(), b"unchanged")
        target.unlink()
        self.directory.chmod(0o755)
        with self.assertRaises(HandoffError):
            self.run_copy(Client(self.data))

    def test_symlink_directory(self):
        real = self.directory / "real"
        real.mkdir(mode=0o700)
        alias = self.directory / "alias"
        alias.symlink_to(real, target_is_directory=True)
        with self.assertRaises(OSError):
            self.run_copy(Client(self.data), directory=alias)
        self.assertEqual(list(real.iterdir()), [])

    def test_page_budget_and_stage_identity(self):
        with self.assertRaises(HandoffError):
            self.run_copy(Client(b"a" * 4097, page=1))
        self.assertEqual(list(self.directory.iterdir()), [])
        client = Client(self.data)
        call = client.call

        def replaced(name, args):
            result = call(name, args)
            if args["mode"] == "detail" and client.details == 2:
                stage = next(self.directory.glob("*.partial"))
                stage.rename(self.directory / "original-stage")
                stage.write_bytes(b"replacement")
            return result

        client.call = replaced
        with self.assertRaises(HandoffError):
            self.run_copy(client)
        self.assertFalse((self.directory / (ID + ".bin")).exists())
        self.assertEqual(next(self.directory.glob("*.partial")).read_bytes(), b"replacement")

    def test_concurrent_destination_creation(self):
        client = Client(self.data)
        call = client.call

        def competing(name, args):
            result = call(name, args)
            if args["mode"] == "detail" and client.details == 2:
                (self.directory / (ID + ".bin")).write_bytes(b"other")
            return result

        client.call = competing
        with self.assertRaises(FileExistsError):
            self.run_copy(client)
        self.assertEqual((self.directory / (ID + ".bin")).read_bytes(), b"other")
        self.assertEqual(len(list(self.directory.iterdir())), 1)


class HandoffCLIDiagnosticsTests(unittest.TestCase):
    def test_missing_config_stops_before_client_construction(self):
        with tempfile.TemporaryDirectory() as folder:
            argv = ["--project", PROJECT, "--artifact-id", ID, "--size", "0",
                    "--sha256", "0" * 64, "--output-dir", folder]
            stderr = StringIO()
            with patch.dict(os.environ, {"BOXWEAVE_MCP_TOKEN": ""}), \
                    patch("artifact_handoff.LoopbackMCP") as client, redirect_stderr(stderr):
                self.assertEqual(main(argv), 1)
                client.assert_not_called()
            self.assertIn("HANDOFF_CLIENT_CREDENTIAL_MISSING", stderr.getvalue())
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_classifies_client_failures_without_raw_details(self):
        for error, code in (
                (MCPHTTPError(401), "HANDOFF_HTTP_UNAUTHORIZED"),
                (MCPHTTPError(403), "HANDOFF_HTTP_FORBIDDEN"),
                (MCPTransportError("private-test-canary"), "HANDOFF_TRANSPORT_UNVERIFIED"),
                (MCPProtocolError("private-test-canary"), "HANDOFF_PROTOCOL_UNVERIFIED"),
                (MCPToolError("private-test-canary"), "HANDOFF_MCP_TOOL_REFUSED"),
                (OSError("private-test-canary"), "HANDOFF_LOCAL_IO_UNVERIFIED"),
                (FileExistsError("private-test-canary"), "HANDOFF_DESTINATION_EXISTS"),
        ):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as folder:
                argv = ["--project", PROJECT, "--artifact-id", ID, "--size", "0",
                        "--sha256", "0" * 64, "--output-dir", folder]
                stderr = StringIO()
                with patch.dict(os.environ, {"BOXWEAVE_MCP_TOKEN": "synthetic-test-token"}), \
                        patch("artifact_handoff.LoopbackMCP") as client, redirect_stderr(stderr):
                    client.return_value.__enter__.side_effect = error
                    self.assertEqual(main(argv), 1)
                self.assertIn(code, stderr.getvalue())
                self.assertNotIn("private-test-canary", stderr.getvalue())
                self.assertNotIn("synthetic-test-token", stderr.getvalue())
                self.assertEqual(list(Path(folder).iterdir()), [])


class WireHandoffTests(unittest.TestCase):
    def test_authenticated_loopback_read_only_roundtrip(self):
        payload = b"synthetic-artifact" * 8193
        source = Client(payload, page=128 << 10)
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.headers.get("Authorization") != "Bearer synthetic-test-token":
                    self.send_error(401)
                    return
                method = request["method"]
                if method == "notifications/initialized":
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if method == "initialize":
                    result = {"protocolVersion": "2025-11-25", "capabilities": {"tools": {}},
                              "serverInfo": {"name": "fixture", "version": "test"}}
                elif method == "tools/list":
                    result = {"tools": [{"name": name, "annotations": {"readOnlyHint": True}}
                                        for name in ("host_status", "artifact_read")]}
                elif method == "tools/call":
                    name = request["params"]["name"]
                    calls.append(name)
                    if name == "host_status":
                        body = {**source.host_status(), "commit": "a"*40}
                    else:
                        body = source.call(name, request["params"]["arguments"]).structured
                    result = {"structuredContent": body, "content": []}
                else:
                    self.send_error(400)
                    return
                data = json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                endpoint = f"http://127.0.0.1:{server.server_port}/mcp"
                with self.assertRaises(MCPHTTPError) as refused:
                    with LoopbackMCP(endpoint, token="synthetic-wrong-token"):
                        self.fail("unauthorized fixture connected")
                self.assertEqual(refused.exception.status, 401)
                self.assertNotIn("synthetic-wrong-token", str(refused.exception))
                with tempfile.TemporaryDirectory() as folder:
                    with LoopbackMCP(endpoint, token="synthetic-test-token") as client:
                        receipt = handoff(client, project=PROJECT, artifact_id=ID,
                                          size=len(payload), digest=source.digest, directory=Path(folder))
                    self.assertEqual(Path(receipt["path"]).read_bytes(), payload)
                    from bob_artifact import receive, target
                    expected=target(PROJECT,"a"*40,ID,len(payload),source.digest)
                    with LoopbackMCP(endpoint, token="synthetic-test-token") as client:
                        typed=receive(client,Path(folder)/"bob",expected)
                    self.assertEqual(typed["verdict"],"PASS")
                    self.assertEqual(Path(typed["file"]["path"]).read_bytes(),payload)
                self.assertEqual(set(calls), {"host_status", "artifact_read"})
                self.assertGreater(len(calls), 5)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
