"""Independent endpoint evidence oracles; no installed controller mutation."""
import copy
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import Mock, patch

from mcp_endpoint_evidence import snapshot, unchanged, drift_refused, stale_socket, unknown_delete, chain_payload
from mcp_endpoint_payload import socket_identity
from test_bob_fixture_handoff import client_fixture, BOX

FID = "1" * 32
INNER = "2" * 32
ORIG = "3" * 32
NATIVE = "12345678-1234-4234-8234-123456789abc"
ROOT = "/var/lib/boxweave/endpoints/"


def row(fid, target):
    return {"forward_id": fid, "box_id": BOX, "incarnation": BOX,
            "operation_id": fid, "native_verified": True, "state": "CONFIRMED",
            "endpoints": {"listen": {"type":"unix","path":ROOT+fid+".sock"},
                          "connect":{"type":"unix","path":target}}}


def connected(value):
    c = client_fixture()
    c.call.return_value = Mock(structured={"forwards":[value]})
    return c


class EvidenceTests(unittest.TestCase):
    def test_restart_and_inode_drift(self):
        r = row(FID, "/run/test.sock")
        c = connected(r)
        with patch("mcp_endpoint_evidence.socket_identity",return_value={"mode":0o660,"inode":12}):
            before = snapshot(c,BOX,FID,local_socket=True)
        after = copy.deepcopy(before)
        self.assertEqual(unchanged(before,after)["identity"],"UNCHANGED")
        after["socket"]["inode"] = 13
        after["native_verified"] = False
        with self.assertRaises(ValueError):
            unchanged(before,after)
        deletion = {"action":"endpoint_forward_delete","state":"FAILED","box_uuid":BOX,
                    "error_class":"FORWARD_ENDPOINT_ORIGINAL_EVIDENCE_UNVERIFIED",
                    "resources":[{"type":"forward","role":"affected","id":FID}]}
        self.assertEqual(drift_refused(before,after,copy.deepcopy(after),deletion)["identity"],"DRIFT_DETECTED")
        with self.assertRaises(ValueError):
            drift_refused(before,after,copy.deepcopy(after),dict(deletion,native_operation_id=NATIVE))
        with self.assertRaises(ValueError):
            drift_refused(before,after,copy.deepcopy(after),dict(deletion,resources=[]))
        r["endpoints"]["listen"]["path"] = "/tmp/foreign.sock"
        with self.assertRaises(ValueError):
            snapshot(c,BOX,FID)

    def test_actual_stale_socket_no_unlink(self):
        with tempfile.TemporaryDirectory(prefix="bw-evidence-",dir="/tmp") as d:
            p = str(Path(d)/"stale.sock")
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
                s.bind(p)
                s.listen()
                original = socket_identity(p)
                with self.assertRaises(ValueError):
                    stale_socket(p,original)
            result = stale_socket(p,original)
            self.assertFalse(result["cleanup_authorized"])
            self.assertEqual(socket_identity(p),original)

    def test_real_unknown_protection_evidence(self):
        r = row(FID,"/run/test.sock")
        c = connected(r)
        before = snapshot(c,BOX,FID)
        r["state"],r["operation_id"],r["native_verified"] = "PENDING",ORIG,False
        c.operation_get.return_value = {"operation_id":ORIG,"state":"UNKNOWN",
            "action":"endpoint_forward_delete","box_uuid":BOX,"native_operation_id":NATIVE,
            "resources":[{"type":"forward","role":"affected","id":FID}]}
        diagnosis = {"original_operation_id":ORIG,"original_native_operation_id":NATIVE,
                     "claim_protection":"RETAINED","disposition":"BLOCKED",
                     "unknown_incident":{"synthetic":False,"unknown_source":"SYSTEM"},
                     "reason":"FORWARD_ORIGINAL_TERMINAL_UNVERIFIED"}
        def call(tool,args):
            if tool=="operation_recover":
                self.assertEqual(args,{"operation_id":ORIG,"mode":"inspect"})
                return Mock(structured={"diagnosis":diagnosis,"native_retried":False})
            if tool=="endpoint_forward_list":
                return Mock(structured={"forwards":[r]})
            raise AssertionError(tool)
        c.call.side_effect = call
        self.assertEqual(unknown_delete(c,ORIG,before)["protection"],"RETAINED")
        diagnosis["unknown_incident"]["synthetic"] = True
        with self.assertRaises(ValueError):
            unknown_delete(c,ORIG,before)

    def test_existing_chain_requires_exact_links(self):
        outer = row(FID,ROOT+INNER+".sock")
        inner = row(INNER,"@fixture")
        a,b = connected(outer),connected(inner)
        with patch("mcp_endpoint_evidence.socket_identity",return_value={"mode":0o660,"inode":12}), \
             patch("mcp_endpoint_evidence.probe",return_value={"payload":"PASS","fd":True}) as probe:
            result = chain_payload([(a,BOX,FID),(b,BOX,INNER)])
            self.assertEqual(result["scope"],"EXISTING_CHAIN_PAYLOAD_ONLY")
            probe.assert_called_once_with("unix",ROOT+FID+".sock",fd=True)
            outer["endpoints"]["connect"]["path"] = "/tmp/unrelated"
            with self.assertRaises(ValueError):
                chain_payload([(a,BOX,FID),(b,BOX,INNER)])
            probe.assert_called_once()


if __name__ == "__main__":
    unittest.main()
