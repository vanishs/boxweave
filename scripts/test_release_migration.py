"""Source-level migration guards; not a proof of live GitHub scheduling."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class MigrationTests(unittest.TestCase):
    def test_unified_only_publication_and_nonrelease_candidate_workflows(self):
        workflows = ROOT / ".github/workflows"
        rc = (workflows / "v1-release.yml").read_text()
        stable = (workflows / "v1-stable-release.yml").read_text()
        unified = (workflows / "v1-release-orchestration.yml").read_text()
        for source in (rc, stable):
            for forbidden in ("\n  publish:\n", "contents: write", "gh release create",
                              "BOXWEAVE_RELEASE_ROUTE", "actions/create-github-app-token"):
                self.assertNotIn(forbidden,source)
        quality = (workflows / "quality-gate.yml").read_text()
        self.assertIn("workflow_call:",rc)
        self.assertIn('branches: ["release/v1.*-rc.*"]',rc)
        self.assertIn("pull_request:",quality)
        self.assertIn("uses: ./.github/workflows/v1-release.yml",quality)
        self.assertIn("workflow_dispatch:",stable)
        self.assertIn("group: v1-stable-candidate-readonly",stable)
        self.assertNotIn("group: v1-release-orchestration",rc+stable)
        self.assertIn("group: v1-release-orchestration",unified)
        for name in ("prepare", "candidate-bind", "publish-prepared", "closeout"):
            job=unified.split("\n  "+name+":\n",1)[1]
            self.assertIn("vars.BOXWEAVE_RELEASE_ROUTE == 'unified'",job.split("\n    runs-on:",1)[0])
        self.assertNotIn("cancel-in-progress: true",unified)

    def test_delivery_distinguishes_publication_and_selector(self):
        import test_release_publication as fixture
        import release_closeout_ci as ci
        import release_closeout as closeout
        import test_release_closeout as metadata
        f=fixture.PublicationTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.test_stable_latest_policy()
        result=ci.delivery(f.row)
        self.assertEqual(result["stable_selector"],"NOT_CONFIRMED")
        self.assertEqual(result["host_deployment"],"NOT_PERFORMED")
        api=metadata.API(f.row)
        row=closeout.begin(f.store,api,f.row)
        for _ in range(4):
            row=closeout.advance(f.store,api,row)
        self.assertEqual(ci.delivery(row)["stable_selector"],"PROMOTION_RECORDED")
        self.assertEqual(ci.delivery(row)["closeout_stage"],"COMPLETE")

    def test_entrypoints_independently_require_route(self):
        for name in ("release_prepare.py", "release_seal_journal.py",
                     "release_publish_prepared.py", "release_closeout_ci.py"):
            self.assertIn('get("BOXWEAVE_RELEASE_ROUTE")', (ROOT/"scripts"/name).read_text())


if __name__ == "__main__":
    unittest.main()
