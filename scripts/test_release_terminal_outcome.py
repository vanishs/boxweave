import json
from pathlib import Path
from types import SimpleNamespace
import unittest

import release_terminal_outcome as t


KEY = "1" * 64
SEAL = "2" * 64
CLAIM = {"format": 1, "intent_id": KEY, "plan_sha256": "3"*64, "tag": "v1.7.0",
         "source": "a"*40, "dispatch_source": "b"*40, "run_id": 42, "attempt": 1}
INPUTS = {"channel": "stable"}
CONTROLS = ("unified", True, True, True)


def needs(*success, build_new=False, state="SOURCE_READY", with_claim=True):
    jobs = {n: {"result": "success" if n in success else "skipped", "outputs": {}} for n in t.JOBS}
    if with_claim:
        jobs["prepare"]["outputs"] = {"intent_id": KEY, "state": state, "claim": json.dumps(CLAIM),
                                      "build_new": str(build_new).lower(), "lightweight_rc": "false"}
        jobs["candidate-recover"]["outputs"] = {"seal_sha256": SEAL}
    jobs["native-plan"]["outputs"] = {"n2_needed":"true","s25_needed":"true"}
    jobs["acceptance-bind"]["outputs"] = {"report_sha256":"4"*64}
    jobs["publication-review"]["outputs"] = {"lightweight_rc": "false", "closeout_only": "false",
                                             "publication_environment": "boxweave-release-publication"}
    return jobs


def row(state="PUBLISHED", complete=True, channel="stable", lightweight=False):
    return {"intent_id": KEY, "state": state,
            "plan": {"channel": channel, "version_mode": "rc-tag-only-v1" if lightweight else "stable"},
            "candidate_build": CLAIM, "candidate_seal_sha256": SEAL,
            "acceptance_refs":[{"report_sha256":"4"*64}],
            "publication_receipt": {"fixture": True} if state == "PUBLISHED" else None,
            "closeout": {"stage": "COMPLETE" if complete else "PENDING"}}


class TerminalTests(unittest.TestCase):
    def test_fresh_and_resume(self):
        common = ("validate-inputs", "capture", "prepare", "candidate-recover", "candidate-bind",
                  *t.NATIVE, "publication-review", "publish-prepared", "closeout")
        for new in (True, False):
            n = needs(*common, *(("candidate-build", "candidate-package") if new else ()), build_new=new)
            self.assertEqual(t.classify(n, INPUTS, CONTROLS, row(), protected=True)[:2],
                             ("PUBLISHED_METADATA_COMPLETE", True))
            for name in common:
                for outcome in ("failure", "cancelled", "skipped"):
                    copy = {**n, name: {**n[name], "result": outcome}}
                    self.assertFalse(t.classify(copy, INPUTS, CONTROLS, row(), protected=True)[1], (name,outcome))
        n = needs("validate-inputs", "capture", "prepare", "candidate-recover")
        self.assertFalse(t.classify(n, INPUTS, CONTROLS, row("SOURCE_READY"), protected=True)[1])

    def test_intent_readback_and_pending(self):
        n = needs("validate-inputs", "capture", "prepare", state="PR_READY")
        self.assertEqual(t.classify(n, INPUTS, CONTROLS, row("PR_READY"), protected=True)[:2],
                         ("PREPARATION_PENDING", False))
        n = needs("validate-inputs", "capture", "prepare", state="NO_RELEASE")
        self.assertEqual(t.classify(n, INPUTS, CONTROLS, row("NO_RELEASE"), protected=True)[:2],
                         ("NO_RELEASE", True))
        self.assertFalse(t.classify(n, INPUTS, CONTROLS, None, protected=True)[1])
        self.assertFalse(t.classify(n, INPUTS, CONTROLS, row("NO_RELEASE"), protected=False)[1])

    def test_nonpublication_routes(self):
        for route, expected, r, extra in (
                ("review_capture_only", "CAPTURE_ONLY", None, "capture"),
                ("diagnose_intent", "DIAGNOSED", row("SOURCE_READY"), "diagnose-intent"),
                ("retire_intent", "RETIRED", row("RETIRED"), "retire-intent")):
            n = needs("validate-inputs", extra, with_claim=False)
            inputs = {**INPUTS, route: True if route == "review_capture_only" else KEY}
            self.assertEqual(t.classify(n, inputs, CONTROLS, r, protected=True)[:2], (expected, True))
            n[extra]["result"] = "skipped"
            self.assertFalse(t.classify(n, inputs, CONTROLS, r, protected=True)[1])
        n = needs("validate-inputs", "capture", with_claim=False)
        self.assertEqual(t.classify(n, INPUTS, ("unified",False,True,True), None, protected=True)[:2],
                         ("CONFIGURED_PAUSE", True))
        n = needs("validate-inputs", "capture", "prepare", "candidate-recover", "candidate-bind", *t.NATIVE)
        self.assertEqual(t.classify(n, INPUTS, ("unified",True,False,True), row("SOURCE_READY"), protected=True)[:2],
                         ("CONFIGURED_PAUSE", True))
        n["prepared-n2"]["result"]="skipped"
        self.assertFalse(t.classify(n, INPUTS, ("unified",True,False,True), row("SOURCE_READY"), protected=True)[1])

    def test_publication_resume_closeout_and_rc(self):
        n = needs("validate-inputs", "publication-review", "closeout", with_claim=False)
        n["publication-review"]["outputs"].update(closeout_only="true", publication_environment="")
        inputs = {**INPUTS, "resume_publication": KEY}
        self.assertEqual(t.classify(n, inputs, CONTROLS, row(), protected=True)[:2],
                         ("PUBLISHED_METADATA_COMPLETE", True))
        self.assertEqual(t.classify(n, inputs, CONTROLS, row(complete=False), protected=True)[:2],
                         ("PUBLISHED_METADATA_PENDING", False))
        n["closeout"]["result"]="skipped"
        self.assertFalse(t.classify(n, inputs, CONTROLS, row(), protected=True)[1])
        n = needs("validate-inputs", "publication-review", "publish-prepared", with_claim=False)
        n["publication-review"]["outputs"]["lightweight_rc"]="true"
        self.assertEqual(t.classify(n, {**inputs,"channel":"rc"}, CONTROLS,
                                    row(channel="rc",lightweight=True), protected=True)[:2], ("RC_PUBLISHED",True))

    def test_already_recorded_publication_needs_no_new_writer_or_closeout(self):
        inputs = {**INPUTS, "resume_publication": KEY}
        n = needs("validate-inputs", "publication-review", with_claim=False)
        n["publication-review"]["outputs"].update(publication_environment="",closeout_only="false")
        self.assertEqual(t.classify(n,inputs,CONTROLS,row(),protected=True)[:2],
                         ("PUBLISHED_METADATA_COMPLETE",True))
        self.assertFalse(t.classify(n,inputs,CONTROLS,row(complete=False),protected=True)[1])
        n["publication-review"]["outputs"].update(lightweight_rc="true",closeout_only="true")
        self.assertEqual(t.classify(n,{**inputs,"channel":"rc"},CONTROLS,
                                    row(channel="rc",lightweight=True,complete=False),protected=True)[:2],
                         ("RC_PUBLISHED",True))
        # Empty/skip alone is not proof that ordinary publication was requested
        # as a read-only reconciliation; the explicit resume route is required.
        n["publication-review"]["outputs"].update(lightweight_rc="false",closeout_only="false",
                                                   publication_environment="boxweave-release-publication")
        self.assertFalse(t.classify(n,inputs,CONTROLS,row(),protected=True)[1])

    def test_real_yaml_recovery_predicates(self):
        # Evaluate the actual simple job conditions, including the implicit
        # success() behavior that caused a successful recovery to be skipped.
        import re
        workflow=(Path(__file__).resolve().parent.parent/".github/workflows/v1-release-orchestration.yml").read_text()
        sections=dict(re.findall(r"(?ms)^  ([a-z][a-z0-9-]*):\n(.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)",workflow))
        names=("candidate-recover","candidate-bind","native-plan","prepared-n2","prepared-s25","prepared-crosswalk","acceptance-bind")
        n=needs("validate-inputs","capture","prepare","candidate-recover","candidate-bind",*t.NATIVE)
        def predicate(name, jobs=n, cancelled=False):
            body=sections[name]
            expr=re.search(r"(?m)^    if: (.*)$",body).group(1).removeprefix("${{ ").removesuffix(" }}")
            direct=re.search(r"(?m)^    needs: \[(.*)\]$",body).group(1).split(", ")
            if not re.search(r"\b(?:success|failure|always|cancelled)\(\)",expr):
                return False # original skipped transitive package ancestor
            self.assertTrue(set(re.findall(r"needs\.([a-z0-9-]+)\.",expr))<=set(direct))
            expr=re.sub(r"needs\.([a-z0-9-]+)\.result",lambda m:repr(jobs[m[1]]["result"]),expr)
            expr=re.sub(r"needs\.([a-z0-9-]+)\.outputs\.([a-z0-9_]+)",lambda m:repr(jobs[m[1]]["outputs"].get(m[2],"")),expr)
            expr=expr.replace("&&"," and ").replace("||"," or ").replace("!cancelled()","not cancelled()")
            return eval(expr,{"__builtins__":{}},{"cancelled":lambda:cancelled,
                "vars":SimpleNamespace(BOXWEAVE_RELEASE_ROUTE="unified",BOXWEAVE_RELEASE_PREPARATION_ENABLED="true"),
                "github":SimpleNamespace(repository="vanishs/boxweave",ref="refs/heads/v1",ref_protected=True)})
        for name in names:
            self.assertTrue(predicate(name),name)
            self.assertFalse(predicate(name,cancelled=True),name)
        for name in ("candidate-bind","native-plan","prepared-n2","prepared-s25","prepared-crosswalk"):
            for failure in ("failure","cancelled","skipped"):
                bad={**n,"candidate-recover":{**n["candidate-recover"],"result":failure}}
                self.assertFalse(predicate(name,bad),name)
        for name in ("native-plan","prepared-n2","prepared-s25","prepared-crosswalk","acceptance-bind"):
            bad={**n,"candidate-bind":{**n["candidate-bind"],"result":"skipped"}}
            self.assertFalse(predicate(name,bad),name)
            rc={**n,"prepare":{**n["prepare"],"outputs":{**n["prepare"]["outputs"],"lightweight_rc":"true"}}}
            self.assertFalse(predicate(name,rc),name)
        for n2,s25 in (("true","false"),("false","true"),("false","false")):
            mixed={**n,"native-plan":{**n["native-plan"],"outputs":{"n2_needed":n2,"s25_needed":s25}}}
            for job,flag in (("prepared-n2",n2),("prepared-s25",s25)):
                mixed[job]={**n[job],"result":"success" if flag=="true" else "skipped"}
                self.assertEqual(predicate(job,mixed),flag=="true")
            self.assertTrue(predicate("prepared-crosswalk",mixed))
            self.assertEqual(t.classify(mixed,INPUTS,("unified",True,False,True),row("SOURCE_READY"),protected=True)[:2],("CONFIGURED_PAUSE",True))
            for job,flag in (("prepared-n2",n2),("prepared-s25",s25)):
                bad={**mixed,job:{**mixed[job],"result":"skipped" if flag=="true" else "success"}}
                self.assertFalse(predicate("prepared-crosswalk",bad))
                self.assertFalse(t.classify(bad,INPUTS,("unified",True,False,True),row("SOURCE_READY"),protected=True)[1])
        self.assertEqual(set(re.search(r"(?m)^    needs: \[(.*)\]$",sections["terminal-outcome"]).group(1).split(", ")),set(t.JOBS))


if __name__ == "__main__":
    unittest.main()
