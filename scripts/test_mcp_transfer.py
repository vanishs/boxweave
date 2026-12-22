"""Transfer composition tests using a deterministic synthetic client."""
import base64
import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from mcp_transfer import (copy_case, upload_case, execute, status, read_source, target,
                          inspect_source, stream_upload, stream_resume, MAX_UPLOAD)

A, B = str(uuid.UUID(int=1)), str(uuid.UUID(int=2))
SOURCE, DEST = target(A, "/tmp/source"), target(B, "/tmp/dest")
DATA = b"synthetic-transfer"
DIGEST = hashlib.sha256(DATA).hexdigest()


class Client:
    def __init__(self, wrong_range=False, bad_hash=False):
        self.calls = []
        self.wrong_range, self.bad_hash = wrong_range, bad_hash
        self.originals = {}
        self.begin = None
        self.prefix = 0
        self.committed = False
        self.total = self.chunk = 0
        self.final = None

    def all_tools(self):
        return {n: {"annotations": {"readOnlyHint": n != "box_file_transfer"}}
                for n in ("box_file_transfer", "operation_get", "box_file_read")}

    def call(self, tool, args):
        self.calls.append((tool, args))
        if tool == "box_file_transfer":
            oid = f"{len(self.originals)+1:032x}"
            self.originals[oid] = {"operation_id": oid, "state": "SUCCEEDED",
                                   "action": "box_file_transfer"}
            if args["mode"] == "begin":
                self.begin = oid
                self.total, self.chunk = args["size"], args["chunk_bytes"]
            if args["mode"] == "chunk":
                assert args["offset"] == self.prefix
                self.prefix += len(base64.b64decode(args["content_base64"]))
            if args["mode"] == "commit":
                self.committed, self.final = True, oid
            result = self.originals[oid]
        elif tool == "operation_get":
            oid = args["operation_id"]
            result = {"operation": self.originals[oid]}
            if oid == self.begin:
                progress = {"transfer_id": oid, "state": "COMMITTED" if self.committed else "OPEN",
                            "verified_prefix_bytes": self.prefix, "total_bytes": self.total,
                            "chunk_bytes": self.chunk, "stage_released": self.committed,
                            "snapshot_matches_operation": True}
                if self.committed:
                    progress["final"] = {"kind": "commit", "operation_id": self.final}
                elif self.prefix == self.total:
                    progress["blocked_reason"] = "AWAITING_COMMIT"
                else:
                    progress["next_range"] = {"offset": self.prefix + int(self.wrong_range),
                                              "length": min(self.chunk, self.total-self.prefix)}
                result["transfer_progress"] = progress
        elif tool == "box_file_read":
            result = {"complete": True, "sha256": "0"*64 if self.bad_hash else DIGEST}
        else:
            raise AssertionError(tool)
        return SimpleNamespace(structured=result)


class TransferTests(unittest.TestCase):
    def test_upload_and_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Client()
            report = execute(c, upload_case(DATA, DEST, chunk_bytes=5),
                             Path(tmp)/"events.jsonl", "test-transfer-run-01")
            self.assertEqual(report["verdict"], "PASS")
            self.assertEqual(c.prefix, len(DATA))
            self.assertEqual(status(c, c.begin)["progress"]["state"], "COMMITTED")
            modes = [a["mode"] for t, a in c.calls if t == "box_file_transfer"]
            self.assertEqual(modes, ["begin", "chunk", "chunk", "chunk", "chunk", "commit"])

    def test_refuse_wrong_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Client(wrong_range=True)
            report = execute(c, upload_case(DATA, DEST, chunk_bytes=5),
                             Path(tmp)/"events.jsonl", "test-transfer-run-02")
            self.assertEqual(report["verdict"], "FAIL")
            self.assertEqual([a["mode"] for t,a in c.calls if t=="box_file_transfer"], ["begin"])

    def test_copy_verifies_source_before_mutation(self):
        for bad in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                c = Client(bad_hash=bad)
                report = execute(c, copy_case(SOURCE, DEST, DIGEST),
                                 Path(tmp)/"events.jsonl", "test-transfer-run-03")
                self.assertEqual(report["verdict"], "FAIL" if bad else "PASS")
                self.assertEqual(sum(t=="box_file_transfer" for t,a in c.calls), 0 if bad else 1)

    def test_cli_requires_opt_in_before_read_or_connect(self):
        from mcp_lab import main
        args = ["transfer-upload", "--source", "/nonexistent", "--destination-box", B,
                "--destination-path", "/tmp/dest", "--journal", "/nonexistent/journal"]
        with patch("mcp_transfer.read_source") as read, patch("mcp_lab.LoopbackMCP") as connect:
            self.assertNotEqual(main(args), 0)
            self.assertNotEqual(main(["--allow-mutations", *args]), 0)
            read.assert_not_called()
            connect.assert_not_called()

    def test_bounds_and_regular_source(self):
        with self.assertRaises(ValueError):
            upload_case(b"x"*65, DEST, chunk_bytes=1)
        with self.assertRaises(ValueError):
            copy_case(SOURCE, SOURCE, DIGEST)
        with self.assertRaises(ValueError):
            target(A, "/tmp/../other")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"source"
            path.write_bytes(DATA)
            self.assertEqual(read_source(path), DATA)
            link = path.with_name("link")
            link.symlink_to(path)
            with self.assertRaises(OSError):
                read_source(link)

    def test_stream_upload_accepts_payload_above_scenario_limit(self):
        payload = b"x" * (MAX_UPLOAD + 3)
        digest = hashlib.sha256(payload).hexdigest()

        class StreamClient(Client):
            def call(self, tool, args):
                reply = super().call(tool, args)
                if tool == "box_file_read":
                    reply.structured["sha256"] = digest
                return reply

        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "candidate"
            source.write_bytes(payload)
            self.assertEqual(inspect_source(source)["sha256"], digest)
            with self.assertRaises(ValueError):
                read_source(source)
            client = StreamClient()
            report = stream_upload(client, source, DEST, Path(tmp) / "stream.jsonl",
                                   "stream-upload-run-01", chunk_bytes=65536)
            self.assertEqual(report["verdict"], "PASS")
            self.assertEqual(report["source"]["size"], len(payload))
            self.assertEqual(client.prefix, len(payload))

    def test_stream_resume_follows_original_next_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "payload"
            source.write_bytes(DATA)
            client = Client()
            client.begin = f"{1:032x}"
            client.originals[client.begin] = {
                "operation_id": client.begin, "state": "SUCCEEDED",
                "action": "box_file_transfer"}
            client.total, client.chunk, client.prefix = len(DATA), 5, 5
            report = stream_resume(client, source, DEST, client.begin,
                                   Path(tmp) / "resume.jsonl", "resume-transfer-run-01")
            self.assertEqual(report["verdict"], "PASS")
            self.assertTrue(report["resumed"])
            self.assertEqual(client.prefix, len(DATA))
            modes = [a["mode"] for t, a in client.calls if t == "box_file_transfer"]
            self.assertNotIn("begin", modes)
            self.assertEqual(modes[-1], "commit")
            offsets = [a["offset"] for t, a in client.calls
                       if t == "box_file_transfer" and a["mode"] == "chunk"]
            self.assertEqual(offsets[0], 5)

    def test_transfer_cli_runs_without_artifact_modules(self):
        import shutil
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for name in ("mcp_lab.py", "mcp_transfer.py", "mcp_testkit.py",
                         "mcp_operation.py", "mcp_suite.py", "mcp_suite_batch.py"):
                shutil.copy(Path(__file__).resolve().parent / name, dest / name)
            proc = subprocess.run(
                [sys.executable, str(dest / "mcp_lab.py"), "--token-file",
                 str(dest / "missing.token"), "transfer-status", "a" * 32],
                cwd=dest, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("mcp_artifact", proc.stderr)
            self.assertNotIn("HandoffError", proc.stderr)
            self.assertIn("ERROR:", proc.stderr)
