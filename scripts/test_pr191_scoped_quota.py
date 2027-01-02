"""Source-only refusal regression; never execute a quota workload."""
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class QuotaBoundaryTests(unittest.TestCase):
    def test_non_hosted_environment_refuses(self):
        env = dict(os.environ, GITHUB_ACTIONS="false", RUNNER_ENVIRONMENT="local")
        for name in ("s2_ext4_quota_pool_lab.sh", "s2_mcp_quota_witness.sh",
                     "pr191_scoped_s2_quota.sh", "pr191_scoped_s2_direct_quota.sh",
                     "s2_native_guest_quota_witness.sh", "pr191_scoped_noquota_lab.sh"):
            with self.subTest(name=name):
                result = subprocess.run(["sh", "-e", str(ROOT / "scripts" / name)],
                                        env=env, capture_output=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)

    def test_fixture_source_extraction_preserves_native_oracles(self):
        old = (ROOT / "scripts/accept_s2_native.sh").read_text()
        setup = (ROOT / "scripts/s2_ext4_quota_pool_lab.sh").read_text()
        witness = (ROOT / "scripts/s2_mcp_quota_witness.sh").read_text()
        installed = (ROOT / "scripts/pr191_scoped_s2_quota.sh").read_text()
        n2 = (ROOT / "scripts/n2_installed_lifecycle.sh").read_text()
        for name in ("s2_ext4_quota_pool_lab.sh", "s2_mcp_quota_witness.sh"):
            self.assertIn(". scripts/" + name, old)
        self.assertIn("S2_NATIVE_EXT4_PROJECT_QUOTA_BACKING_CONFIGURED=PASS", setup)
        self.assertIn("S2_MCP_REAL_GUEST_QUOTA_ORIGINAL_RECEIPT_OUTPUT_EXIT_ONE=PASS", witness)
        self.assertIn("scripts/s2_project_quota_state.py", witness)
        self.assertIn("S2_MCP_QUOTA_POSTEXEC_ONE_BLOCK_KERNEL_REFUSAL=PASS", witness)
        self.assertIn("S2_MCP_NATIVE_OUTPUT_404_TYPED_WITHOUT_FALSE_EXPIRY=PASS", witness)
        self.assertIn(". scripts/s2_mcp_quota_witness.sh", installed)
        self.assertLess(n2.index(". scripts/s2_ext4_quota_pool_lab.sh"),
                        n2.index("sudo sh install.sh --plan --scoped-peer-fresh"))
        self.assertIn("P1B_SCOPED_QUOTA_FIXED_LEDGER_AND_NATIVE_ABSENCE=PASS", installed)
        direct = (ROOT / "scripts/pr191_scoped_s2_direct_quota.sh").read_text()
        native = (ROOT / "scripts/s2_native_guest_quota_witness.sh").read_text()
        self.assertIn(". scripts/s2_native_guest_quota_witness.sh", old)
        self.assertIn(". scripts/s2_native_guest_quota_witness.sh", direct)
        self.assertIn(". scripts/pr191_scoped_s2_direct_quota.sh", installed)
        self.assertIn("S2_NATIVE_REAL_GUEST_RECORDED_EXEC_QUOTA_PARTIAL_OUTPUT=PASS", native)
        self.assertIn("scripts/s2_project_quota_state.py", native)
        self.assertIn("S2_NATIVE_GUEST_QUOTA_ONE_BLOCK_KERNEL_REFUSAL=PASS", native)
        self.assertIn("P1B_SCOPED_DIRECT_NATIVE_NO_SYNTHETIC_MCP_RECEIPTS=PASS", direct)
        self.assertNotIn("incus delete", direct)
        self.assertIn("quota_mcp cleanup", direct)
        noquota=(ROOT/"scripts/pr191_scoped_noquota_lab.sh").read_text()
        self.assertIn("-O ^quota,^project",noquota)
        self.assertIn("P1B_SCOPED_NOQUOTA_SEPARATE_EXT4_NO_PROJECT_QUOTA=PASS",noquota)
        self.assertLess(n2.index(". scripts/pr191_scoped_noquota_lab.sh"),n2.index("sudo sh install.sh --plan --scoped-peer-fresh"))
        self.assertIn("P1B_SCOPED_NOQUOTA_INSTALLED_ROOT_AND_RESTRICTED_WARNING=PASS",n2)
        self.assertIn("P1B_SCOPED_INDEPENDENT_EDQUOT_REAL_KERNEL_REFUSAL=PASS",native)
        self.assertIn("Disk quota exceeded",native)
        self.assertIn("setpriv --bounding-set=-sys_resource --nnp",native)
        self.assertIn('test "$physical_available" -gt',native)



    def test_edquot_postimage_uses_kernel_parity_not_unrelated_live_delta(self):
        import json
        import tempfile

        native = (ROOT / "scripts/s2_native_guest_quota_witness.sh").read_text()
        # Exercise the actual embedded post-EDQUOT oracle without starting
        # Incus or allocating physical quota. The one-use native job retains
        # its own independent kernel EDQUOT test.
        oracle = native.split("<<'EDQUOT'\\n", 1)[1].split("\\nEDQUOT", 1)[0]
        limit = 2147483648
        reclaimed = 709181440
        filled = limit
        filler = 1200000000
        post = reclaimed + 8986624  # observed 8.6MiB live-accounting delta

        with tempfile.TemporaryDirectory() as d:
            sample = Path(d) / "post.json"

            def check(used, kernel_used=None, hard=None):
                sample.write_text(json.dumps({"metadata": {"usage": {
                    "used": used, "total": limit}}}))
                args = ["python3", "-", str(sample), str(limit),
                        str(reclaimed), str(filled), str(filler),
                        str(used if kernel_used is None else kernel_used),
                        str(limit if hard is None else hard)]
                return subprocess.run(args, input=oracle, text=True,
                                      capture_output=True, timeout=5)

            good = check(post)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertIn("P1B_SCOPED_INDEPENDENT_EDQUOT_REAL_KERNEL_REFUSAL=PASS", good.stdout)
            # Independent kernel truth and the hard limit are still mandatory.
            self.assertNotEqual(check(post, kernel_used=post + 1).returncode, 0)
            self.assertNotEqual(check(post, hard=limit - 1024).returncode, 0)
            self.assertNotEqual(check(limit + 4096).returncode, 0)
            # A large reallocation that consumes the proven reclamation
            # remains a failure; the test does not drop postimage checking.
            self.assertNotEqual(check(filled - filler // 2 + 1).returncode, 0)


if __name__ == "__main__":
    unittest.main()
