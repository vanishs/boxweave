"""Protected pinned controller and migration of an immutable prepared candidate.

A protected executing controller may survive a verified independent descendant
advance. A fresh compatible controller uses the old checkout only as immutable
data. Unknown paths/modes fail closed; approval and producer identity stay bound
to the original candidate.
"""
from contextlib import contextmanager
from pathlib import Path
import subprocess
import tempfile

import release_version_plan as policy

# Exact reviewed release-controller/test/document paths, not directory prefixes.
CONTROLLER_PATHS = frozenset({
    ".github/workflows/v1-release-orchestration.yml",
    ".github/workflows/v1-release-request.yml", "scripts/release_request.py",
    ".github/workflows/v1-release.yml", ".github/workflows/v1-stable-release.yml",
    ".github/workflows/v1-production-app-preflight.yml", "scripts/release_production_preflight.py",
    "scripts/test_release_request.py", "scripts/test_release_migration.py",
    "scripts/test_release_production_preflight.py", "scripts/test_v1_release_manifest.py",
    "scripts/test_v1_stable_gate.py",
    "docs/development/RELEASE_CONTROLLER_CORRECTNESS_RECOVERY_PLAN.md",
    "scripts/release_acceptance.py", "scripts/release_artifact_fetch.py",
    "scripts/release_candidate.py", "scripts/test_release_candidate.py",
    "scripts/release_fixtures/pr225-native-approval-probe.yml.example",
    "scripts/release_fixtures/pr225_native_approval_probe.py",
    "scripts/test_release_approval_probe.py",
    "scripts/release_evidence_reuse.py", "scripts/release_intent.py",
    "scripts/release_intent_github.py", "scripts/release_intent_http.py",
    "scripts/release_plan.py", "scripts/release_prepared_build.py",
    "scripts/release_rc_source.py", "scripts/release_rc_distribution.py",
    "scripts/test_release_rc_source.py", "scripts/test_release_rc_distribution.py",
    "scripts/release_build_claim.py", "scripts/v1_stable_gate.py", "scripts/v1_release_manifest.py",
    "scripts/release_notes.py", "scripts/release_seal_journal.py",
    "scripts/release_prepared_evidence.py", "scripts/release_publication.py",
    "scripts/release_publication_http.py", "scripts/release_publish_prepared.py",
    "scripts/release_retire.py", "scripts/release_controller_recovery.py",
    "scripts/test_release_artifact_fetch.py", "scripts/test_release_intent_http.py",
    "scripts/test_release_plan.py", "scripts/test_release_publication_http.py",
    "scripts/test_release_inventory_boundaries.py", "scripts/test_release_controller_recovery.py",
    "scripts/release_auto_review.py", "scripts/test_release_auto_review.py",
    "scripts/release_native_approval.py", "scripts/test_release_native_approval.py",
    "scripts/release_status.py", "scripts/test_release_status.py",
    "scripts/release_diagnostics.py", "scripts/test_release_diagnostics.py",
    "scripts/release_diagnostic_observations.py",
    "scripts/release_closeout_ci.py", "scripts/test_release_closeout_ci.py",
    "scripts/release_review_choice.py", "scripts/test_release_review_choice.py",
    "scripts/release_prepare.py", "scripts/test_release_prepare.py",
    "scripts/test_release_orchestration.py", "scripts/test_release_version_plan.py",
    "scripts/test_release_publication.py", "scripts/test_release_evidence_reuse.py",
    "docs/process/VERSIONING.md", "docs/process/RELEASE_OPERATIONS.md",
    "docs/development/STABLE_RESUME_EVIDENCE_RECOVERY_PLAN.md",
    "scripts/release_terminal_outcome.py", "scripts/test_release_terminal_outcome.py",
    "scripts/test_release_prepared_artifacts.py", "scripts/test_release_build_claim.py",
    "scripts/release_native_recovery.py", "scripts/release_acceptance_reference.py",
    "scripts/test_release_native_recovery.py", "scripts/release_review_packet.py",
})

def head(root):
    return policy.git(root,"rev-parse","HEAD").decode().strip()

def clean(root):
    policy.require(not policy.git(root,"status","--porcelain","--untracked-files=all"),
                   "controller or candidate checkout dirty")

# These paths cannot change the already checked-out publication controller or
# candidate data. Unknown release inputs and mode changes still fail closed.
INDEPENDENT_PATHS = frozenset({
    ".github/triage.yml", ".github/triage/apply_candidate.rb",
    ".github/triage/gate.py", ".github/triage/test_gate.py",
    ".github/workflows/copilot-triage.yml",
    "docs/development/COPILOT_TRIAGE.md", "docs/development/README.md",
    ".agents/skills/boxweave-verification/references/native-lanes.md",
    ".agents/skills/boxweave-ci-optimization/references/changes.md",
})


def independent_path(path):
    return (path in INDEPENDENT_PATHS or
            (path.startswith(("internal/", "cmd/boxweave/")) and path.endswith(".go")
             and all(part not in ("", ".", "..") for part in path.split("/"))))


def compatible_path(path):
    return path in CONTROLLER_PATHS or independent_path(path)


def ensure_commit(root,sha):
    policy.require(isinstance(sha,str) and policy.SHA.fullmatch(sha),"invalid protected head")
    args=["git","-C",str(root)]
    if subprocess.run([*args,"cat-file","-e",sha+"^{commit}"],capture_output=True,timeout=30).returncode:
        # Authenticated branch metadata selects the exact public Git object.
        # Fetch no refs/tags into the release namespace; never move HEAD.
        from release_plan import REMOTE
        try:
            subprocess.run([*args,"-c","credential.helper=","-c","core.hooksPath=/dev/null",
                            "fetch","--quiet","--no-tags","--no-write-fetch-head",REMOTE,sha],
                           check=True,timeout=120,capture_output=True)
        except (OSError,subprocess.SubprocessError):
            raise ValueError("protected commit unavailable") from None
    policy.require(policy.git(root,"rev-parse",sha+"^{commit}").decode().strip()==sha,
                   "protected commit unavailable")


def independent_advance(root,source,live):
    """An executing pinned controller may outlive unrelated v1 development."""
    if source==live:
        return
    ensure_commit(root,source)
    ensure_commit(root,live)
    changes=delta(root,source,live)
    policy.require(all(independent_path(row["path"]) for row in changes),
                   "release controller or other protected inputs changed; use fresh reviewed resume")


def delta(root,source,controller):
    policy.require(all(isinstance(x,str) and policy.SHA.fullmatch(x) for x in (source,controller)),
                   "invalid controller source identity")
    policy.require(subprocess.run(["git","-C",str(root),"merge-base","--is-ancestor",source,controller],
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30).returncode==0,
                   "candidate is not controller ancestor")
    raw=policy.git(root,"diff","--raw","--no-abbrev","--no-renames","-z",source,controller,"--")
    fields=raw.split(b"\0")
    policy.require(fields[-1]==b"" and len(fields[:-1])%2==0,"invalid controller delta")
    result=[]
    for i in range(0,len(fields)-1,2):
        meta=fields[i].decode("ascii").split()
        path=fields[i+1].decode("utf-8")
        policy.require(len(meta)==5 and compatible_path(path)
                       and meta[0] in (":000000",":100644") and meta[1]=="100644"
                       and meta[4] in ("A","M"),
                       "unreviewed controller delta: "+path)
        result.append({"path":path,"old_mode":meta[0][1:],"new_mode":meta[1],
                       "old_blob":meta[2],"new_blob":meta[3],"status":meta[4]})
    policy.require(len(result)<=10000 and len({x["path"] for x in result})==len(result),
                   "controller delta exceeds bound")
    return result

def is_ancestor(root,source,controller):
    ensure_commit(root,source)
    ensure_commit(root,controller)
    result=subprocess.run(["git","-C",str(root),"merge-base","--is-ancestor",source,controller],
                          capture_output=True,timeout=30)
    policy.require(result.returncode in (0,1),"controller ancestry unavailable")
    return result.returncode==0


def historical_delta(root,row,controller):
    """Only an exact reserved native candidate can enter ordinary recovery."""
    from release_build_claim import validate
    claim=validate(row["candidate_build"])
    policy.require(row["state"]=="SOURCE_READY" and claim["format"]==1
                   and claim["source"]==row["merged_source"] and claim["intent_id"]==row["intent_id"]
                   and claim["plan_sha256"]==row["plan_sha256"] and claim["tag"]==row["plan"]["tag"]
                   and controller!=claim["source"],"invalid ordinary controller recovery claim")
    return candidate_delta(root,claim,controller)


def candidate_delta(root,claim,controller):
    from release_build_claim import validate
    validate(claim)
    source=claim["source"]
    policy.require(claim["format"]==1 and source!=controller,"invalid native recovery candidate")
    ensure_commit(root,source)
    ensure_commit(root,controller)
    changes=delta(root,source,controller)
    expected=(claim["tag"].split("-rc.",1)[0][1:]+"\n").encode()
    entry=policy.git(root,"ls-tree",source,"--","VERSION")
    policy.require(entry.startswith(b"100644 blob ") and entry.endswith(b"\tVERSION\n")
                   and policy.git(root,"show",source+":VERSION")==expected,
                   "original prepared VERSION changed")
    return changes


def preparation_controller(root,row,controller,api):
    """Preserve the ordinary VERSION-merge route; recover an older reserved
    candidate only with a reviewed compatible current controller and two gates.
    """
    source=row["merged_source"]
    live=api.protected_head()
    if row.get("candidate_build") and source!=controller and is_ancestor(root,source,controller):
        policy.require(head(root)==controller,"prepared controller checkout changed")
        clean(root)
        historical_delta(root,row,controller)
        independent_advance(root,controller,live)
        from release_acceptance import quality_check
        quality_check(api.check_runs(controller),controller)
        quality_check(api.check_runs(source),source)
        return True
    independent_advance(root,source,live)
    return False


def ordinary_recovery(env):
    return env.get("BW_CONTROLLER_RECOVERY")=="true"


def verify_prepared_controller(root,row,reader,actions,env,*,candidate_root=None):
    """Read-only verification for the current ordinary recovery invocation."""
    controller=verify_resume_controller(root,reader,env)
    changes=historical_delta(root,row,controller)
    from release_acceptance import quality_check
    from release_artifact_fetch import quality_checks
    quality=quality_check(quality_checks(actions,controller),controller)
    source=row["merged_source"]
    candidate_quality=quality_check(quality_checks(actions,source),source)
    if candidate_root is not None:
        policy.require(head(candidate_root)==source,"original candidate checkout changed")
        clean(candidate_root)
    return changes,quality,candidate_quality


def main():
    """Read-only preflight of the exact journal claim; no App token or writes."""
    import argparse
    import os
    from release_artifact_fetch import Actions
    from release_build_claim import validate
    from release_intent_github import GithubIntentAPI
    from release_intent_http import Transport
    from release_intent_remote_store import RemoteStore
    from release_plan import load_json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--candidate",type=Path)
    p.add_argument("--require-bound",action="store_true")
    p.add_argument("--local-only",action="store_true")
    a=p.parse_args()
    env=os.environ
    policy.require(ordinary_recovery(env)
                   and env.get("GITHUB_ACTIONS")=="true"
                   and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
                   and env.get("GITHUB_REPOSITORY")=="vanishs/boxweave"
                   and env.get("GITHUB_REF")=="refs/heads/v1"
                   and env.get("GITHUB_REF_PROTECTED")=="true"
                   and env.get("GITHUB_WORKFLOW_REF")=="vanishs/boxweave/.github/workflows/v1-release-orchestration.yml@refs/heads/v1"
                   and env.get("GITHUB_JOB") in ("candidate-recover","candidate-bind","prepared-n2","prepared-s25","prepared-crosswalk"),
                   "not a protected ordinary recovery job")
    claim=validate(load_json(env["BW_BUILD_CLAIM"]))
    root=Path(__file__).resolve().parent.parent
    if a.local_only:
        policy.require(env.get("GITHUB_JOB") in ("prepared-n2","prepared-s25")
                       and a.candidate is not None and not a.require_bound
                       and not env.get("GH_TOKEN"),
                       "local-only verification restricted to unprivileged native lanes")
        controller=env.get("GITHUB_SHA","")
        policy.require(policy.SHA.fullmatch(controller) and head(root)==controller
                       and env.get("GITHUB_WORKFLOW_SHA")==controller,
                       "native controller is not exact protected dispatch")
        clean(root)
        candidate_delta(root,claim,controller)
        policy.require(head(a.candidate)==claim["source"],"native candidate checkout changed")
        clean(a.candidate)
        print("ORDINARY_NATIVE_CONTROLLER_CHECKOUT_VERIFIED",claim["intent_id"],flush=True)
        return
    token=env["GH_TOKEN"]
    transport=Transport(token)
    row=RemoteStore(transport).get(claim["intent_id"])
    policy.require(row is not None and row.get("candidate_build")==claim,
                   "ordinary recovery journal claim mismatch")
    digest=env.get("BW_CANDIDATE_SEAL_SHA256")
    if a.require_bound:
        policy.require(digest and digest==row.get("candidate_seal_sha256"),
                       "ordinary recovery durable seal mismatch")
    verify_prepared_controller(root,row,GithubIntentAPI(transport),
                               Actions(token),env,candidate_root=a.candidate)
    print("ORDINARY_CONTROLLER_RECOVERY_VERIFIED",claim["intent_id"],flush=True)


class Guard:
    def __init__(self,root,source_root,source,controller,api,env,quality,changes,quality_reader):
        self.root=Path(root);self.source_root=Path(source_root)
        self.source=source;self.controller=controller;self.api=api
        policy.require(isinstance(quality,dict) and quality.get("source")==controller
                       and quality.get("app_id")==15368 and quality.get("conclusion")=="success"
                       and type(quality.get("check_id")) is int and quality["check_id"]>0,
                       "controller quality evidence missing")
        self.quality=quality;self.changes=changes;self.quality_reader=quality_reader
        self.run_id=int(env["GITHUB_RUN_ID"]);self.attempt=int(env["GITHUB_RUN_ATTEMPT"])
        policy.require(self.run_id>0 and self.attempt>0,"invalid controller invocation")
        self.expected=None;self.store=None
        self.check(source)

    def check(self,source):
        policy.require(source==self.source and head(self.root)==self.controller
                       and head(self.source_root)==source,
                       "controller or candidate checkout changed")
        clean(self.root);clean(self.source_root)
        independent_advance(self.root,self.controller,self.api.protected_head())

    def receipt(self,row,approval):
        self.check(row["merged_source"])
        return {"format":1,"intent_id":row["intent_id"],"plan_sha256":row["plan_sha256"],
                "source":self.source,"controller":self.controller,
                "controller_tree":policy.git(self.root,"rev-parse",self.controller+"^{tree}").decode().strip(),
                "delta_sha256":policy.fingerprint(self.changes),"changed_paths":[x["path"] for x in self.changes],
                "claim_sha256":policy.fingerprint(row["candidate_build"]),
                "seal_sha256":row["candidate_seal_sha256"],
                "acceptance_sha256":approval["acceptance_sha256"],"approval_sha256":policy.fingerprint(approval),
                "controller_quality":self.quality,"run_id":self.run_id,"attempt":self.attempt}

    def facts(self,row,approval):
        receipt=self.receipt(row,approval)
        prior=row.get("controller_migrations",[])
        # Same reviewed controller and exact approval may resume on a new run.
        if prior and all(prior[-1].get(k)==v for k,v in receipt.items() if k not in ("run_id","attempt")):
            return {}
        if prior and prior[-1]["controller"]!=self.controller:
            policy.require(subprocess.run(["git","-C",str(self.root),"merge-base","--is-ancestor",
                                          prior[-1]["controller"],self.controller],
                                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30).returncode==0,
                           "prior controller is not ancestor of current controller")
        return {"controller_migrations":[*prior,receipt]}

    def bind(self,store,row):
        self.store=store;self.expected=row

    def require_record(self,row):
        records=row.get("controller_migrations",[])
        policy.require(bool(records) and records[-1]["controller"]==self.controller
                       and records[-1]["source"]==self.source
                       and records[-1]["delta_sha256"]==policy.fingerprint(self.changes)
                       and records[-1]["changed_paths"]==[x["path"] for x in self.changes]
                       and records[-1]["controller_quality"]==self.quality,
                       "controller migration not durably recorded")

    def before_effect(self,source):
        policy.require(self.expected is not None and self.store.get(self.expected["intent_id"])==self.expected,
                       "stale controller migration record")
        self.require_record(self.expected)
        self.check(source)

    def before_visibility(self):
        policy.require(self.quality_reader()==self.quality,
                       "controller quality evidence changed before visibility")

def verify_resume_controller(root,api,env):
    """The resume runner must execute the current protected workflow revision."""
    controller=env.get("GITHUB_SHA","")
    policy.require(isinstance(controller,str) and policy.SHA.fullmatch(controller) and env.get("GITHUB_WORKFLOW_SHA")==controller
                   and head(root)==controller,
                   "resume requires current protected controller dispatch")
    clean(root)
    independent_advance(root,controller,api.protected_head())
    return controller

@contextmanager
def candidate_data(root,row,api,actions,env):
    """Current protected dispatch code with a historical immutable data worktree."""
    controller=verify_resume_controller(root,api,env)
    source=row["candidate_build"]["source"]
    if controller==source:
        policy.require(not ordinary_recovery(env),"ordinary recovery requires a historical candidate")
        yield root,None
        return
    from release_acceptance import quality_check
    from release_artifact_fetch import quality_checks
    original_quality=None
    if ordinary_recovery(env):
        changes,quality,original_quality=verify_prepared_controller(root,row,api,actions,env)
    else:
        changes=delta(root,source,controller)
        quality=quality_check(quality_checks(actions,controller),controller)
    def read_quality():
        if original_quality is not None:
            policy.require(quality_check(quality_checks(actions,source),source)==original_quality,
                           "candidate quality evidence changed before visibility")
        return quality_check(quality_checks(actions,controller),controller)
    with tempfile.TemporaryDirectory(prefix="boxweave-candidate-data-") as tmp:
        data=Path(tmp)/"source"
        args=["git","-C",str(root),"-c","core.hooksPath=/dev/null","worktree"]
        subprocess.run([*args,"add","--detach","--quiet",str(data),source],check=True,timeout=120)
        try:
            yield data,Guard(root,data,source,controller,api,env,quality,changes,read_quality)
        finally:
            subprocess.run([*args,"remove","--force",str(data)],check=True,timeout=90)

def validate_receipt(row,receipt):
    fields={"format","intent_id","plan_sha256","source","controller","controller_tree",
            "delta_sha256","changed_paths","claim_sha256","seal_sha256","acceptance_sha256",
            "approval_sha256","controller_quality","run_id","attempt"}
    policy.require(isinstance(receipt,dict) and set(receipt)==fields
                   and type(receipt["format"]) is int and receipt["format"]==1,
                   "invalid controller migration receipt")
    value=row["publication"]
    policy.require(receipt["intent_id"]==row["intent_id"] and receipt["plan_sha256"]==row["plan_sha256"]
                   and receipt["source"]==row["merged_source"] and receipt["controller"]!=receipt["source"]
                   and receipt["claim_sha256"]==policy.fingerprint(row["candidate_build"])
                   and receipt["seal_sha256"]==row["candidate_seal_sha256"]==value["seal_sha256"]
                   and receipt["acceptance_sha256"]==value["acceptance_sha256"]
                   and receipt["approval_sha256"]==value["approval_sha256"],
                   "controller migration original identity changed")
    policy.require(all(isinstance(receipt[k],str) and policy.SHA.fullmatch(receipt[k]) for k in ("source","controller","controller_tree"))
                   and isinstance(receipt["delta_sha256"],str) and policy.DIGEST.fullmatch(receipt["delta_sha256"])
                   and isinstance(receipt["changed_paths"],list)
                   and len(receipt["changed_paths"])==len(set(receipt["changed_paths"]))
                   and all(isinstance(x,str) and compatible_path(x) for x in receipt["changed_paths"])
                   and all(type(receipt[k]) is int and receipt[k]>0 for k in ("run_id","attempt")),
                   "invalid controller migration proof")
    quality=receipt["controller_quality"]
    policy.require(isinstance(quality,dict) and quality.get("source")==receipt["controller"]
                   and quality.get("app_id")==15368 and quality.get("conclusion")=="success"
                   and type(quality.get("check_id")) is int and quality["check_id"]>0,
                   "controller quality evidence missing")


if __name__=="__main__":
    from ci_read_metrics import GLOBAL
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
        from release_status import emit_failure
        raise SystemExit("ORDINARY_CONTROLLER_RECOVERY_BLOCKED: "+emit_failure(exc,"controller-recovery")) from None
    finally:
        GLOBAL.emit()
