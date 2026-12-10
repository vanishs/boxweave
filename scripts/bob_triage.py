"""Read-only cross-version maintenance evidence projection, not a native repair oracle."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat

from bob_workspace import absolute, source_identity, git
from bob_maintenance import plan_summary, diagnostic_codes

MAX_EVIDENCE = 8 * 1024 * 1024
VALUE = re.compile(r"[a-z][a-z0-9_-]{0,31}")


def read_object(path):
    path = absolute(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_EVIDENCE:
            raise ValueError("invalid evidence file")
        data = f.read(MAX_EVIDENCE+1)
    if len(data) != info.st_size:
        raise ValueError("evidence size changed")
    obj = json.loads(data)
    if not isinstance(obj,dict):
        raise ValueError("object evidence required")
    return obj


def literal_capabilities(root, commit):
    """Recognize the current simple literal/alias source contract; fail closed on change."""
    text = git(root,"show",commit+":internal/install/native_scope_common.go")
    name = "scopedProjectCapabilities"
    visited = set()
    while name not in visited and len(visited) < 8:
        visited.add(name)
        match = re.search(r"^func "+re.escape(name)+r"\(\) api\.ConfigMap \{(.*?)^\}",text,re.M|re.S)
        if not match:
            break
        body = match[1].strip()
        alias = re.fullmatch(r"return (scopedProjectCapabilities[A-Za-z0-9_]*)\(\)",body)
        if alias:
            name = alias[1]
            continue
        literal = re.fullmatch(r"return api\.ConfigMap\{(.*?)\}",body,re.S)
        if literal:
            rows = {}
            for line in literal[1].splitlines():
                line = line.strip()
                if not line:
                    continue
                pair = re.fullmatch(r'"(restricted\.[a-z0-9.]+)"\s*:\s*"([a-z][a-z0-9_-]{0,31})",',line)
                if not pair or pair[1] in rows:
                    raise ValueError("unrecognized capability source contract")
                rows[pair[1]] = pair[2]
            if rows:
                return rows
        break
    raise ValueError("capability source contract unavailable")


def compare_policy(doctor, expected):
    policy = doctor.get("project_policy")
    if not isinstance(policy,dict) or not isinstance(policy.get("settings"),list):
        raise ValueError("missing installed policy observation")
    rows = {}
    for item in policy["settings"]:
        if not isinstance(item,dict):
            raise ValueError("invalid observed policy")
        key = item.get("key")
        if key not in expected:
            continue
        actual, installed = item.get("actual"), item.get("expected")
        if key in rows or not all(isinstance(x,str) and VALUE.fullmatch(x) for x in (actual,installed)):
            raise ValueError("unsupported observed capability")
        rows[key] = {"key":key,"observed":actual,"installed_expected":installed,
                     "candidate_source_expected":expected[key],
                     "comparison":"MATCH" if actual==expected[key] else "DIFFERENT"}
    for key in expected.keys()-rows.keys():
        rows[key]={"key":key,"candidate_source_expected":expected[key],"comparison":"NOT_OBSERVED"}
    return [rows[k] for k in sorted(rows)]


def triage(observation, installed_root, installed_commit, candidate_root, candidate_commit, plans):
    """Bind retained evidence to exact source identities; never infer readiness from a hint."""
    installed_source=source_identity(installed_root,installed_commit)
    candidate_source=source_identity(candidate_root,candidate_commit)
    observation=absolute(observation)
    index=read_object(observation/"index.json")
    doctor=read_object(observation/"doctor.stdout.json")
    install=read_object(observation/"install-status.stdout.json")
    if (index.get("scope")!="LOCAL_MAINTENANCE_OBSERVATION_ONLY"
            or index.get("installed",{}).get("commit")!=installed_commit
            or doctor.get("observer_commit")!=installed_commit
            or install.get("build_commit")!=installed_commit
            or install.get("native_project")!=index.get("project")
            or doctor.get("ledger",{}).get("project")!=index.get("project")):
        raise ValueError("observation identity mismatch")
    expected=literal_capabilities(candidate_root,candidate_commit)
    policy=compare_policy(doctor,expected)
    readiness=doctor.get("maintenance_readiness",{})
    blockers=diagnostic_codes(readiness.get("observation_blockers"))
    result={"scope":"RECORDED_CROSS_VERSION_ADVISORY_NOT_LIVE_PROOF","project":index["project"],
            "installed_source":installed_source,"candidate_source":candidate_source,
            "policy":policy,"doctor_codes":blockers,"plans":[],"next_checks":[],"same_host_binding":"NOT_INDEPENDENTLY_VERIFIED"}
    if any(r["comparison"]!="MATCH" for r in policy):
        result["next_checks"].append("REVIEW_EXACT_CANDIDATE_POLICY_COMPATIBILITY")
    if "LXC_SCOPED_RETIREMENT_REVIEW_REQUIRED" in blockers:
        result["next_checks"].append("USE_MATCHING_SCOPED_RETIREMENT_REVIEW")
    seen=set()
    if len(plans)>4:
        raise ValueError("at most four plan directories")
    for directory in plans:
        directory=absolute(directory)
        receipt=read_object(directory/"index.json")
        action=receipt.get("action")
        if action not in ("upgrade","retirement","retirement-resume","project-repair") or action in seen:
            raise ValueError("invalid or duplicate recorded plan")
        seen.add(action)
        expected_source=candidate_commit if action=="upgrade" else installed_commit
        if (receipt.get("scope")!="READ_ONLY_MAINTENANCE_PLAN_NOT_APPROVAL"
                or receipt.get("source_commit")!=expected_source or receipt.get("project")!=index["project"]):
            raise ValueError("plan identity mismatch")
        log=directory/"plan.log"
        if log.stat().st_size>MAX_EVIDENCE:
            raise ValueError("plan evidence too large")
        diag=plan_summary(log)
        row={"action":action,"source_commit":expected_source,"diagnostic":diag}
        local=diag.get("local_classifications",[])
        if action=="project-repair":
            review=diag.get("project_policy")
            if review is not None and review["project"]!=index["project"]:
                raise ValueError("policy review project mismatch")
            if (review is not None and review["state"]=="MATCH"
                    and review["repairable"] is False
                    and any(r["comparison"]=="DIFFERENT" for r in policy)):
                result["next_checks"].append("INSTALLED_POLICY_MATCH_DOES_NOT_RESOLVE_CANDIDATE_DIFFERENCE")
        if "UNRECOGNIZED_OWNED_STATE_FILE" in local:
            # Only identify the exact known layout marker; never enumerate/delete state.
            text=(directory/"plan.log").read_text(encoding="utf-8",errors="replace")
            marker="ledger.sqlite.artifact-stage"
            if "BoxWeave uninstaller: unrecognized owned state file: "+marker in text:
                old=git(installed_root,"show",installed_commit+":scripts/uninstall_core.py")
                new=git(candidate_root,"show",candidate_commit+":scripts/uninstall_core.py")
                row["layout_source_comparison"]={"marker":marker,
                    "installed_mentions_marker":marker in old,"candidate_mentions_marker":marker in new}
            result["next_checks"].append("REVIEW_STATE_LAYOUT_WITH_MATCHING_MAINTENANCE_VERSION")
        if "NO_MATCHING_ORIGINAL_RETIREMENT" in local:
            result["next_checks"].append("ORIGINAL_RETIREMENT_REQUIRED_FOR_RESUME")
        if "UPGRADE_NATIVE_QUARANTINE_UNVERIFIED" in diag.get("diagnostic_codes",[]):
            result["next_checks"].append("REVIEW_NATIVE_QUARANTINE_WITNESS")
        result["plans"].append(row)
    result["next_checks"]=list(dict.fromkeys(result["next_checks"]))
    result["verdict"]="REVIEW_REQUIRED" if result["next_checks"] else "RECORDED_EVIDENCE_ONLY"
    return result
