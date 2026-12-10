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

from bob_maintenance import INSTALLED, PROJECT, plan, observed_json
from bob_workspace import (DIGEST, absolute, file_record, invoke, new_directory,
                           read_reviewed_object, source_identity, write_json)

ACTIONS = ("install", "retirement")
MAX_PLAN = 8 * 1024 * 1024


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
        if (not isinstance(native, dict) or native.get("Project") != project or native.get("HostSHA256") != host
                or native.get("ReviewSHA256") != review
                or native.get("Mode") != "SCOPED_PEER_FRESH_V2"):
            raise ValueError("native preparation identity differs")
        return {"host": host, "review": review}
    if action != "retirement":
        raise ValueError("unsupported lifecycle action")
    native = json.loads(text)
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


def binding(root, commit, action, project, candidate=None, candidate_sha=None):
    source = source_identity(root, commit)
    if action not in ACTIONS or not PROJECT.fullmatch(project):
        raise ValueError("exact supported lifecycle target required")
    if action == "install":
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
    wrapper = file_record(absolute(root) / ("install.sh" if action == "install" else "uninstall.sh"))
    return {"source": source, "action": action, "project": project,
            "binary": binary, "wrapper": wrapper}


def review(root, commit, directory, *, action, project, candidate=None, candidate_sha=None):
    bound = binding(root, commit, action, project, candidate, candidate_sha)
    directory = new_directory(directory, outside=root)
    options = {"candidate": candidate, "digest": candidate_sha} if action == "install" else {}
    native = plan(root, commit, directory / "native", project=project, action=action, **options)
    result = {"scope": "LOCAL_LIFECYCLE_REVIEW", "binding": bound,
              "verdict": "REVIEW_REQUIRED", "native_verdict": native["verdict"],
              "approval_granted": False}
    if native["verdict"] == "PLAN_RETURNED_REVIEW_REQUIRED":
        try:
            record = file_record(directory / "native/plan.log", MAX_PLAN)
            native_review(action, exact_text(record), project, bound["binary"]["sha256"])
            result.update(verdict="PLAN_READY_FOR_EXPLICIT_REVIEW", native_plan=record)
        except (ValueError, KeyError, TypeError, OSError):
            result["verdict"] = "NATIVE_PLAN_NOT_APPLICABLE"
    write_json(directory / "review.json", result)
    return {**result, "receipt_sha256": file_record(directory / "review.json")["sha256"]}


def apply_argv(bound, native):
    project = bound["project"]
    binary = bound["binary"]
    if bound["action"] == "install":
        return ["sh", bound["wrapper"]["path"], "--fresh", "--apply", "--project", project,
                "--local-binary", binary["path"], "--sha256", binary["sha256"],
                "--confirm-host-sha256", native["host"],
                "--scoped-fresh-review-sha256", native["review"]]
    if bound["action"] == "retirement":
        return ["sh", bound["wrapper"]["path"], "--scoped", "--full", "--project", project,
                "--approve-local", "--confirm-host-sha256", native["host"],
                "--confirm-review-sha256", native["review"],
                "--expect-snapshot-sha256", native["snapshot"]]
    raise ValueError("unsupported lifecycle action")


def verify(root, bound, native, directory):
    """Independent bounded postconditions; native success alone is insufficient."""
    if bound["action"] == "install":
        row, value = observed_json(root, [str(INSTALLED), "install-status", "-project",
                                   bound["project"]], directory, "install-status")
        checks = {"status_observed": row["verdict"] == "OBSERVED",
                  "installed_binary_matches": file_record(INSTALLED)["sha256"] == bound["binary"]["sha256"],
                  "installed_project_matches": isinstance(value, dict) and value.get("native_project") == bound["project"],
                  "installed_commit_matches": isinstance(value, dict) and value.get("build_commit") == bound["source"]["commit"],
                  "service_active": isinstance(value, dict) and value.get("service_active") is True,
                  "no_restart_required": isinstance(value, dict) and value.get("restart_required") is False}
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
        checks = {"native_complete": outcome.get("approved_review_sha256") == native["review"]
                  and outcome.get("host_machine_id_sha256") == native["host"]
                  and outcome.get("scope") == "full",
                  "owned_paths_removed": all(not p.exists() and not p.is_symlink() for p in paths),
                  "incus_active": subprocess.run(["systemctl", "is-active", "--quiet", "incus.service"],
                      timeout=30, check=False).returncode == 0,
                  "private_archive_present": archive_ok}
    return {"checks": checks, "verdict": "PASS" if all(checks.values()) else "REVIEW_REQUIRED"}


def apply(root, commit, directory, *, receipt_sha, action, project, approve_local=False):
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
               if action == "install" else {})
    if binding(root, commit, action, project, **options) != bound:
        raise ValueError("source, wrapper or binary changed")
    record = receipt["native_plan"]
    if record["path"] != str(directory / "native/plan.log"):
        raise ValueError("native evidence path differs")
    native = native_review(action, exact_text(record), project, bound["binary"]["sha256"])
    output = new_directory(directory / "apply", outside=root)
    # A second invocation cannot overwrite or retry this original, even if the
    # process is interrupted before a result is written. Use native diagnostics.
    write_json(output / "intent.json", {"action": action, "project": project,
               "receipt_sha256": receipt_sha, "source_commit": commit})
    row = invoke(root, apply_argv(bound, native), output / "apply.log", timeout=300)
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
