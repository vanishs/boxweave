"""Compile typed development stages into one existing journaled MCP scenario."""
from __future__ import annotations

import copy
import json
import re

from mcp_artifact import seal_case, publish_case, reviewed
from mcp_suite import VAR, digest, validate, unique_object
from mcp_transfer import copy_case, upload_case, read_source, sha256, target, SHA, MAX_UPLOAD, MAX_CHUNKS

LABEL = re.compile(r"[a-z][a-z0-9_]{0,15}")
COMMIT = re.compile(r"[0-9a-f]{40}")
PROJECT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}")
FIELDS = {
    "upload": {"id", "kind", "source_file", "destination", "size", "sha256", "chunk_bytes"},
    "copy": {"id", "kind", "source", "destination", "sha256"},
    "seal": {"id", "kind", "source", "size", "sha256"},
    "publish": {"id", "kind", "artifact_from", "destination", "size", "sha256"},
}


def read_manifest(path):
    data = read_source(path)
    if len(data) > 65536:
        raise ValueError("workflow manifest exceeds bound")
    return json.loads(data, object_pairs_hook=unique_object)


def catalog():
    return {"schema_version": 1, "scope": "OFFLINE_TYPED_STAGE_CATALOG",
            "manifest_fields": ["schema_version", "project", "expected_commit", "stages"],
            "endpoint_fields": ["box_id", "path"], "max_stages": 8,
            "max_upload_bytes": MAX_UPLOAD, "max_upload_chunks": MAX_CHUNKS,
            "stages": [{"kind": kind, "required_fields": sorted(fields)}
                       for kind, fields in FIELDS.items()],
            "artifact_from": "earlier matching seal stage ID",
            "mutating_execution": "existing authorized client and disposable fixture opt-in"}


def endpoint(value):
    if not isinstance(value, dict) or set(value) != {"box_id", "path"}:
        raise ValueError("exact Box endpoint required")
    return target(**value)


def namespace(case, label, *, artifact_ref=None):
    """Bind references at compile time; never recursively interpret captured data."""
    variables = case.get("variables", {})
    captures = {name for step in case["steps"] for name in step.get("capture", {})}
    aliases = {name: label + "_" + name for name in set(variables) | captures}
    if artifact_ref:
        if "artifact" not in variables:
            raise ValueError("artifact binding unavailable")
        aliases["artifact"] = artifact_ref

    def rename(value):
        if isinstance(value, str):
            return VAR.sub(lambda m: "${" + aliases.get(m[1], m[1]) + "}", value)
        if isinstance(value, list):
            return [rename(v) for v in value]
        if isinstance(value, dict):
            return {k: rename(v) for k, v in value.items()}
        return value

    steps = []
    for step in case["steps"]:
        row = copy.deepcopy(step)
        row["id"] = label + "-" + step["id"]
        row["args"] = rename(row["args"])
        if "idempotency_key" in row["args"]:
            row["args"]["idempotency_key"] = "${run_id}-" + row["id"]
        if "assert" in row:
            row["assert"] = rename(row["assert"])
        if "capture" in row:
            row["capture"] = {aliases[k]: v for k, v in row["capture"].items()}
        steps.append(row)
    return ({aliases[k]: v for k, v in variables.items()
             if not (artifact_ref and k == "artifact")}, steps)


def compile_workflow(manifest, *, source_reader=read_source):
    """No connection or effects. Source bytes stay in memory, not in plan output."""
    if (not isinstance(manifest, dict)
            or set(manifest) != {"schema_version", "project", "expected_commit", "stages"}
            or type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1
            or not isinstance(manifest["project"], str) or not PROJECT.fullmatch(manifest["project"])
            or not isinstance(manifest["expected_commit"], str) or not COMMIT.fullmatch(manifest["expected_commit"])
            or not isinstance(manifest["stages"], list) or not 1 <= len(manifest["stages"]) <= 8):
        raise ValueError("invalid workflow manifest")
    variables, stages, sealed, destinations, labels = {}, [], {}, set(), set()
    steps = [{"id": "verify-controller", "tool": "host_status", "args": {},
              "assert": [{"path": "/native/project", "equals": manifest["project"]},
                         {"path": "/commit", "equals": manifest["expected_commit"]},
                         {"path": "/ready", "equals": True},
                         {"path": "/mcp_ready", "equals": True}]}]
    total_upload = 0
    for item in manifest["stages"]:
        if not isinstance(item, dict):
            raise ValueError("invalid workflow stage")
        kind, label = item.get("kind"), item.get("id")
        if (not isinstance(kind, str) or kind not in FIELDS or set(item) != FIELDS[kind]
                or not isinstance(label, str) or not LABEL.fullmatch(label) or label in labels):
            raise ValueError("unknown stage or invalid stage fields")
        labels.add(label)
        expected = item["sha256"]
        if not isinstance(expected, str) or not SHA.fullmatch(expected):
            raise ValueError("reviewed SHA-256 required")
        dest = endpoint(item["destination"]) if "destination" in item else None
        if dest is not None:
            identity = (dest["box_id"], dest["path"])
            if identity in destinations:
                raise ValueError("workflow cannot write a destination twice")
            destinations.add(identity)
        artifact_ref = None
        if kind == "upload":
            reviewed("0"*32, item["size"], expected)
            source = item["source_file"]
            if not isinstance(source, str) or not source.startswith("/"):
                raise ValueError("explicit absolute local source required")
            data = source_reader(source)
            total_upload += len(data)
            if len(data) != item["size"] or sha256(data) != expected or total_upload > MAX_UPLOAD:
                raise ValueError("local source does not match reviewed size/digest or workflow byte budget")
            case = upload_case(data, dest, chunk_bytes=item["chunk_bytes"])
        elif kind == "copy":
            case = copy_case(endpoint(item["source"]), dest, expected)
        elif kind == "seal":
            case = seal_case(endpoint(item["source"]), item["size"], expected)
            sealed[label] = (item["size"], expected)
        else:
            ref = item["artifact_from"]
            if not isinstance(ref, str) or sealed.get(ref) != (item["size"], expected):
                raise ValueError("publish requires an earlier matching reviewed seal stage")
            case = publish_case("0"*32, item["size"], expected, dest)
            artifact_ref = ref + "_artifact"
        new_vars, new_steps = namespace(case, label, artifact_ref=artifact_ref)
        if variables.keys() & new_vars.keys():
            raise ValueError("colliding namespaced variables")
        variables.update(new_vars)
        steps.extend(new_steps)
        stages.append({**item, "steps": len(new_steps)})
    case = validate({"schema_version": 1, "id": "bob-typed-workflow",
                     "variables": variables, "steps": steps})
    scenario_sha256 = digest(case)
    manifest_sha256 = digest(manifest)
    return case, {"scope": "OFFLINE_PLAN_NOT_EXECUTED", "project": manifest["project"],
                  "expected_commit": manifest["expected_commit"], "stages": stages,
                  "scenario_sha256": scenario_sha256, "manifest_sha256": manifest_sha256,
                  "plan_sha256": digest({"scenario_sha256": scenario_sha256,
                                         "manifest_sha256": manifest_sha256}),
                  "step_count": len(steps)}


def compact_result(report, plan, journal):
    def stage_verdict(stage):
        rows = [r for r in report["records"] if r["step"].startswith(stage["id"] + "-")]
        return ("PASS" if len(rows) == stage["steps"] and
                all(r["verdict"] == "PASS" for r in rows) else "NOT_PASSED")

    return {"scope": "AUTHORIZED_LOCAL_WORKFLOW", "scenario_sha256": plan["scenario_sha256"],
            "plan_sha256": plan["plan_sha256"],
            "run_id": report["run_id"], "verdict": report["verdict"], "journal": str(journal),
            "tool_calls": report["tool_calls"], "stages": [
                {"id": stage["id"], "kind": stage["kind"], "steps": stage["steps"],
                 "sha256": stage["sha256"], "verdict": stage_verdict(stage)}
                for stage in plan["stages"]],
            "review": [{"step": r["step"], "verdict": r["verdict"],
                        **({"receipt": r["receipt"]} if "receipt" in r else {}),
                        **({"diagnostic": r["diagnostic"]} if "diagnostic" in r else {})}
                       for r in report["records"] if r["verdict"] not in ("PASS", "SKIP")
                       or (r.get("receipt", {}).get("artifact_id") and r["step"].endswith("-seal"))],
            "safe_to_retry_unknown": False}
