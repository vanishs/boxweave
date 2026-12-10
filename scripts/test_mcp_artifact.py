"""Reuse handoff fixtures to test focused Artifact tools."""
import hashlib
import unittest
import uuid

from artifact_handoff import HandoffError
from mcp_artifact import seal_case, publish_case, verify
from test_artifact_handoff import Client, ID, PROJECT

BOX = str(uuid.UUID(int=1))
DEST = {"box_id": BOX, "path": "/tmp/bob-synthetic"}
DATA = b"synthetic artifact bytes"
DIGEST = hashlib.sha256(DATA).hexdigest()


class ArtifactToolsTests(unittest.TestCase):
    def test_verify_pages_and_empty(self):
        for data in (DATA, b""):
            client = Client(data, page=3)
            result = verify(client, project=PROJECT, artifact_id=ID, size=len(data),
                            digest=client.digest)
            self.assertEqual(result["verdict"], "VERIFIED_ARTIFACT")
            self.assertEqual(result["size"], len(data))
            self.assertEqual(client.details, 2)

    def test_fail_closed(self):
        for fault in ("project", "archive", "unsealed", "changed", "range", "offset", "eof"):
            with self.subTest(fault=fault), self.assertRaises(HandoffError):
                verify(Client(DATA, fault=fault), project=PROJECT, artifact_id=ID,
                       size=len(DATA), digest=DIGEST)
        result = verify(Client(DATA, fault="whole"), project=PROJECT, artifact_id=ID,
                        size=len(DATA), digest=DIGEST)
        self.assertEqual(result["verdict"], "DIGEST_MISMATCH")

    def test_composition_preserves_review(self):
        sealed = seal_case(DEST, len(DATA), DIGEST)
        self.assertEqual([s["tool"] for s in sealed["steps"]],
                         ["box_file_read", "artifact_apply", "artifact_read"])
        published = publish_case(ID, len(DATA), DIGEST, DEST)
        self.assertEqual([s["tool"] for s in published["steps"]],
                         ["artifact_read", "box_file_transfer", "box_file_read"])
        for case in (sealed, published):
            self.assertEqual(case["variables"]["expected_sha256"], DIGEST)
        with self.assertRaises(ValueError):
            publish_case("invalid", len(DATA), DIGEST, DEST)

    def test_cli_requires_disposable_opt_in(self):
        from unittest.mock import patch
        from mcp_lab import main
        with patch("mcp_lab.LoopbackMCP") as connect:
            rc = main(["artifact-seal", "--source-box", BOX, "--source-path", DEST["path"],
                       "--size", str(len(DATA)), "--sha256", DIGEST, "--journal", "/tmp/not-used"])
            self.assertNotEqual(rc, 0)
            connect.assert_not_called()
