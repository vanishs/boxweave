"""Local maintenance observations and exact read-only plans; no approval or apply."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

from bob_workspace import absolute, file_record, source_identity, new_directory, write_json, invoke, DIGEST

INSTALLED = Path("/usr/local/bin/boxweave")
PROJECT = re.compile(r"user-[0-9]+")


CODE = re.compile(r"[A-Z][A-Z0-9_]{2,127}")


def diagnostic_codes(items):
    if not isinstance(items,list):
        return []
    values = [x.get("code") if isinstance(x,dict) else x for x in items]
    return sorted({x for x in values if isinstance(x,str) and CODE.fullmatch(x)})


def plan_summary(path):
    """Project only structured readiness and fixed wrapper diagnostic categories."""
    path = absolute(path)
    if path.stat().st_size > 8*1024*1024:
        return {"readiness":"UNVERIFIED","diagnostic_codes":[]}
    text = path.read_text(encoding="utf-8",errors="replace")
    readiness, codes = [], set()
    def visit(value):
        if isinstance(value,dict):
            if type(value.get("ready")) is bool:
                readiness.append(value["ready"])
            codes.update(diagnostic_codes(value.get("blockers")))
            for child in value.values():
                if isinstance(child,(list,dict)):
                    visit(child)
        elif isinstance(value,list):
            for child in value:
                visit(child)
    try:
        visit(json.loads(text))
    except ValueError:
        for line in text.splitlines():
            if line.startswith("{"):
                try:
                    visit(json.loads(line))
                except ValueError:
                    pass
    preflight = re.findall(r"^maintenance_preflight=([A-Z][A-Z0-9_]{2,127})$",text,re.M)
    codes.update(preflight)
    for match in re.finditer(r"^boxweave-v1 installer: ([A-Z][A-Z0-9_]{2,127}):",text,re.M):
        codes.add(match[1])
    # The historical uninstaller emits human-readable refusals rather than a code.
    # These are local projection labels, not invented native error codes.
    local = []
    if re.search(r"^BoxWeave uninstaller: unrecognized owned state file:",text,re.M):
        local.append("UNRECOGNIZED_OWNED_STATE_FILE")
    if re.search(r"^BoxWeave uninstaller: no matching original scoped retirement audit$",text,re.M):
        local.append("NO_MATCHING_ORIGINAL_RETIREMENT")
    # A recognized historical refusal is negative evidence, not missing readiness.
    state = ("NOT_READY" if local or False in readiness else
             "REPORTED_READY" if readiness and all(readiness) else "UNVERIFIED")
    if any("REVIEW_REQUIRED" in code for code in preflight):
        state = "REVIEW_REQUIRED" if state != "NOT_READY" else state
    result = {"readiness":state,"diagnostic_codes":sorted(codes)[:32],
              "local_classifications":local,"approval_granted":False}
    # Only disclose fixed controller layout names, never arbitrary rejected paths.
    for marker in ("ledger.sqlite.artifact-stage","ledger.sqlite.file-stage"):
        if re.search(r"^BoxWeave uninstaller: unrecognized owned state file: "
                     +re.escape(marker)+r"$",text,re.M):
            result["state_layout_marker"]=marker
            break
    # Project repair plans report version-relative policy state, not ready.
    # Never reinterpret MATCH as upgrade readiness or a permission to apply.
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if (isinstance(obj,dict) and isinstance(obj.get("project"),str)
            and PROJECT.fullmatch(obj["project"])
            and type(obj.get("repairable")) is bool
            and isinstance(obj.get("state"),str) and CODE.fullmatch(obj["state"])
            and isinstance(obj.get("settings"),list)):
        result["project_policy"]={"project":obj["project"],"state":obj["state"],
                                  "repairable":obj["repairable"],
                                  "settings_count":len(obj["settings"])}
    return result


def observed_json(root, argv, directory, name):
    # Native reports remain private local evidence. No raw report in stdout.
    out = directory/(name+".stdout.json")
    err = directory/(name+".stderr.log")
    import os
    with os.fdopen(os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as stdout, \
         os.fdopen(os.open(err,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as stderr:
        proc = subprocess.run(argv,cwd=root,stdout=stdout,stderr=stderr,timeout=60,check=False)
    if out.stat().st_size > 8*1024*1024:
        raise ValueError("native report exceeds inspection bound")
    try:
        value = json.loads(out.read_bytes())
    except (ValueError, UnicodeError):
        value = None
    return {"exit_code":proc.returncode,"report":str(out),
            "verdict":"OBSERVED" if proc.returncode==0 and isinstance(value,dict) else "REVIEW_REQUIRED"}, value


def observe(root, commit, directory, *, project, installed_commit):
    """Read exact installed identity, install/upgrade status and maintenance Doctor."""
    root = absolute(root)
    if not isinstance(project,str) or not PROJECT.fullmatch(project):
        raise ValueError("exact scoped project required")
    source_identity(root,commit)
    directory = new_directory(directory,outside=root)
    report = {"scope":"LOCAL_MAINTENANCE_OBSERVATION_ONLY","project":project,
              "stages":[],"verdict":"REVIEW_REQUIRED"}
    row, info = observed_json(root,[str(INSTALLED),"build-info"],directory,"build-info")
    report["stages"].append({"id":"build-info",**row})
    if row["verdict"]!="OBSERVED" or info.get("commit")!=installed_commit:
        write_json(directory/"index.json",report)
        return report
    report["installed"] = {"commit":info["commit"],"version":info.get("version"),
                           "sha256":file_record(INSTALLED)["sha256"]}
    for name, args in (
        ("install-status",["install-status","-project",project]),
        ("upgrade-status",["upgrade-status","-project",project]),
        ("doctor",["doctor","-project",project,"--maintenance","--summary"]),
    ):
        row,value=observed_json(root,[str(INSTALLED),*args],directory,name)
        if isinstance(value,dict):
            if name=="install-status":
                if value.get("native_project")!=project or value.get("build_commit")!=installed_commit:
                    row["verdict"]="REVIEW_REQUIRED"
                row["service_active"]=value.get("service_active") is True
                row["restart_required"]=value.get("restart_required") is True
            elif name=="upgrade-status":
                phase=value.get("phase")
                row["phase"]=phase if isinstance(phase,str) and re.fullmatch(r"[A-Z_]{1,64}",phase) else "UNVERIFIED"
                if row["phase"]!="IDLE":
                    row["verdict"]="REVIEW_REQUIRED"
            elif name=="doctor":
                ledger=value.get("ledger")
                if not isinstance(ledger,dict) or ledger.get("project")!=project:
                    row["verdict"]="REVIEW_REQUIRED"
                readiness=value.get("maintenance_readiness")
                if isinstance(readiness,dict):
                    row["apply_available"]=readiness.get("apply_available") is True
                    blockers=readiness.get("observation_blockers")
                    if isinstance(blockers,list):
                        row["observation_blocker_count"]=len(blockers)
                        row["observation_blocker_codes"]=diagnostic_codes(blockers)[:32]
                row["cross_source_atomic"]=value.get("cross_source_atomic") is True
        report["stages"].append({"id":name,**row})
    report["verdict"]="OBSERVED" if all(s["verdict"]=="OBSERVED" for s in report["stages"]) else "REVIEW_REQUIRED"
    write_json(directory/"index.json",report)
    return report


def plan(root, commit, directory, *, project, action, candidate=None, digest=None):
    """Only the matching maintained plan entrypoint. The result is not approval."""
    root = absolute(root)
    source_identity(root,commit)
    if not isinstance(project,str) or not PROJECT.fullmatch(project):
        raise ValueError("exact scoped project required")
    if action not in ("install","upgrade","retirement","retirement-resume","project-repair"):
        raise ValueError("unsupported read-only plan")
    if action in ("install","upgrade"):
        if not isinstance(digest,str) or not DIGEST.fullmatch(digest):
            raise ValueError("reviewed candidate SHA-256 required")
        record=file_record(candidate)
        if record["sha256"]!=digest:
            raise ValueError("candidate mismatch")
        info=json.loads(subprocess.check_output([record["path"],"build-info"],timeout=30))
        if info.get("commit")!=commit:
            raise ValueError("candidate/source mismatch")
        argv=["sh","install.sh"]
        if action=="upgrade":
            argv.append("--upgrade")
        argv += ["--plan","--project",project,"--local-binary",record["path"],"--sha256",digest]
    else:
        if candidate is not None or digest is not None:
            raise ValueError("retirement plan does not accept a candidate")
        info=json.loads(subprocess.check_output([str(INSTALLED),"build-info"],timeout=30))
        if info.get("commit")!=commit:
            raise ValueError("matching installed-source maintenance entry required")
        if action=="project-repair":
            argv=[str(INSTALLED),"recover","--project-repair","--plan","--project",project]
        else:
            argv=["sh","uninstall.sh","--scoped","--plan" if action=="retirement" else "--resume-plan","--project",project]
    directory=new_directory(directory,outside=root)
    row=invoke(root,argv,directory/"plan.log",timeout=120)
    result={"scope":"READ_ONLY_MAINTENANCE_PLAN_NOT_APPROVAL","project":project,"action":action,
            "source_commit":commit,"plan":row,
            "diagnostic":plan_summary(directory/"plan.log") if (directory/"plan.log").is_file() else {"readiness":"UNVERIFIED"},
            "verdict":"PLAN_RETURNED_REVIEW_REQUIRED" if row["verdict"]=="PASS" else "PLAN_REFUSED_OR_UNAVAILABLE",
            "requires_review":True}
    write_json(directory/"index.json",result)
    return result
