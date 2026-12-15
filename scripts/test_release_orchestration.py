import json
"""Structural guard for preparation-only workflow, not live Actions proof."""
from pathlib import Path
import unittest
import re
import os
import subprocess
import textwrap


class PreparationWorkflowTests(unittest.TestCase):
    def test_app_token_lifetime_and_stage_permissions(self):
        root=Path(__file__).resolve().parent.parent
        workflow=(root/".github/workflows/v1-release-orchestration.yml").read_text()
        sections=dict(re.findall(r"(?ms)^  ([a-z][a-z0-9-]*):\n(.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)",workflow))
        expected={"prepare":{"contents":"write","pull-requests":"write","checks":"read"},
                  "candidate-bind":{"contents":"write"},
                  "acceptance-bind":{"contents":"write"},
                  "publish-prepared":{"contents":"write"},
                  "closeout":{"contents":"write","pull-requests":"write","checks":"read"},
                  "retire-intent":{"contents":"write","pull-requests":"read"}}
        actual={name for name,body in sections.items() if "actions/create-github-app-token" in body}
        self.assertEqual(actual,set(expected))
        for name,permissions in expected.items():
            body=sections[name]
            timeout=int(re.search(r"(?m)^    timeout-minutes: (\d+)$",body).group(1))
            # Installation tokens expire after one hour. Mint per protected
            # job with a conservative margin, never share into long lanes.
            if name=="publish-prepared":
                self.assertLessEqual(timeout,65,name)
                preflight=body.index("release_publish_prepared.py --public-quota-preflight")
                mint=body.index("actions/create-github-app-token")
                writer=body.index("- name: Verify acceptance and reconcile original release")
                self.assertLess(preflight,mint)
                self.assertLess(mint,writer)
                self.assertIn("timeout-minutes: 15",body[:preflight])
                self.assertIn("timeout-minutes: 45",body[writer:])
                self.assertNotIn("GH_TOKEN:",body[:mint])
            else:
                self.assertLessEqual(timeout,45,name)
            self.assertEqual(dict(re.findall(r"(?m)^          permission-([a-z-]+): (read|write)$",body)),permissions)
            self.assertEqual(body.count("actions/create-github-app-token"),1)
            self.assertNotIn("skip-token-revoke: true",body)
            self.assertIn("GH_TOKEN: ${{ steps.app.outputs.token }}",body)
        for name,body in sections.items():
            if name not in expected:
                self.assertNotIn("BOXWEAVE_RELEASE_APP_PRIVATE_KEY",body)
                self.assertNotIn("steps.app.outputs.token",body)

    def test_manual_default_and_boundary(self):
        root = Path(__file__).resolve().parent.parent
        text = (root/".github/workflows/v1-release-orchestration.yml").read_text()
        capture, tail = text.split("\n  prepare:\n", 1)
        prepare, downstream = tail.split("\n  candidate-build:\n",1)
        self.assertIn("workflow_dispatch:", text)
        self.assertNotIn("\n  push:", text)
        self.assertNotIn("\n  pull_request:", text)
        self.assertIn("default: stable", text)
        self.assertIn("contents: read", capture)
        self.assertNotIn(": write", capture)
        self.assertNotIn("secrets.", capture)
        self.assertIn("persist-credentials: false", text)
        self.assertIn("GITHUB_REF_PROTECTED", capture)
        self.assertIn("release_prepare.py capture", capture)
        self.assertIn("CAPTURE_READ_TOKEN: ${{ github.token }}", capture)
        self.assertNotIn("actions/create-github-app-token", capture)
        self.assertIn("BOXWEAVE_RELEASE_PREPARATION_ENABLED == 'true'", prepare)
        self.assertIn("environment: boxweave-release-preparation", prepare)
        self.assertIn("permission-contents: write", prepare)
        self.assertIn("permission-pull-requests: write", prepare)
        self.assertIn("permission-checks: read", prepare)
        self.assertNotIn("permission-administration", prepare)
        self.assertNotIn("permission-checks: write", prepare)
        self.assertNotIn("actions/setup-go", prepare)
        self.assertIn("release_prepare.py prepare", prepare)
        self.assertNotIn("gh release", text)
        self.assertNotIn("STABLE_PUBLISH_AUTHORIZED", text)
        self.assertNotIn("git push", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("GITHUB_RUN_ID", text)
        self.assertIn("GITHUB_RUN_ATTEMPT", text)
        self.assertIn("needs.capture.outputs.bundle_name", prepare)
        self.assertIn("needs.prepare.outputs.build_new == 'true'", downstream)
        self.assertIn("release_prepared_build.py build",downstream)
        self.assertIn("release_prepared_build.py package",downstream)
        self.assertIn('release_artifact_fetch.py" --prepared',downstream)
        build_and_accept, publication = downstream.split("\n  publish-prepared:\n",1)
        build, rest = build_and_accept.split("\n  candidate-bind:\n",1)
        binding, native = rest.split("\n  native-plan:\n",1)
        native, after_native = native.split("\n  acceptance-bind:\n",1)
        self.assertIn("release_acceptance_reference.py",after_native)
        self.assertIn("environment: boxweave-release-preparation",after_native)
        self.assertNotIn("secrets.",build)
        self.assertNotIn("secrets.",native)
        self.assertIn("environment: boxweave-release-preparation",binding)
        self.assertIn("release_seal_journal.py",binding)
        self.assertIn("BW_CANDIDATE_SEAL_SHA256",native)
        self.assertIn("BOXWEAVE_RELEASE_PUBLICATION_ENABLED == 'true'",publication)
        self.assertIn("name: ${{ needs.publication-review.outputs.publication_environment }}",publication)
        self.assertIn("publication_environment == 'boxweave-release-publication'",publication)
        self.assertIn("publication_environment == 'boxweave-release-preparation'",publication)
        self.assertIn("BW_PUBLICATION_ENVIRONMENT",publication)
        self.assertIn("release_publish_prepared.py",publication)
        self.assertIn("inputs.resume_publication",publication)
        self.assertNotIn("BOXWEAVE_RELEASE_APPROVAL_JSON",text)
        self.assertNotIn("BOXWEAVE_RELEASE_APPROVAL_MODE",text)
        self.assertIn("needs.publication-review.result == 'success'",publication)
        self.assertNotIn("needs.publication-review.result == 'skipped'",publication)
        review=downstream.split("\n  publication-review:\n",1)[1].split("\n  publish-prepared:\n",1)[0]
        self.assertNotIn("secrets.",review)
        self.assertNotIn(": write",review)
        self.assertIn("release_native_approval.py",review)
        self.assertIn("Retain immutable publication review packet",review)
        self.assertNotIn("go build",publication)
        _, closeout = publication.split("\n  closeout:\n",1)
        self.assertIn("BOXWEAVE_RELEASE_CLOSEOUT_ENABLED == 'true'",closeout)
        self.assertIn("environment: boxweave-release-closeout",closeout)
        self.assertIn("release_closeout_ci.py",closeout)
        self.assertIn("needs.publish-prepared.result == 'success'",closeout)
        self.assertNotIn("release_publish_prepared.py",closeout)
        self.assertNotIn("overwrite: true",downstream)
        self.assertNotIn("inputs.review_json", text)
        self.assertNotIn("REVIEW_JSON", text)
        self.assertNotIn("--reviews", capture)
        self.assertIn("inputs.stable_review_decision",capture)
        self.assertIn("inputs.rc_review_decision",capture)
        self.assertIn("inputs.review_capture_only",prepare)
        self.assertIn("!inputs.review_capture_only",prepare)
        self.assertIn("!inputs.review_capture_only",review)
        self.assertIn("!inputs.review_capture_only",publication)
        self.assertIn("needs: validate-inputs",capture)
        self.assertIn("needs.validate-inputs.result == 'success'",publication)

    def test_rc_rebuild_cache_matches_existing_setup_go_key_without_saving(self):
        import tempfile
        root=Path(__file__).resolve().parent.parent
        workflow=(root/".github/workflows/v1-release-orchestration.yml").read_text()
        build=workflow.split("\n  candidate-build:\n",1)[1].split("\n  candidate-package:\n",1)[0]
        self.assertIn("cache: ${{ needs.prepare.outputs.lightweight_rc != 'true' }}",build)
        self.assertIn("needs.prepare.outputs.tag != format('v{0}-rc.1', fromJSON(needs.prepare.outputs.claim).source_version)",build)
        self.assertIn("hashFiles('rc-source/go.sum')",build)
        self.assertIn("uses: actions/cache/restore@v4",build)
        self.assertNotIn("actions/cache/save",build)
        self.assertNotIn("restore-keys:",build)
        step=build.split("      - name: Resolve restore-only Go cache for RC rebuild\n",1)[1].split("      - name:",1)[0]
        script=textwrap.dedent(step.split("        run: |\n",1)[1])
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            output=directory/"output"
            (directory/"node").write_text("#!/bin/sh\necho \"$FAKE_ARCH\"\n")
            (directory/"go").write_text("#!/bin/sh\ncase \"$2\" in GOMODCACHE) echo /fixture/go/pkg/mod;; GOCACHE) echo /fixture/.cache/go-build;; *) exit 1;; esac\n")
            for name in ("node","go"):
                (directory/name).chmod(0o700)
            env={**os.environ,"PATH":tmp+":"+os.environ["PATH"],"GITHUB_OUTPUT":str(output),
                 "RUNNER_OS":"Linux","ImageOS":"ubuntu24","GO_VERSION":"1.26.10",
                 "DEPENDENCY_HASH":"a"*64}
            for arch in ("x64","arm64"):
                output.write_text("")
                subprocess.run(["bash","-c",script],env={**env,"FAKE_ARCH":arch},check=True)
                self.assertEqual(output.read_text(),
                    "paths<<CACHE_PATHS\n/fixture/go/pkg/mod\n/fixture/.cache/go-build\nCACHE_PATHS\n"
                    +f"key=setup-go-Linux-{arch}-ubuntu24-go-1.26.10-"+ "a"*64+"\n")
            for change in ({"DEPENDENCY_HASH":""},{"GO_VERSION":"invalid"},{"FAKE_ARCH":"unsupported"},{"ImageOS":"unknown"}):
                output.write_text("")
                result=subprocess.run(["bash","-c",script],env={**env,"FAKE_ARCH":"x64",**change})
                self.assertNotEqual(result.returncode,0)
                self.assertEqual(output.read_text(),"")

    def test_lightweight_rc_workflow_separates_controller_and_candidate(self):
        root=Path(__file__).resolve().parent.parent
        workflow=(root/".github/workflows/v1-release-orchestration.yml").read_text()
        def job(name):
            return re.split(r"\n  [a-z][a-z0-9-]*:\n",workflow.split("\n  "+name+":\n",1)[1],maxsplit=1)[0]
        self.assertIn("pull-requests: read",job("capture"))
        for name in ("candidate-build","candidate-package","candidate-recover"):
            section=job(name)
            self.assertIn("path: rc-source",section)
            self.assertIn("&& github.sha || needs.prepare.outputs.source",section)
            self.assertIn("--root",section)
            self.assertNotIn("secrets.",section)
            self.assertNotIn(": write",section)
        for name in ("prepared-n2","prepared-s25"):
            self.assertIn("needs.prepare.outputs.lightweight_rc != 'true'",job(name))
        for name in ("publication-review","publish-prepared"):
            section=job(name)
            self.assertIn("needs.prepare.outputs.lightweight_rc == 'true' && needs.candidate-bind.result == 'success'",section)
            self.assertIn("needs.prepare.outputs.lightweight_rc != 'true' && needs.prepared-crosswalk.result == 'success'",section)
            self.assertNotIn("path: rc-source",section)
            self.assertIn("BOXWEAVE_RELEASE_LIGHTWEIGHT_RC_AUTOMATIC",section)
        self.assertIn("needs.publication-review.outputs.lightweight_rc != 'true'",job("closeout"))
        self.assertIn("needs.publication-review.outputs.closeout_only == 'true' && needs.publish-prepared.result == 'skipped'",job("closeout"))
        self.assertIn("needs.publication-review.result == 'success'",job("closeout"))

    def test_diagnose_retire_and_publication_routes_exclusive(self):
        root=Path(__file__).resolve().parent.parent
        workflow=(root/".github/workflows/v1-release-orchestration.yml").read_text()
        capture=workflow.split("\n  capture:\n",1)[1].split("\n  prepare:\n",1)[0]
        publish=workflow.split("\n  publish-prepared:\n",1)[1].split("\n  closeout:\n",1)[0]
        retire=workflow.split("\n  retire-intent:\n",1)[1].split("\n  diagnose-intent:\n",1)[0]
        diagnose=workflow.split("\n  diagnose-intent:\n",1)[1]
        for section in (capture,publish):
            self.assertIn("inputs.diagnose_intent == ''",section)
            self.assertIn("inputs.retire_intent == ''",section)
        self.assertIn("inputs.diagnose_intent == ''",retire)
        self.assertIn("inputs.retire_intent == ''",diagnose)
        for section in (retire,diagnose):
            self.assertIn("inputs.resume == ''",section)
            self.assertIn("inputs.resume_publication == ''",section)
        self.assertNotIn("secrets.",diagnose)
        self.assertNotIn(": write",diagnose)
        self.assertNotIn("BOXWEAVE_RELEASE_RETIREMENT_JSON",retire)
        self.assertIn("RETIRE_REASON",retire)
        self.assertIn("ACTIONS_READ_TOKEN",workflow.split("\n  prepare:\n",1)[1].split("\n  candidate-build:\n",1)[0])
        self.assertIn("release_diagnostics.py",diagnose)

    def test_dispatch_input_validation_executes(self):
        root=Path(__file__).resolve().parent.parent
        workflow=(root/".github/workflows/v1-release-orchestration.yml").read_text()
        validator=workflow.split("\n  validate-inputs:\n",1)[1].split("\n  capture:\n",1)[0]
        script=textwrap.dedent(validator.split("        run: |\n",1)[1])
        default={"RESUME":"","RESUME_PUBLICATION":"","RETIRE":"","DIAGNOSE":"",
                 "STABLE_REVIEW_DECISION":"automatic","RC_REVIEW_DECISION":"automatic",
                 "REVIEW_RUN_ID":"","REVIEW_ATTEMPT":"1","STABLE_REVIEW_REASON":"",
                 "RC_REVIEW_REASON":"","REVIEW_CAPTURE_ONLY":"false"}
        for values,ok in (({},True),({"CHANNEL":"rc","RC_SOURCE":"#42"},True),
                          ({"CHANNEL":"rc","RC_SOURCE":"feat/topic"},True),
                          ({"CHANNEL":"stable","RC_SOURCE":"#42"},False),
                          ({"CHANNEL":"rc","RC_SOURCE":"#42","RESUME":"x"},False),
                          ({"CHANNEL":"rc","RC_EXPECTED_SOURCE":"bad"},False),
                          ({"RESUME_PUBLICATION":"x"},True),({"DIAGNOSE":"x"},True),
                          ({"RETIRE":"x"},True),({"RESUME":"x"},True),
                          ({"RETIRE_REASON":"REVIEWED_ABANDONMENT"},False),
                          ({"RETIRE":"x","RETIRE_REASON":"REVIEWED_ABANDONMENT"},True),
                          ({"RETIRE":"x","RETIRE_REASON":"INVALID"},False),
                          ({"RESUME":"x","RESUME_PUBLICATION":"x"},False),
                          ({"RESUME_PUBLICATION":"x","STABLE_REVIEW_DECISION":"patch","STABLE_REVIEW_REASON":"x","REVIEW_RUN_ID":"42"},False),
                          ({"DIAGNOSE":"x","REVIEW_CAPTURE_ONLY":"true"},False),
                          ({"RETIRE":"x","REVIEW_CAPTURE_ONLY":"true"},False),
                          ({"RESUME":"x","REVIEW_CAPTURE_ONLY":"true"},False),
                          ({"REVIEW_CAPTURE_ONLY":"true"},True),
                          ({"REVIEW_CAPTURE_ONLY":"true","STABLE_REVIEW_DECISION":"patch","STABLE_REVIEW_REASON":"reviewed","REVIEW_RUN_ID":"42"},False),
                          ({"STABLE_REVIEW_DECISION":"patch","REVIEW_RUN_ID":"42","STABLE_REVIEW_REASON":"reviewed"},True),
                          ({"RC_REVIEW_DECISION":"patch","REVIEW_RUN_ID":"42","RC_REVIEW_REASON":"reviewed"},True),
                          ({"STABLE_REVIEW_DECISION":"minor","RC_REVIEW_DECISION":"patch","REVIEW_RUN_ID":"42",
                            "STABLE_REVIEW_REASON":"stable","RC_REVIEW_REASON":"rc"},True),
                          ({"STABLE_REVIEW_DECISION":"patch","REVIEW_RUN_ID":"42","RC_REVIEW_REASON":"wrong"},False),
                          ({"STABLE_REVIEW_REASON":"stray"},False),
                          ({"REVIEW_RUN_ID":"42"},False),
                          ({"RC_REVIEW_DECISION":"major-or-unknown","REVIEW_RUN_ID":"42","RC_REVIEW_REASON":"reviewed"},True),
                          ({"RC_REVIEW_DECISION":"patch","REVIEW_RUN_ID":"42","RC_REVIEW_REASON":"reviewed","REVIEW_ATTEMPT":"0"},False)):
            with self.subTest(values=values):
                result=subprocess.run(["bash","-c",script],env={**os.environ,**default,**values},capture_output=True)
                self.assertEqual(result.returncode==0,ok)
        source="a"*40
        for values,ok in (({"REQUEST_SOURCE":source,"REQUEST_COMMENT":"12","GITHUB_SHA":source},True),
                          ({"REQUEST_SOURCE":source,"REQUEST_COMMENT":"12","GITHUB_SHA":"b"*40},False),
                          ({"REQUEST_SOURCE":source,"REQUEST_COMMENT":"","GITHUB_SHA":source},False),
                          ({"REQUEST_SOURCE":"","REQUEST_COMMENT":"12"},False),
                          ({"REQUEST_SOURCE":source,"REQUEST_COMMENT":"arbitrary","GITHUB_SHA":source},False)):
            with self.subTest(values=values):
                result=subprocess.run(["bash","-c",script],env={**os.environ,**default,**values},capture_output=True)
                self.assertEqual(result.returncode==0,ok)
        for job in ("capture","retire-intent","diagnose-intent"):
            # The actual job header is examined before the step list.
            section=workflow.split("\n  "+job+":\n",1)[1].split("\n    steps:",1)[0]
            self.assertIn("needs: validate-inputs",section)

    def test_ordinary_recovery_preserves_native_checkout_and_runs_current_control(self):
        workflow=(Path(__file__).resolve().parent.parent/".github/workflows/v1-release-orchestration.yml").read_text()
        sections=dict(re.findall(r"(?ms)^  ([a-z][a-z0-9-]*):\n(.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)",workflow))
        self.assertIn("controller_recovery: ${{ steps.prepare.outputs.controller_recovery }}",sections["prepare"])
        for name in ("candidate-recover","prepared-n2","prepared-s25","prepared-crosswalk"):
            body=sections[name]
            self.assertIn("needs.prepare.outputs.controller_recovery == 'true'",body)
            self.assertIn('worktree add --detach --quiet "$control" "$GITHUB_SHA"',body)
            self.assertIn('release_controller_recovery.py" --candidate "$PWD"',body)
            self.assertIn('BW_RELEASE_CONTROL_ROOT',body)
            self.assertNotIn("secrets.",body)
        for name,script in (("prepared-n2","n2_installed_lifecycle.sh"),("prepared-s25","s25_bridgehead_lab.sh")):
            body=sections[name]
            self.assertIn("ref: ${{ needs.prepare.outputs.source }}",body)
            self.assertIn("--local-only",body)
            self.assertIn('release_artifact_fetch.py" --prepared --root "$PWD"',body)
            self.assertIn("sh scripts/"+script,body)
            self.assertIn("python3 scripts/release_prepared_evidence.py receipt",body)
        self.assertIn("--require-bound",sections["prepared-crosswalk"])
        self.assertIn("ACTIONS_READ_TOKEN: ${{ github.token }}",sections["candidate-bind"])
        for name in ("publication-review","publish-prepared"):
            self.assertIn("needs.prepare.outputs.controller_recovery == 'true') && github.sha",sections[name])
            self.assertIn("BW_CONTROLLER_RECOVERY: ${{ needs.prepare.outputs.controller_recovery }}",sections[name])

    def test_native_lane_and_env_parity(self):
        root=Path(__file__).resolve().parent.parent
        new=(root/".github/workflows/v1-release-orchestration.yml").read_text()
        old=(root/".github/workflows/v1-n2-installed-lifecycle.yml").read_text()
        n2=new.split("\n  prepared-n2:\n",1)[1].split("\n  prepared-s25:\n",1)[0]
        from release_prepared_evidence import required_lanes
        self.assertEqual(sorted(json.loads(re.search(r"mode: .*?\|\| '(\[.*?\])'",old)[1])),
                         sorted(set(required_lanes())-{"s25"}))
        self.assertIn("mode: ${{ fromJSON(needs.native-plan.outputs.n2_modes) }}",n2)
        for line in old.splitlines():
            if re.match(r"      (P1B_|P2_R3_|PR178_|PR182_)",line):
                self.assertIn(line,n2)
        self.assertIn("Require original installed lane assertions",n2)
        self.assertIn("Require original S25 assertions",new)
        self.assertIn('scripts/release_acceptance.py" --root "$PWD" --output',new)
        self.assertNotIn("go build",n2)
        # Exact pinned checkout and seal, never live v1 equality during native work.
        native=new.split("\n  prepared-n2:\n",1)[1].split("\n  publication-review:\n",1)[0]
        self.assertNotIn("git/ref/heads/v1",native)
        self.assertIn('test "$(git rev-parse HEAD)" = "$N2_EXACT_HEAD"',native)
        self.assertIn('test "$(git rev-parse HEAD)" = "$P1B_S25_EXACT_HEAD"',native)


if __name__ == "__main__":
    unittest.main()
