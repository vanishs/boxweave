"""Offline tests for typed BOB lifecycle review and explicit dispatch."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bob_lifecycle as lifecycle
from bob_workspace import file_record, write_json

PROJECT = "user-1001"
COMMIT = "1" * 40
HOST = "2" * 64
NATIVE_HOST = "6" * 64
REVIEW = "3" * 64
SNAPSHOT = "4" * 64


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        host = patch("bob_lifecycle.local_host_digests",return_value=(HOST,NATIVE_HOST))
        host.start()
        self.addCleanup(host.stop)
        self.root = self.base / "source"
        self.root.mkdir()
        self.binary = self.base / "candidate"
        self.binary.write_bytes(b"candidate")
        self.sha = file_record(self.binary)["sha256"]
        self.wrapper = self.root / "install.sh"
        self.wrapper.write_text("fixture")
        self.bound = {"source":{"root":str(self.root),"commit":COMMIT,"tree":"5"*40},
                      "action":"install","project":PROJECT,"binary":file_record(self.binary),
                      "wrapper":file_record(self.wrapper)}
        self.install_text = "\n".join([
            "operation=fresh install", "project="+PROJECT, "binary_sha256="+self.sha,
            "host_machine_id_sha256="+HOST, "scoped_fresh_review_sha256="+REVIEW,
            "Reviewed scoped native preparation: "+json.dumps({
                "Project":PROJECT,"HostSHA256":NATIVE_HOST,"ReviewSHA256":REVIEW,
                "Mode":"SCOPED_PEER_FRESH_V2"}),
            "PLAN_ONLY: no persistent host changes (review exact candidate)"])+"\n"
        self.retirement = {"ready":True,"blockers":[],"project":PROJECT,"scope":"full",
                           "snapshot_action":"full","mode":"SCOPED_PEER_FRESH_V2",
                           "binary":{"sha256":self.sha},"incus_instances":[],
                           "sqlite":{"boxes":[],"unresolved_operations":0},
                           "host_machine_id_sha256":HOST,"review_sha256":REVIEW,
                           "snapshot_sha256":SNAPSHOT}

    def plan(self, text=None):
        directory = self.base / "review"
        def native(root, commit, target, **options):
            target.mkdir()
            (target/"plan.log").write_text(self.install_text if text is None else text)
            return {"verdict":"PLAN_RETURNED_REVIEW_REQUIRED"}
        with patch("bob_lifecycle.binding",return_value=self.bound), patch("bob_lifecycle.plan",side_effect=native):
            result = lifecycle.review(self.root,COMMIT,directory,action="install",project=PROJECT,
                                      candidate=self.binary,candidate_sha=self.sha)
        return directory,result

    def apply(self, directory, result, **options):
        return lifecycle.apply(self.root,COMMIT,directory,receipt_sha=result["receipt_sha256"],
                               action=options.pop("action","install"),
                               project=options.pop("project",PROJECT),**options)

    def test_native_formats_and_distinct_argv(self):
        native = lifecycle.native_review("install",self.install_text,PROJECT,self.sha)
        argv = lifecycle.apply_argv(self.bound,native)
        self.assertEqual(argv[:4],["sh",str(self.wrapper),"--fresh","--apply"])
        self.assertIn(REVIEW,argv)
        native = lifecycle.native_review("retirement",json.dumps(self.retirement),PROJECT,self.sha)
        argv = lifecycle.apply_argv({**self.bound,"action":"retirement"},native)
        self.assertIn("--approve-local",argv)
        self.assertEqual(argv[-2:],["--expect-snapshot-sha256",SNAPSHOT])

    def test_upgrade_exact_predecessor_and_target(self):
        installed = {"path":"/usr/local/bin/boxweave","sha256":"7"*64,"size":123}
        bound = {**self.bound,"action":"upgrade","installed":installed,"installed_commit":"8"*40}
        native = {"schema":1,"baseline":"scoped-v2-schema8-forward-v2","project":PROJECT,
                  "review_sha256":REVIEW,"ready":True,"blockers":[],"transition":"FORWARD",
                  "source":{"sha256":installed["sha256"],"build":{"commit":bound["installed_commit"]}},
                  "target":{"sha256":self.sha,"build":{"commit":COMMIT}}}
        def text(value):
            return ("operation=forward upgrade\nproject="+PROJECT+"\nbinary_sha256="+self.sha+
                    "\nhost_machine_id_sha256="+HOST+"\n"+json.dumps(value)+
                    "\nupgrade_review_sha256="+REVIEW+"\nPLAN_ONLY: no persistent host changes\n")
        parsed=lifecycle.parse_bound_plan(bound,text(native))
        self.assertIn("--upgrade-review-sha256",lifecycle.apply_argv(bound,parsed))
        for change in ({"ready":False},{"transition":"EXACT_NOOP"},{"blockers":["blocked"]},
                       {"source":native["target"]},{"target":native["source"]}):
            with self.assertRaises(ValueError):
                lifecycle.parse_bound_plan(bound,text({**native,**change}))

    def test_project_repair_requires_repairable_drift(self):
        native={"project":PROJECT,"state":"DRIFT","repairable":True,"review_sha256":REVIEW,
                "settings":[{"key":"restricted.snapshots","actual":"","expected":"allow","repairable":True}]}
        parsed=lifecycle.native_review("project-repair",json.dumps(native),PROJECT,self.sha)
        argv=lifecycle.apply_argv({**self.bound,"action":"project-repair"},parsed)
        self.assertEqual(argv[1:4],["recover","--project-repair","--apply"])
        for change in ({"state":"MATCH"},{"repairable":False},{"settings":[]},
                       {"settings":[{**native["settings"][0],"repairable":False}]}):
            with self.assertRaises(ValueError):
                lifecycle.native_review("project-repair",json.dumps({**native,**change}),PROJECT,self.sha)

    def test_refused_or_wrong_native_plan(self):
        for change in ({"ready":False},{"blockers":["BLOCKED"]},{"project":"user-99"},
                       {"incus_instances":["foreign"]},{"sqlite":{"boxes":["owned"],"unresolved_operations":0}},
                       {"snapshot_action":"resume"}):
            with self.assertRaises(ValueError):
                lifecycle.native_review("retirement",json.dumps({**self.retirement,**change}),PROJECT,self.sha)
        for text in (self.install_text.replace("fresh install","forward upgrade"),
                     self.install_text+"project="+PROJECT+"\n",
                     self.install_text.replace("PLAN_ONLY:","OTHER:"),
                     self.install_text.replace(NATIVE_HOST,HOST)):
            with self.assertRaises(ValueError):
                lifecycle.native_review("install",text,PROJECT,self.sha)

    def test_review_no_approval_no_effect_and_explicit_apply(self):
        directory,result = self.plan()
        self.assertFalse(result["approval_granted"])
        self.assertEqual(lifecycle.inspect(directory)["verdict"],"NOT_DISPATCHED")
        with patch("bob_lifecycle.binding",return_value=self.bound),patch("bob_lifecycle.invoke",
                     return_value={"verdict":"PASS","exit_code":0}) as invoke,patch(
                     "bob_lifecycle.verify",return_value={"verdict":"PASS","checks":{"example":True}}):
            with self.assertRaises(ValueError):
                self.apply(directory,result)
            with self.assertRaises(ValueError):
                self.apply(directory,result,approve_local=True,project="user-99")
            invoke.assert_not_called()
            applied = self.apply(directory,result,approve_local=True)
            self.assertEqual(applied["verdict"],"PASS")
            self.assertEqual(lifecycle.inspect(directory),applied)
            with self.assertRaises(FileExistsError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_called_once()

    def test_changed_plan_or_binding_no_dispatch(self):
        directory,result = self.plan()
        with patch("bob_lifecycle.invoke") as invoke,patch(
                    "bob_lifecycle.binding",return_value={**self.bound,"project":"user-99"}):
            with self.assertRaises(ValueError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_not_called()
        (directory/"native/plan.log").write_text("changed")
        with patch("bob_lifecycle.binding",return_value=self.bound),patch("bob_lifecycle.invoke") as invoke:
            with self.assertRaises(ValueError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_not_called()

    def test_native_failure_and_interruption_no_replay(self):
        directory,result = self.plan()
        with patch("bob_lifecycle.binding",return_value=self.bound),patch(
                    "bob_lifecycle.invoke",return_value={"verdict":"TIMEOUT","exit_code":None}) as invoke,patch(
                    "bob_lifecycle.verify") as verify:
            applied=self.apply(directory,result,approve_local=True)
            self.assertEqual(applied["verdict"],"REVIEW_REQUIRED")
            verify.assert_not_called()
            with self.assertRaises(FileExistsError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_called_once()
        (directory/"apply/index.json").unlink()
        self.assertEqual(lifecycle.inspect(directory)["verdict"],"ORIGINAL_OUTCOME_UNVERIFIED")

    def test_unready_review_is_not_dispatchable(self):
        directory,result=self.plan(self.install_text.replace("fresh install","forward upgrade"))
        self.assertEqual(result["verdict"],"NATIVE_PLAN_NOT_APPLICABLE")
        with patch("bob_lifecycle.invoke") as invoke:
            with self.assertRaises(ValueError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
