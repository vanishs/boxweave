"""Source checks for the S2 project-quota state helper and witness scripts."""
import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "scripts/s2_project_quota_state.py"
SPEC = importlib.util.spec_from_file_location("s2_project_quota_state", HELPER)
quota_state = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(quota_state)


class ProjectQuotaStateTests(unittest.TestCase):
    def test_hard_limit_uses_1024_byte_quota_units(self):
        self.assertEqual(quota_state.hard_limit_bytes(2097152), 2147483648)
        with self.assertRaises(ValueError):
            quota_state.hard_limit_bytes(0)

    def test_helper_refuses_missing_path(self):
        result = subprocess.run(
            [sys.executable, str(HELPER)],
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("PATH", result.stderr)

    def test_witness_scripts_keep_exact_limit_and_one_block_kernel_proof(self):
        helper = HELPER.read_text()
        mcp = (ROOT / "scripts/s2_mcp_quota_witness.sh").read_text()
        native = (ROOT / "scripts/s2_native_guest_quota_witness.sh").read_text()
        self.assertIn("Q_GETQUOTA", helper)
        self.assertIn("FS_IOC_FSGETXATTR", helper)
        for text in (mcp, native):
            self.assertIn("scripts/s2_project_quota_state.py", text)
            self.assertIn("Disk quota exceeded", text)
            self.assertIn("setpriv --bounding-set=-sys_resource --nnp", text)
            self.assertIn("one filesystem block", text)
        self.assertIn("S2_MCP_QUOTA_POSTEXEC_ONE_BLOCK_KERNEL_REFUSAL=PASS", mcp)
        self.assertIn("S2_NATIVE_GUEST_QUOTA_ONE_BLOCK_KERNEL_REFUSAL=PASS", native)
        self.assertIn('[ "$mcp_after" -le "$mcp_limit" ]', mcp)
        self.assertIn('[ "$quota_used_output" -gt "$quota_limit" ]', native)


if __name__ == "__main__":
    unittest.main()
