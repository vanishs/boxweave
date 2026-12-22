"""Read-only original observer and output verification tests."""
import base64
import hashlib
import unittest
from types import SimpleNamespace

from mcp_operation import observe
from mcp_testkit import MCPProtocolError, MCPToolError

OID = "a"*32


class Client:
    def __init__(self, state="SUCCEEDED", exit_code=0, bad=None):
        self.state, self.exit_code, self.bad = state, exit_code, bad
        self.calls = []
        self.data = {"stdout": bytes(range(256))*300, "stderr": b"other"}

    def call(self, tool, args):
        self.calls.append((tool, args))
        if tool == "operation_get":
            reply = {"operation": {"operation_id": OID, "action": "box_exec", "state": self.state},
                     "diagnostic": {"guest_exit_code": self.exit_code,
                                    "command_success": self.exit_code == 0}}
            if self.bad == "identity":
                reply["operation"]["operation_id"] = "b"*32
        elif tool == "operation_output_get":
            data = self.data[args["stream"]]
            offset = args["offset"]
            length = 1 if self.bad == "short_pages" else args["limit"]
            raw = data[offset:offset+length]
            reply = {"operation_id": OID, "stream": args["stream"], "offset": offset,
                     "next_offset": offset+len(raw), "exit_code": self.exit_code,
                     "command_success": self.exit_code == 0, "format": "base64",
                     "content_base64": base64.b64encode(raw).decode(),
                     "availability": "available", "ended": offset+len(raw) == len(data),
                     "truncated": False}
            if self.bad == "cursor":
                reply["next_offset"] += 1
            if self.bad == "expired":
                reply["availability"] = "expired"
            if self.bad == "truncated":
                reply["truncated"] = True
        else:
            raise AssertionError("unexpected call")
        return SimpleNamespace(structured=reply)


class BusyClient(Client):
    def __init__(self):
        super().__init__()
        self.busy = 1

    def call(self, tool, args):
        if tool == "operation_get" and self.busy:
            self.busy -= 1
            self.calls.append((tool, args))
            raise MCPToolError("busy", diagnostic={
                "code": "RESOURCE_BUSY", "category": "NORMAL_WAIT",
                "admission": "NOT_ADMITTED", "original_state": "VERIFYING",
                "next_action": {"kind": "READ_OPERATION", "tool": "operation_get",
                                "operation_id": OID, "wait_ms": 0},
            })
        return super().call(tool, args)


class OperationTests(unittest.TestCase):
    def test_binary_pages_and_exit(self):
        c = Client(exit_code=7)
        result = observe(c, OID, exec_output=True, expected_exit=7)
        self.assertEqual(result["verdict"], "EXEC_VERIFIED")
        self.assertEqual(result["streams"][0]["sha256_observed"],
                         hashlib.sha256(c.data["stdout"]).hexdigest())
        self.assertEqual(result["streams"][0]["pages"], 2)
        self.assertEqual(result["streams"][1]["bytes_observed"], 5)
        self.assertNotIn("output_text", result["streams"][0])
        kept = observe(Client(exit_code=7), OID, exec_output=True, expected_exit=7,
                       keep_output=True)
        self.assertIsNone(kept["streams"][0]["output_text"])
        self.assertEqual(kept["streams"][0]["output_base64"],
                         base64.b64encode(bytes(range(256)) * 300).decode())
        self.assertEqual(kept["streams"][1]["output_text"], "other")
        self.assertEqual(observe(Client(exit_code=7), OID, exec_output=True)["verdict"], "EXIT_MISMATCH")

    def test_resource_busy_polls_original(self):
        c = BusyClient()
        result = observe(c, OID, seconds=1)
        self.assertEqual(result["verdict"], "OPERATION_SUCCEEDED")
        self.assertGreaterEqual(sum(name == "operation_get" for name, _ in c.calls), 2)

    def test_unknown_timeout_and_failed_no_output(self):
        for state, verdict in (("UNKNOWN", "UNKNOWN"), ("VERIFYING", "WAIT_EXPIRED"),
                               ("FAILED", "TERMINAL_NON_SUCCESS")):
            with self.subTest(state=state):
                c = Client(state=state)
                self.assertEqual(observe(c, OID, seconds=0, exec_output=True)["verdict"], verdict)
                self.assertEqual([name for name, _ in c.calls], ["operation_get"])

    def test_incomplete_output(self):
        for kwargs, coverage in (({"bad": "expired"}, "UNAVAILABLE"),
                                 ({"bad": "truncated"}, "TRUNCATED")):
            result = observe(Client(**kwargs), OID, exec_output=True)
            self.assertEqual(result["verdict"], "OUTPUT_INCOMPLETE")
            self.assertEqual(result["streams"][0]["coverage"], coverage)
        result = observe(Client(), OID, exec_output=True, max_stream_bytes=10)
        self.assertEqual(result["verdict"], "OUTPUT_INCOMPLETE")
        self.assertEqual(result["streams"][0]["coverage"], "BYTE_LIMIT")
        result = observe(Client(bad="short_pages"), OID, exec_output=True)
        self.assertEqual(result["streams"][0]["coverage"], "PAGE_LIMIT")
        self.assertEqual(result["streams"][0]["pages"], 512)

    def test_reject_inconsistent_original_and_cursor(self):
        for bad in ("identity", "cursor"):
            with self.assertRaises(MCPProtocolError):
                observe(Client(bad=bad), OID, exec_output=True)

    def test_invalid_original_no_call(self):
        c = Client()
        with self.assertRaises(ValueError):
            observe(c, "not-an-id")
        self.assertEqual(c.calls, [])
        with self.assertRaises(ValueError):
            observe(c, OID, keep_output=True)
