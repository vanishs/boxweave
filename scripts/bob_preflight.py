"""Compose existing workspace receipts and native read-only lifecycle plans."""
from __future__ import annotations

from bob_workspace import (source_identity, file_record, new_directory, write_json,
                           read_reviewed_object, wrapper_record, wrapper_matches)
from bob_triage import read_object, triage
from bob_maintenance import PROJECT, observe, plan


def reviewed_candidate(receipt_path, root, commit, *, received=False, receipt_sha=None):
    identity = source_identity(root, commit)
    receipt = (read_object(receipt_path) if receipt_sha is None else
               read_reviewed_object(receipt_path, receipt_sha, limit=8 * 1024 * 1024))
    expected_scope="RECEIVED_CANDIDATE_VERIFIED_BYTES" if received else "LOCAL_SOURCE_DEVELOPMENT_ONLY"
    if (receipt.get("scope") != expected_scope
            or receipt.get("verdict") != "PASS"
            or not isinstance(receipt.get("source"), dict)
            or any(receipt["source"].get(k) != identity[k] for k in ("commit", "tree"))):
        raise ValueError("workspace receipt does not bind exact source")
    stages = receipt.get("stages")
    if not received and (not isinstance(stages, list) or
            any(not isinstance(s,dict) or s.get("verdict")!="PASS" for s in stages) or
            len([s for s in stages if s.get("id")=="build"])!=1):
        raise ValueError("missing successful build stage")
    record = receipt["candidate"]
    if record.get("commit") != commit:
        raise ValueError("candidate commit mismatch")
    actual = file_record(record["path"])
    if any(actual[k] != record.get(k) for k in ("size","sha256")):
        raise ValueError("candidate bytes differ from build receipt")
    wrapper = wrapper_record(root)
    if not wrapper_matches(wrapper, record.get("wrapper")):
        raise ValueError("matching source wrapper bytes differ")
    return actual


def preflight(root, commit, directory, *, project, build_receipt, action,
              installed_root=None, installed_commit=None, received=False, build_receipt_sha=None):
    """Run exact-source preflight, then existing native plan, then bounded diagnosis."""
    if not isinstance(project,str) or not PROJECT.fullmatch(project):
        raise ValueError("exact project required")
    if action not in ("install","upgrade","upgrade-preparation"):
        raise ValueError("explicit lifecycle goal required")
    if action in ("upgrade","upgrade-preparation"):
        if installed_root is None or installed_commit is None:
            raise ValueError("upgrade requires installed source identity")
        source_identity(installed_root,installed_commit)
        if action=="upgrade-preparation" and installed_commit==commit:
            raise ValueError("distinct historical installed source required")
    elif installed_root is not None or installed_commit is not None:
        raise ValueError("fresh preflight does not accept installed context")
    candidate = reviewed_candidate(build_receipt,root,commit,received=received,
                                   receipt_sha=build_receipt_sha)
    directory = new_directory(directory,outside=root)
    report={"scope":"LOCAL_READ_ONLY_PREFLIGHT_NOT_APPROVAL","project":project,
            "action":action,"source_commit":commit,"candidate":candidate,
            "candidate_evidence":"RECEIVED_BYTES" if received else "LOCAL_BUILD",
            "stages":[],"verdict":"REVIEW_REQUIRED"}
    if action=="upgrade":
        observation=observe(installed_root,installed_commit,directory/"observation",
                            project=project,installed_commit=installed_commit)
        report["stages"].append({"id":"observation","verdict":observation["verdict"]})
        # An incomplete observation is not authority to proceed to a different path.
        if observation["verdict"]!="OBSERVED":
            report["next_check"]="INSPECT_ORIGINAL_OBSERVATION"
            write_json(directory/"index.json",report)
            return report
    context={"installed_commit":installed_commit} if action=="upgrade-preparation" else {}
    native=plan(root,commit,directory/"plan",project=project,action=action,
                candidate=candidate["path"],digest=candidate["sha256"],**context)
    report["stages"].append({"id":"native-plan","verdict":native["verdict"],
                             "diagnostic":native["diagnostic"]})
    if action=="upgrade":
        diagnostic=triage(directory/"observation",installed_root,installed_commit,
                          root,commit,[directory/"plan"])
        write_json(directory/"triage.json",diagnostic)
        report["stages"].append({"id":"triage","verdict":diagnostic["verdict"],
                                "next_checks":diagnostic["next_checks"]})
    report["next_check"]=("INSPECT_PREPARATION_PREREQUISITES"
                          if action=="upgrade-preparation" and native["verdict"]!="PLAN_RETURNED_REVIEW_REQUIRED"
                          else "REVIEW_EXACT_NATIVE_PLAN")
    write_json(directory/"index.json",report)
    return report
