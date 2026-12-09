"""P2 deterministic evidence from real Git objects, not path/title guesses."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import release_auto_review as auto
import release_version_plan as p
from test_release_version_plan import snapshot,release

class AutoReviewTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.git("init","-q")
        self.git("config","user.name","Fixture")
        self.git("config","user.email","fixture@example.invalid")
        self.write("README.md","old\n")
        self.write("VERSION","1.0.0\n")
        self.write("cmd/boxweave/cli_contract.go","package main\nfunc usage() {\n println(\"old\")\n}\n")
        self.write("install.sh",'#!/bin/sh\npython3 - <<\'PY\'\nif True:\n    print("INSTALL_HELPER_APPLY_COMPLETE: old message")\nPY\n')
        self.write("internal/state/schema.go","package state\nconst Schema=8\n")
        self.write("internal/control/box.go","package control\nfunc List() {}\n")
        self.write(".github/workflows/quality-gate.yml","name: old\n")
        self.base=self.commit("base")

    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.root),*args],stderr=subprocess.PIPE).decode().strip()

    def write(self,name,text):
        f=self.root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(text)

    def commit(self,msg):
        self.git("add","-A");self.git("commit","-qm",msg)
        return self.git("rev-parse","HEAD")

    def classify(self,source,change=False,**kw):
        a,b=snapshot(self.base),snapshot(source)
        if change:b["tools"][0]["description"]="new"
        comp=p.compare_catalogs(a,b)
        paths=p.changed_paths(self.root,self.base,source)
        return auto.classify(self.root,comp,paths,**kw),comp

    def test_docs_ci_only(self):
        self.write("README.md","new\n")
        self.write(".github/workflows/quality-gate.yml","name: new\n")
        result,_=self.classify(self.commit("ci docs"))
        self.assertEqual(result["kind"],"none")
        self.assertEqual(len(result["decision_evidence"]["decisions"]),2)

    def test_delivery_build_inputs_patch_without_changing_exact_publication_transition(self):
        self.write(".github/workflows/v1-release-orchestration.yml","name: changed builder")
        self.write("scripts/release_prepared_build.py","# changed build flags")
        self.assertEqual(self.classify(self.commit("unknown packaging"))[0]["kind"],"patch")
        for path,pairs in auto.REVIEWED_DELIVERY_DELTAS.items():
            for old,new in pairs:
                row={"path":path,"status":"M","old_mode":"100644","new_mode":"100644",
                     "old_blob":old,"new_blob":new}
                self.assertTrue(auto.reviewed_delivery_delta(row))
                self.assertFalse(auto.reviewed_delivery_delta({**row,"new_blob":"f"*40}))

    def test_cli_body_and_literal_braces(self):
        self.write("cmd/boxweave/cli_contract.go",'package main\nfunc usage() {\n // } {\n println("new { }")\n if true { println("hi") }\n}\n')
        result,_=self.classify(self.commit("cli only"))
        self.assertEqual(result["kind"],"patch")
        self.assertEqual(result["decision_evidence"]["decisions"][0]["role"],"product-or-packaging-input")

    def test_cli_changes_choose_patch_not_behavioral_equivalence(self):
        for s in ('package main\nfunc usage() {\n println("new")\n}\nfunc init(){ println("shared") }\n',
                  'package main\nfunc usage(a string) {\n println(a)\n}\n',
                  'package main\nfunc usage() {\n //go:linkname something unsafe\n println("new")\n}\n'):
            self.write("cmd/boxweave/cli_contract.go",s)
            self.assertEqual(self.classify(self.commit("unknown"))[0]["kind"],"patch")

    def test_installer_diagnostic_and_logic_choose_patch(self):
        path=self.root/"install.sh"
        self.write("install.sh",path.read_text().replace("old message","new diagnostic wording"))
        self.assertEqual(self.classify(self.commit("diagnostic"))[0]["kind"],"patch")
        self.write("install.sh",path.read_text()+"echo changed\n")
        self.assertEqual(self.classify(self.commit("logic"))[0]["kind"],"patch")

    def test_shared_schema_and_dependency_select_version_not_compatibility(self):
        self.write("internal/state/schema.go","package state\nconst Schema=9\n")
        source=self.commit("schema")
        self.write("go.mod","module fixture\n")
        source=self.commit("dependency")
        self.assertEqual(self.classify(source)[0]["kind"],"patch")
        self.assertIn("compatibility is not inferred",self.classify(source)[0]["reason"])
        self.assertEqual(self.classify(source,change=True)[0]["kind"],"minor")

    def test_catalog_delta_minor_and_exact_rc_promotion(self):
        self.write("internal/control/box.go","package control\nfunc List() { println(1) }\n")
        source=self.commit("contract")
        result,comp=self.classify(source,change=True)
        self.assertEqual(result["kind"],"minor")
        stable=release(source=self.base);rc=release("v1.1.0-rc.1",source,2)
        result,comp=self.classify(source,change=True,active=rc,baseline=stable)
        self.assertEqual(result["kind"],"minor")
        self.assertEqual(p.propose([stable,rc],[],"1.1.0","stable",result,comp)["tag"],"v1.1.0")
        self.assertEqual(p.propose([stable,rc],[],"1.1.0","rc",result,comp)["status"],"no_release")

    def test_multiple_removals_and_mixed_product_delta_minor(self):
        self.write("internal/control/box.go","package control\nfunc List() { println(1) }\n")
        self.write("internal/native/new.go","package native\n")
        src=self.commit("mixed product inputs")
        self.assertEqual(self.classify(src,change=True)[0]["kind"],"minor")
        self.git("reset","--hard",self.base)
        self.write("internal/control/box.go","package control\nfunc List() { println(2) }\n")
        src=self.commit("removed catalog")
        before,after=snapshot(self.base),snapshot(src)
        before["tools"].extend({"name":"extra"+str(i),"inputSchema":{"type":"object"}} for i in range(2))
        cmp=p.compare_catalogs(before,after)
        self.assertEqual(auto.classify(self.root,cmp,p.changed_paths(self.root,self.base,src))["kind"],"minor")

    def test_same_rc_source_patch_and_conflict(self):
        self.write("internal/state/schema.go","package state\nconst Schema=8\n// change\n")
        source=self.commit("reviewed prior RC")
        stable=release(source=self.base);rc=release("v1.0.1-rc.1",source,2)
        result,comp=self.classify(source,active=rc,baseline=stable)
        self.assertEqual(result["kind"],"patch")
        self.assertEqual(p.propose([stable,rc],[],"1.0.1","stable",result,comp)["tag"],"v1.0.1")
        self.assertEqual(p.propose([stable,rc],["v1.0.1"],"1.0.1","stable",result,comp)["status"],"review")
        self.assertEqual(self.classify(source,change=True,active=rc,baseline=stable)[0]["kind"],"review")

    def test_regular_mode_changes_classified_but_nonregular_still_reviewed(self):
        (self.root/"README.md").chmod(0o755)
        source=self.commit("docs mode")
        result,comp=self.classify(source)
        self.assertEqual(result["kind"],"none")
        self.assertEqual(result["decision_evidence"]["mode_changes"],[
            {"path":"README.md","old_mode":"100644","new_mode":"100755"}])
        row=auto.raw_delta(self.root,comp,p.changed_paths(self.root,self.base,source))[0]
        self.assertTrue(auto.version_regular(row))
        self.assertFalse(auto.regular(row))  # publication applicability stays narrow
        (self.root/"install.sh").chmod(0o755)
        source=self.commit("product mode")
        self.assertEqual(self.classify(source)[0]["kind"],"patch")
        self.assertEqual(self.classify(source,change=True)[0]["kind"],"minor")
        (self.root/"README.md").unlink()
        (self.root/"README.md").symlink_to("VERSION")
        self.assertEqual(self.classify(self.commit("symlink"))[0]["kind"],"review")

    def test_nonproduct_bdh_and_ci_and_catalog_precedence(self):
        for path in (".agents/skills/example/SKILL.md",".claude/skills/example/SKILL.md",
                     "dev/bwdev","docs/design/MCP_SCHEMA.json",".github/triage/test.rb",
                     "scripts/n2_installed_lifecycle.sh","scripts/pr191_ci_apt_stage.sh",
                     "scripts/ci_native_build.py","scripts/test_example.py","VERSION"):
            self.write(path,"new\n")
        source=self.commit("non-distributed inputs")
        self.assertEqual(self.classify(source)[0]["kind"],"none")
        self.assertEqual(self.classify(source,change=True)[0]["kind"],"minor")
        self.write("scripts/ci_candidate_build.py","# changed build flags\n")
        self.assertEqual(self.classify(self.commit("build recipe"))[0]["kind"],"patch")

    def test_capability_changes_and_inconsistent_capture(self):
        self.write("internal/control/box.go","package control\nfunc List() { println(3) }\n")
        source=self.commit("capabilities")
        a,b=snapshot(self.base),snapshot(source)
        b["initialize"]["capabilities"]["logging"]={"fixture": True}
        comp=p.compare_catalogs(a,b)
        self.assertEqual(auto.classify(self.root,comp,p.changed_paths(self.root,self.base,source))["kind"],"minor")
        self.assertEqual(self.classify(self.base,change=True)[0]["kind"],"review")

    def test_no_release_and_fingerprint_determinism(self):
        result,comp=self.classify(self.base)
        self.assertEqual(result["kind"],"none")
        self.assertEqual(result,self.classify(self.base)[0])
        self.assertEqual(p.propose([release(source=self.base)],[],"1.0.0","stable",result,comp)["status"],"no_release")

if __name__=="__main__":unittest.main()
