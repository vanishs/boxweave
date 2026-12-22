"""Local, typed lifecycle composition over matching native wrappers.

A reviewed receipt is evidence, never authorization. Apply is a separate
explicit local decision. No arbitrary commands, credentials or automatic replay.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

from bob_maintenance import INSTALLED, PROJECT, plan, observed_json
from install_core import valid_forward_review_schema
from uninstall_core import (DRAIN_MODE, UninstallError, canonical, sha,
                            scoped_drain_steps, scoped_private_dir, scoped_private_file)
from bob_workspace import (DIGEST, absolute, file_record, invoke, new_directory,
                           read_reviewed_object, source_identity, write_json, wrapper_record)

ACTIONS = ("install", "retirement", "upgrade", "project-repair", "recover-issue")
MAX_PLAN = 8 * 1024 * 1024
ISSUE = re.compile(r"d1-[0-9a-f]{64}")
ORIGINAL = re.compile(r"[0-9a-f]{32}")
# Bind the exact native leaf to its independently reported durable outcome.
# A reviewed release never proves the historical operation succeeded.
RECOVERY_OUTCOMES = {
    "MCP_SETTLE_ORIGINAL_NO_REPLAY": ("SETTLED", "SUCCEEDED", "NOT_UNKNOWN"),
    "LOCAL_RELEASE_CONTAINED_UPDATE_NO_REPLAY": ("UPDATE_CLAIM_RELEASED", "UNKNOWN", "REVIEWED_RELEASED"),
    "LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY": ("LOCAL_CLAIM_CLOSED", "UNKNOWN", "REVIEWED_RELEASED"),
}
RECOVERY_LEAVES = tuple(RECOVERY_OUTCOMES)


def exact_text(record):
    path = absolute(record["path"])
    if file_record(path, MAX_PLAN) != record:
        raise ValueError("native review bytes changed")
    with path.open("rb") as stream:
        raw = stream.read(MAX_PLAN + 1)
    if hashlib.sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError("native review changed during read")
    return raw.decode("utf-8")


def digest(value):
    if not isinstance(value, str) or not DIGEST.fullmatch(value):
        raise ValueError("invalid native review digest")
    return value


def field(text, key):
    values = re.findall(r"^" + re.escape(key) + r"=(.*)$", text, re.M)
    if len(values) != 1:
        raise ValueError("missing or ambiguous native plan field")
    return values[0]


def local_host_digests():
    """The installer binds two distinct, domain-separated Host identities."""
    machine = Path("/etc/machine-id").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{32}", machine):
        raise ValueError("unverified local machine identity")
    return (hashlib.sha256(machine.encode("ascii")).hexdigest(),
            hashlib.sha256(("boxweave-native-host-v1|" + machine).encode("ascii")).hexdigest())


def native_review(action, text, project, binary_sha):
    """Translate only the documented exact plan format of a supported action."""
    if action == "install":
        if (field(text, "operation") != "fresh install"
                or field(text, "project") != project
                or field(text, "binary_sha256") != binary_sha
                or len(re.findall(r"^PLAN_ONLY: no persistent host changes", text, re.M)) != 1):
            raise ValueError("not a matching fresh install plan")
        native = re.findall(r"^Reviewed scoped native preparation: (.+)$", text, re.M)
        if len(native) != 1:
            raise ValueError("missing native preparation")
        native = json.loads(native[0])
        host = digest(field(text, "host_machine_id_sha256"))
        review = digest(field(text, "scoped_fresh_review_sha256"))
        machine_host, native_host = local_host_digests()
        if (not isinstance(native, dict) or native.get("Project") != project
                or host != machine_host or native.get("HostSHA256") != native_host
                or native.get("ReviewSHA256") != review
                or native.get("Mode") != "SCOPED_PEER_FRESH_V2"):
            raise ValueError("native preparation identity differs")
        return {"host": host, "review": review}
    if action == "project-repair":
        value = json.loads(text)
        if (not isinstance(value, dict) or value.get("project") != project
                or value.get("state") != "DRIFT" or value.get("repairable") is not True
                or not isinstance(value.get("settings"), list)):
            raise ValueError("no applicable Project repair review")
        changed = []
        keys = set()
        for setting in value["settings"]:
            if (not isinstance(setting, dict) or not isinstance(setting.get("key"), str)
                    or setting["key"] in keys or not isinstance(setting.get("actual"), str)
                    or not isinstance(setting.get("expected"), str)
                    or type(setting.get("repairable")) is not bool):
                raise ValueError("unverified Project settings")
            keys.add(setting["key"])
            if setting["actual"] != setting["expected"]:
                if setting["repairable"] is not True:
                    raise ValueError("unrepairable Project setting")
                changed.append(setting["key"])
        if not changed:
            raise ValueError("no repairable difference")
        return {"review": digest(value.get("review_sha256"))}
    if action == "upgrade":
        raise ValueError("upgrade review requires bound predecessor and target")
    if action != "retirement":
        raise ValueError("unsupported lifecycle action")
    native = json.loads(text)
    if isinstance(native, dict) and native.get("mode") == DRAIN_MODE:
        return normal_drain_review(native, project, binary_sha)
    if (not isinstance(native, dict) or native.get("ready") is not True or native.get("blockers") != []
            or native.get("project") != project or native.get("scope") != "full"
            or native.get("snapshot_action") != "full"
            or native.get("mode") != "SCOPED_PEER_FRESH_V2"
            or native.get("binary", {}).get("sha256") != binary_sha
            or native.get("incus_instances") != []
            or native.get("sqlite", {}).get("boxes") != []
            or native.get("sqlite", {}).get("unresolved_operations") != 0):
        raise ValueError("not a ready empty scoped retirement plan")
    return {"host": digest(native.get("host_machine_id_sha256")),
            "review": digest(native.get("review_sha256")),
            "snapshot": digest(native.get("snapshot_sha256"))}


def normal_drain_review(value, project, binary_sha):
    """Bind the actual native normal-drain plan, not an invented empty plan.

    Reuse the uninstaller's effect enumeration; native Apply independently
    revalidates the exact approved snapshot under its original locks.
    """
    try:
        host = local_host_digests()[0]
        if (value.get("schema") != 1 or value.get("mode") != DRAIN_MODE
                or value.get("project") != project or value.get("scope") != "full"
                or value.get("retention") != "retain" or value.get("ready") is not True
                or value.get("blockers") != [] or value.get("offline_entry")
                or value.get("snapshot_action") != "full"
                or value.get("host_machine_id_sha256") != host):
            raise ValueError("not a ready online normal drain")
        capture = value["capture"]
        if (capture["blockers"] != [] or capture["immutable"]["installed"] != binary_sha
                or not isinstance(capture["witness"], dict)
                or not value["steps"] or scoped_drain_steps(capture["scope"]) != value["steps"]):
            raise ValueError("native drain scope differs")
        plan = {k: v for k, v in value.items() if k not in ("snapshot_action", "snapshot_sha256")}
        review = digest(plan["review_sha256"])
        if sha(b"boxweave-scoped-normal-drain-v1\n" + canonical(
                {k:v for k,v in plan.items() if k != "review_sha256"})) != review:
            raise ValueError("native drain review differs")
        snapshot = sha(b"boxweave-local-lifecycle-snapshot-v1\n" + canonical({
            "host":host,"project":project,"action":"full","snapshot":plan,"evidence":None}))
        if digest(value["snapshot_sha256"]) != snapshot:
            raise ValueError("native drain snapshot differs")
        return {"host":host,"review":review,"snapshot":snapshot,"drain_plan":plan}
    except (KeyError, TypeError, AttributeError, UninstallError) as exc:
        raise ValueError("unverified normal drain plan") from exc


def drain_archive_matches(archive, outcome, native, bound):
    """Follow the separate durable Drain -> final empty-retirement handoff."""
    try:
        scoped_private_dir(archive)
        plan_path, drain_path = archive/"review.json", archive/"drain-receipt.json"
        scoped_private_file(plan_path, MAX_PLAN)
        drain_info = scoped_private_file(drain_path, 1024*1024)
        plan = json.loads(exact_text(file_record(plan_path, MAX_PLAN)))
        drain = json.loads(exact_text(file_record(drain_path, 1024*1024)))
        final_review = digest(plan["review_sha256"])
        if (plan.get("mode") != "SCOPED_PEER_FRESH_V2" or plan.get("project") != bound["project"]
                or plan.get("scope") != "full" or plan.get("ready") is not True
                or plan.get("blockers") != [] or plan.get("host_machine_id_sha256") != native["host"]
                or plan.get("drain_approved_review") != native["review"]
                or plan.get("drain_receipt", {}).get("sha256") != drain_info["sha256"]
                or plan.get("binary", {}).get("sha256") != bound["binary"]["sha256"]
                or outcome.get("approved_review_sha256") != final_review):
            return False
        inputs = {k:v for k,v in plan.items() if k not in ("ready","actions","retained","review_sha256")}
        if sha(canonical(inputs)) != final_review:
            return False
        steps = native["drain_plan"]["steps"]
        completed = drain.get("completed", [])
        ids = [row["id"] for row in completed]
        actor = drain.get("actor", {}).get("id", "")
        return (drain.get("schema") == 1 and drain.get("phase") == "DRAINED"
                and drain.get("project") == bound["project"]
                and drain.get("binary_sha256") == bound["binary"]["sha256"]
                and drain.get("review_sha256") == native["review"]
                and drain.get("approved_plan") == native["drain_plan"]
                and ORIGINAL.fullmatch(actor) is not None
                and drain.get("steps") == [{**step,"key":"scoped-drain-"+actor+"-"+str(i)}
                                            for i,step in enumerate(steps)]
                and drain.get("index") == len(steps) == len(ids) == len(set(ids))
                and all(ORIGINAL.fullmatch(i) for i in ids))
    except (KeyError, TypeError, AttributeError, ValueError, OSError, UninstallError):
        return False


def upgrade_review(text, bound):
    """Accept only an actual ready forward review of the bound installed source."""
    if (field(text, "operation") != "forward upgrade"
            or field(text, "project") != bound["project"]
            or field(text, "binary_sha256") != bound["binary"]["sha256"]
            or len(re.findall(r"^PLAN_ONLY: no persistent host changes", text, re.M)) != 1):
        raise ValueError("not a matching forward upgrade plan")
    host = digest(field(text, "host_machine_id_sha256"))
    review = digest(field(text, "upgrade_review_sha256"))
    if host != local_host_digests()[0]:
        raise ValueError("upgrade Host differs")
    values = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    if len(values) != 1 or not isinstance(values[0], dict):
        raise ValueError("ambiguous native upgrade plan")
    value = values[0]
    if (not valid_forward_review_schema(value)
            or value.get("project") != bound["project"] or value.get("review_sha256") != review
            or value.get("ready") is not True or value.get("blockers") != []
            or value.get("transition") != "FORWARD"):
        raise ValueError("forward plan not ready")
    for name, expected, commit in (
        ("source", bound["installed"], bound["installed_commit"]),
        ("target", bound["binary"], bound["source"]["commit"]),
    ):
        row = value.get(name)
        if (not isinstance(row, dict) or row.get("sha256") != expected["sha256"]
                or not isinstance(row.get("build"), dict) or row["build"].get("commit") != commit):
            raise ValueError("upgrade build identity differs")
    return {"host": host, "review": review}


def issue_review(text, bound, *, now_ns=None):
    if len(text.encode("utf-8")) > 65536:
        raise ValueError("native recovery review exceeds input bound")
    value = json.loads(text)
    now_ns = time.time_ns() if now_ns is None else now_ns
    if (not isinstance(value, dict) or value.get("version") != 2
            or value.get("mode") != "SCOPED_V2" or value.get("scope") != bound["project"]
            or value.get("issue_id") != bound["issue"] or value.get("original_id") != bound["original"]
            or value.get("original_state") != "UNKNOWN"
            or value.get("status") != "REVIEW_READY" or value.get("can_repair") is not True
            or value.get("apply_available") is not True or value.get("observer_uid") != 0
            or value.get("native_retried") is not False or value.get("leaf") not in RECOVERY_LEAVES
            or not isinstance(value.get("issue"), dict) or value["issue"].get("id") != bound["issue"]
            or value["issue"].get("original_id") != bound["original"]
            or not isinstance(value.get("witness"), dict)
            or value["witness"].get("original_id") != bound["original"]):
        raise ValueError("no applicable exact issue-bound recovery plan")
    issued, expires = value.get("issued_ns"), value.get("expires_ns")
    if (type(issued) is not int or type(expires) is not int or expires-issued != 120_000_000_000
            or not issued <= now_ns < expires):
        raise ValueError("native recovery plan expired or unverified")
    for field in ("installation_sha256", "original_sha256", "ledger_sha256", "review_sha256"):
        digest(value.get(field))
    return {"review": value["review_sha256"], "leaf": value["leaf"]}


def parse_bound_plan(bound, text):
    if bound["action"] == "upgrade":
        return upgrade_review(text, bound)
    if bound["action"] == "recover-issue":
        return issue_review(text, bound)
    return native_review(bound["action"], text, bound["project"], bound["binary"]["sha256"])


def doctor_issue_for_original(value, project, original):
    """Select an exact active original, never the first arbitrary issue.

    Doctor can return valid diagnostics with exit 1. A matching issue is
    navigation only; the native Recover plan still determines eligibility.
    """
    if not isinstance(original, str) or not ORIGINAL.fullmatch(original):
        raise ValueError("exact original Operation required")
    report = value.get("diagnostic") if isinstance(value, dict) else None
    if (not isinstance(report, dict) or report.get("version") != 1
            or report.get("scope") != project
            or report.get("database", {}).get("state") != "OBSERVED"):
        raise ValueError("Doctor scope or database unverified")
    ledger = report.get("ledger")
    issues = report.get("issues")
    if (not isinstance(ledger, dict) or ledger.get("active_truncated") is not False
            or not isinstance(ledger.get("active_operations"), list)
            or not isinstance(issues, list) or len(issues) > 4096):
        raise ValueError("Doctor original coverage unverified")
    originals = [item for item in ledger["active_operations"]
                 if isinstance(item, dict) and item.get("original_id") == original]
    if (len(originals) != 1 or originals[0].get("state") != "UNKNOWN"
            or originals[0].get("claim_protection") != "RETAINED"):
        raise ValueError("exact retained original not observed")
    matched = [item for item in issues if isinstance(item, dict)
               and item.get("original_id") == original
               and item.get("classification") in ("CONFIRMED", "UNVERIFIED")
               and item.get("repairability") in ("HOST_REVIEW_REQUIRED", "MCP_INSPECT_REQUIRED")]
    if (len(matched) != 1 or not isinstance(matched[0].get("id"), str)
            or not ISSUE.fullmatch(matched[0]["id"])):
        raise ValueError("exact current recovery issue is absent or ambiguous")
    return matched[0]["id"]


def binding(root, commit, action, project, candidate=None, candidate_sha=None, installed_commit=None, issue=None, original=None, *, discover_issue=False):
    source = source_identity(root, commit)
    if action not in ACTIONS or not PROJECT.fullmatch(project):
        raise ValueError("exact supported lifecycle target required")
    if action in ("install", "upgrade"):
        binary = file_record(candidate)
        if binary["sha256"] != digest(candidate_sha):
            raise ValueError("candidate mismatch")
    else:
        if candidate is not None or candidate_sha is not None:
            raise ValueError("retirement uses the installed binary")
        binary = file_record(INSTALLED)
    info = json.loads(subprocess.check_output([binary["path"], "build-info"], timeout=30))
    if info.get("commit") != commit:
        raise ValueError("binary source differs")
    wrapper = (binary if action in ("project-repair", "recover-issue") else
               wrapper_record(root, "uninstall.sh" if action == "retirement" else "install.sh"))
    result = {"source": source, "action": action, "project": project,
              "binary": binary, "wrapper": wrapper}
    if action == "upgrade":
        if not isinstance(installed_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", installed_commit) or installed_commit == commit:
            raise ValueError("exact distinct installed commit required")
        installed = file_record(INSTALLED)
        status = json.loads(subprocess.check_output(
            [str(INSTALLED), "install-status", "-project", project], timeout=30))
        if (status.get("build_commit") != installed_commit
                or status.get("binary_sha256") != installed["sha256"]
                or status.get("native_project") != project
                or status.get("service_active") is not True
                or status.get("restart_required") is not False):
            raise ValueError("installed upgrade source unverified")
        result.update(installed=installed, installed_commit=installed_commit)
    elif installed_commit is not None:
        raise ValueError("installed commit is only for upgrade")
    if action == "recover-issue":
        if ((issue is None and not discover_issue)
                or (issue is not None and (not isinstance(issue, str) or not ISSUE.fullmatch(issue)))
                or not isinstance(original, str) or not ORIGINAL.fullmatch(original)):
            raise ValueError("exact current issue and original Operation required")
        status = json.loads(subprocess.check_output(
            [str(INSTALLED), "install-status", "-project", project], timeout=30))
        if (status.get("native_project") != project or status.get("build_commit") != commit
                or status.get("binary_sha256") != binary["sha256"]):
            raise ValueError("installed recovery source unverified")
        result.update(issue=issue, original=original)
    elif issue is not None or original is not None:
        raise ValueError("issue and original are only for reviewed recovery")
    return result


def review(root, commit, directory, *, action, project, candidate=None, candidate_sha=None, installed_commit=None, issue=None, original=None):
    discovery = action == "recover-issue" and issue is None
    bound = binding(root, commit, action, project, candidate, candidate_sha, installed_commit,
                    issue, original, discover_issue=True) if discovery else binding(
                        root, commit, action, project, candidate, candidate_sha, installed_commit, issue, original)
    directory = new_directory(directory, outside=root)
    options = {"candidate": candidate, "digest": candidate_sha} if action in ("install", "upgrade") else {}
    if action == "recover-issue":
        if discovery:
            row, value = observed_json(root, [str(INSTALLED), "doctor", "-project",
                                              project, "--summary"], directory, "doctor")
            try:
                if row.get("exit_code") not in (0, 1):
                    raise ValueError("Doctor unavailable")
                issue = doctor_issue_for_original(value, project, original)
                bound = binding(root, commit, action, project, issue=issue, original=original)
            except (ValueError, TypeError, KeyError, AttributeError, OSError, subprocess.SubprocessError):
                result = {"scope":"LOCAL_LIFECYCLE_REVIEW","binding":bound,
                          "verdict":"REVIEW_REQUIRED","native_verdict":"DOCTOR_ISSUE_UNVERIFIED",
                          "approval_granted":False}
                write_json(directory/"review.json",result)
                return {**result,"receipt_sha256":file_record(directory/"review.json")["sha256"]}
        native_dir = new_directory(directory / "native")
        row, _ = observed_json(root, [str(INSTALLED), "recover", "--plan", "--issue",
                                      issue, "-project", project], native_dir, "plan")
        native = {"verdict": "PLAN_RETURNED_REVIEW_REQUIRED" if row["verdict"] == "OBSERVED"
                  else "PLAN_REFUSED_OR_UNAVAILABLE"}
        log_path = native_dir / "plan.stdout.json"
    else:
        native = plan(root, commit, directory / "native", project=project, action=action, **options)
        log_path = directory / "native/plan.log"
    result = {"scope": "LOCAL_LIFECYCLE_REVIEW", "binding": bound,
              "verdict": "REVIEW_REQUIRED", "native_verdict": native["verdict"],
              "approval_granted": False}
    if native["verdict"] == "PLAN_RETURNED_REVIEW_REQUIRED":
        try:
            record = file_record(log_path, MAX_PLAN)
            text = exact_text(record)
            if action == "project-repair":
                value = json.loads(text)
                if (isinstance(value, dict) and value.get("project") == project
                        and value.get("state") == "MATCH" and value.get("repairable") is False):
                    result.update(verdict="NO_CHANGE_REQUIRED", native_plan=record)
                else:
                    parse_bound_plan(bound, text)
                    result.update(verdict="PLAN_READY_FOR_EXPLICIT_REVIEW", native_plan=record)
            else:
                parse_bound_plan(bound, text)
                result.update(verdict="PLAN_READY_FOR_EXPLICIT_REVIEW", native_plan=record)
        except (ValueError, KeyError, TypeError, OSError):
            result["verdict"] = "NATIVE_PLAN_NOT_APPLICABLE"
    write_json(directory / "review.json", result)
    return {**result, "receipt_sha256": file_record(directory / "review.json")["sha256"]}


def apply_argv(bound, native, *, reviewer=None, recovery_key=None):
    project = bound["project"]
    binary = bound["binary"]
    if bound["action"] == "install":
        return ["sh", bound["wrapper"]["path"], "--fresh", "--apply", "--lan-uplink", "@default", "--project", project,
                "--local-binary", binary["path"], "--sha256", binary["sha256"],
                "--confirm-host-sha256", native["host"],
                "--scoped-fresh-review-sha256", native["review"]]
    if bound["action"] == "upgrade":
        return ["sh", bound["wrapper"]["path"], "--upgrade", "--apply", "--project", project,
                "--local-binary", binary["path"], "--sha256", binary["sha256"],
                "--confirm-host-sha256", native["host"],
                "--upgrade-review-sha256", native["review"]]
    if bound["action"] == "recover-issue":
        if (not isinstance(reviewer, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{2,64}", reviewer)
                or not isinstance(recovery_key, str) or not re.fullmatch(r"[a-zA-Z0-9_.:-]{16,128}", recovery_key)):
            raise ValueError("explicit local reviewer and distinct durable key required")
        return [binary["path"], "recover", "--apply", "--issue", bound["issue"],
                "-project", project, "--approve-local", "--reviewer", reviewer,
                "--recovery-key", recovery_key, "--confirm-review-sha256", native["review"]]
    if bound["action"] == "project-repair":
        return [binary["path"], "recover", "--project-repair", "--apply", "--project", project,
                "--approve-local", "--confirm-review-sha256", native["review"]]
    if bound["action"] == "retirement":
        return ["sh", bound["wrapper"]["path"], "--scoped", "--full", "--project", project,
                "--approve-local", "--confirm-host-sha256", native["host"],
                "--confirm-review-sha256", native["review"],
                "--expect-snapshot-sha256", native["snapshot"]]
    raise ValueError("unsupported lifecycle action")


def verify(root, bound, native, directory):
    """Independent bounded postconditions; native success alone is insufficient."""
    if bound["action"] in ("install", "upgrade"):
        row, value = observed_json(root, [str(INSTALLED), "install-status", "-project",
                                   bound["project"]], directory, "install-status")
        checks = {"status_observed": row["verdict"] == "OBSERVED",
                  "installed_binary_matches": file_record(INSTALLED)["sha256"] == bound["binary"]["sha256"],
                  "installed_project_matches": isinstance(value, dict) and value.get("native_project") == bound["project"],
                  "installed_commit_matches": isinstance(value, dict) and value.get("build_commit") == bound["source"]["commit"],
                  "service_active": isinstance(value, dict) and value.get("service_active") is True,
                  "no_restart_required": isinstance(value, dict) and value.get("restart_required") is False}
        if bound["action"] == "upgrade":
            row, status = observed_json(root, [str(INSTALLED), "upgrade-status", "-project",
                                              bound["project"]], directory, "upgrade-status")
            checks["original_forward_finalized"] = (row["verdict"] == "OBSERVED"
                and isinstance(status, dict) and status.get("phase") == "IDLE")
    elif bound["action"] == "recover-issue":
        applied = json.loads(exact_text(file_record(directory / "apply.log", MAX_PLAN)))
        recovery = applied.get("recovery", {})
        post = applied.get("postcheck", {})
        operation = recovery.get("operation", {})
        separate_id = operation.get("operation_id")
        disposition = recovery.get("disposition")
        expected = (disposition, post.get("original_state"), post.get("original_protection")) == RECOVERY_OUTCOMES.get(native["leaf"])
        checks = {"exact_review": applied.get("review_sha256") == native["review"],
                  "separate_recovery": isinstance(separate_id, str) and bool(ORIGINAL.fullmatch(separate_id))
                      and separate_id != bound["original"] and operation.get("state") == "SUCCEEDED"
                      and recovery.get("original_operation_id") == bound["original"],
                  "durable_original_poststate": post.get("state") == "DURABLE_ORIGINAL_POSTSTATE_VERIFIED" and expected,
                  "no_native_replay": applied.get("native_retried") is False,
                  "installed_binary_unchanged": file_record(INSTALLED)["sha256"] == bound["binary"]["sha256"]}
        return {"checks": checks, "verdict": "DURABLE_REVIEW_VERIFIED" if all(checks.values()) else "REVIEW_REQUIRED",
                "original": bound["original"], "recovery_operation": separate_id,
                "native_postcheck": applied.get("native_postcheck"),
                "next_check": "INDEPENDENT_ORIGINAL_OPERATION_AND_ACTIVITY"}
    elif bound["action"] == "project-repair":
        applied = json.loads(exact_text(file_record(directory / "apply.log", MAX_PLAN)))
        row, post = observed_json(root, [str(INSTALLED), "recover", "--project-repair",
                                        "--plan", "--project", bound["project"]],
                                  directory, "project-repair-post")
        def match(value):
            return (isinstance(value, dict) and value.get("project") == bound["project"]
                    and value.get("state") == "MATCH" and value.get("repairable") is False)
        checks = {"native_apply_match": match(applied),
                  "independent_project_match": row["verdict"] == "OBSERVED" and match(post),
                  "installed_binary_unchanged": file_record(INSTALLED)["sha256"] == bound["binary"]["sha256"]}
    else:
        text = exact_text(file_record(directory / "apply.log", MAX_PLAN))
        objects = []
        for m in re.finditer(r"^\{", text, re.M):
            try:
                value, _ = json.JSONDecoder().raw_decode(text[m.start():])
                if isinstance(value, dict) and value.get("outcome") == "COMPLETE":
                    objects.append(value)
            except ValueError:
                pass
        outcome = objects[0] if len(objects) == 1 else {}
        archive = Path(outcome.get("retirement_archive", "/"))
        archive_ok = (archive.parent == Path("/var/lib/boxweave-retired")
                      and archive.is_dir() and not archive.is_symlink()
                      and archive.stat().st_mode & 0o077 == 0)
        paths = (INSTALLED, Path("/var/lib/boxweave"),
                 Path("/etc/systemd/system/boxweave.service"),
                 Path("/etc/systemd/system/boxweave-scoped-guard.service"),
                 Path("/etc/systemd/system/boxweave-scoped-lifecycle.service"),
                 Path("/etc/systemd/system/incus.service.d/50-boxweave-scoped-guard.conf"))
        review_matches = (drain_archive_matches(archive,outcome,native,bound)
                          if "drain_plan" in native and archive_ok else
                          outcome.get("approved_review_sha256") == native["review"]
                          if "drain_plan" not in native else False)
        checks = {"native_complete": review_matches
                  and outcome.get("host_machine_id_sha256") == native["host"]
                  and outcome.get("scope") == "full",
                  "owned_paths_removed": all(not p.exists() and not p.is_symlink() for p in paths),
                  "incus_active": subprocess.run(["systemctl", "is-active", "--quiet", "incus.service"],
                      timeout=30, check=False).returncode == 0,
                  "private_archive_present": archive_ok}
    return {"checks": checks, "verdict": "PASS" if all(checks.values()) else "REVIEW_REQUIRED"}


def apply(root, commit, directory, *, receipt_sha, action, project, approve_local=False, reviewer=None, recovery_key=None):
    """Dispatch one explicitly approved native plan; no implied or stored approval."""
    if approve_local is not True:
        raise ValueError("separate explicit local approval required")
    directory = absolute(directory)
    receipt = read_reviewed_object(directory / "review.json", receipt_sha)
    if (receipt.get("scope") != "LOCAL_LIFECYCLE_REVIEW"
            or receipt.get("verdict") != "PLAN_READY_FOR_EXPLICIT_REVIEW"
            or receipt.get("approval_granted") is not False):
        raise ValueError("not an applicable reviewed plan")
    bound = receipt["binding"]
    if bound.get("action") != action or bound.get("project") != project:
        raise ValueError("explicit action or Project differs")
    options = ({"candidate": bound["binary"]["path"], "candidate_sha": bound["binary"]["sha256"]}
               if action in ("install", "upgrade") else {})
    if action == "upgrade":
        options["installed_commit"] = bound["installed_commit"]
    if action == "recover-issue":
        options.update(issue=bound["issue"], original=bound["original"])
    elif reviewer is not None or recovery_key is not None:
        raise ValueError("unexpected recovery decision inputs")
    if binding(root, commit, action, project, **options) != bound:
        raise ValueError("source, wrapper or binary changed")
    record = receipt["native_plan"]
    expected_path = "native/plan.stdout.json" if action == "recover-issue" else "native/plan.log"
    if record["path"] != str(directory / expected_path):
        raise ValueError("native evidence path differs")
    text = exact_text(record)
    native = parse_bound_plan(bound, text)
    argv = apply_argv(bound, native, reviewer=reviewer, recovery_key=recovery_key)
    output = new_directory(directory / "apply", outside=root)
    # A second invocation cannot overwrite or retry this original, even if the
    # process is interrupted before a result is written. Use native diagnostics.
    intent = {"action": action, "project": project, "receipt_sha256": receipt_sha, "source_commit": commit}
    if action == "recover-issue":
        intent.update(issue=bound["issue"], original=bound["original"], reviewer=reviewer, recovery_key=recovery_key)
    write_json(output / "intent.json", intent)
    stdin = {"input_bytes": text.encode("utf-8")} if action == "recover-issue" else {}
    row = invoke(root, argv, output / "apply.log", timeout=600 if action == "upgrade" else 300, **stdin)
    result = {"scope": "LOCAL_LIFECYCLE_EXECUTION", "action": action,
              "project": project, "apply": row, "verdict": "REVIEW_REQUIRED"}
    if row["verdict"] == "PASS":
        try:
            result["verify"] = verify(root, bound, native, output)
            result["verdict"] = result["verify"]["verdict"]
        except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError):
            result["verify"] = {"verdict": "REVIEW_REQUIRED"}
    write_json(output / "index.json", result)
    return result


def inspect(directory):
    directory = absolute(directory)
    output = directory / "apply"
    if not output.exists():
        return {"verdict": "NOT_DISPATCHED"}
    if not (output / "index.json").is_file():
        return {"verdict": "ORIGINAL_OUTCOME_UNVERIFIED", "next_check": "INSPECT_NATIVE_ORIGINAL"}
    return read_reviewed_object(output / "index.json", file_record(output / "index.json")["sha256"])
