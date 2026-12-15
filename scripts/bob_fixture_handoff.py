"""Read-only handoff of exact, already-created disposable fixtures."""
from __future__ import annotations

import re
import uuid

from mcp_suite_batch import exclusive_json

SCOPE = "CALLER_OWNED_DISPOSABLE_FIXTURES"


def controller_identity(status):
    if not all(v is True for v in (status.get("ready"), status.get("mcp_ready"),
                                   status.get("native", {}).get("ready"))):
        raise ValueError("installed MCP not ready")
    result = {key: status.get(key) for key in ("commit", "version", "binary_sha256", "schema_version")}
    result["project"] = status["native"]["project"]
    if (not isinstance(result["commit"], str) or not re.fullmatch("[0-9a-f]{40}", result["commit"])
            or not isinstance(result["binary_sha256"], str) or not re.fullmatch("[0-9a-f]{64}", result["binary_sha256"])
            or not isinstance(result["version"], str) or not result["version"]
            or type(result["schema_version"]) is not int
            or not isinstance(result["project"], str) or not result["project"]):
        raise ValueError("invalid installed identity")
    return result


def original_fixture(client, original, project):
    if not isinstance(original, str) or not re.fullmatch("[0-9a-f]{32}", original):
        raise ValueError("exact create original required")
    op = client.operation_get(original)
    if (op.get("operation_id") != original or op.get("action") != "box_create"
            or op.get("state") != "SUCCEEDED"):
        raise ValueError("successful create original required")
    ids = [r["id"] for r in op.get("resources", [])
           if r.get("type") == "box" and r.get("role") == "created"]
    if len(ids) != 1 or not isinstance(ids[0], str) or str(uuid.UUID(ids[0])) != ids[0]:
        raise ValueError("ambiguous created Box identity")
    box_id = ids[0]
    if any(op.get(k, box_id) != box_id for k in ("box_id", "box_uuid")):
        raise ValueError("create receipt identity mismatch")
    box = client.call("box_get", {"box_id": box_id}).structured["box"]
    if (box.get("box_id") != box_id or box.get("project") != project
            or box.get("native_state") != "Running"
            or not isinstance(box.get("name"), str) or not box["name"]):
        raise ValueError("fixture is not a live running owned Box")
    return {"original": original, "box_id": box_id, "name": box["name"]}


def observe_fixtures(client, originals, project):
    if not isinstance(originals, list) or not 1 <= len(originals) <= 2:
        raise ValueError("one or two ordered create originals required")
    rows = [original_fixture(client, oid, project) for oid in originals]
    if len({r["box_id"] for r in rows}) != len(rows):
        raise ValueError("duplicate fixture")
    return rows


def create_handoff(client, originals, *, project, commit, output_dir):
    identity = controller_identity(client.host_status())
    if identity["project"] != project or identity["commit"] != commit:
        raise ValueError("unexpected controller identity")
    rows = observe_fixtures(client, originals, project)
    if controller_identity(client.host_status()) != identity:
        raise ValueError("controller identity changed")
    result = {"schema_version": 1, "scope": SCOPE, "controller": identity, "fixtures": rows}
    output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
    exclusive_json(output_dir / "fixture-handoff.json", result)
    return result


def verify_handoff(client, handoff, *, count):
    if (not isinstance(handoff, dict)
            or set(handoff) != {"schema_version", "scope", "controller", "fixtures"}
            or type(handoff["schema_version"]) is not int or handoff["schema_version"] != 1
            or handoff["scope"] != SCOPE or not isinstance(handoff["fixtures"], list)
            or len(handoff["fixtures"]) != count or not 1 <= count <= 2
            or any(not isinstance(r, dict) or set(r) != {"original", "box_id", "name"}
                   for r in handoff["fixtures"])):
        raise ValueError("invalid fixture handoff")
    identity = controller_identity(client.host_status())
    if handoff["controller"] != identity:
        raise ValueError("fixture controller mismatch")
    rows = observe_fixtures(client, [r["original"] for r in handoff["fixtures"]], identity["project"])
    if rows != handoff["fixtures"] or controller_identity(client.host_status()) != identity:
        raise ValueError("fixture handoff no longer matches")
    return [r["box_id"] for r in rows]


def fixture_create_case(requests):
    """One or two named fixtures using the same journaled setup primitives."""
    from mcp_suite_ci import mutation, ready_steps

    if not isinstance(requests, list) or not 1 <= len(requests) <= 2:
        raise ValueError("one or two explicit Box create requests required")
    allowed = {"name", "image", "cpu", "memory_mib", "disk_gib", "start", "internet",
               "lxc.apparmor.profile"}
    names = set()
    steps = []
    for slot, request in zip(("a", "b"), requests):
        if not isinstance(request, dict) or set(request) - allowed:
            raise ValueError("unsupported fixture create option")
        name = request.get("name")
        if (not isinstance(name, str) or not re.fullmatch(r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?", name)
                or name in names):
            raise ValueError("distinct explicit fixture name required")
        names.add(name)
        if ("image" in request and (not isinstance(request["image"], str)
                or not request["image"] or len(request["image"]) > 256 or "$" in request["image"])):
            raise ValueError("invalid fixture image")
        if request.get("start", True) is not True or request.get("internet", False) is not False:
            raise ValueError("fixture must start with internet disabled")
        if request.get("lxc.apparmor.profile", "unset") not in ("unset", "unchanged"):
            raise ValueError("unsupported fixture AppArmor profile")
        for key, lo, hi in (("cpu", 1, 64), ("memory_mib", 128, 262144), ("disk_gib", 2, 2048)):
            if key in request and (type(request[key]) is not int or not lo <= request[key] <= hi):
                raise ValueError("invalid fixture resource limit")
        args = dict(cpu=1, memory_mib=768, disk_gib=4, internet=False)
        args.update(request)
        # Commit the stopped Box's ownership before attempting guest Start.
        # A failed Start must not strand a compound Create in UNKNOWN.
        args["start"] = False
        box = "$" + "{" + slot + "}"
        steps.append(mutation("create-" + slot, "box_create", args,
                              capture={slot: "/operation/box_id"}))
        steps.append(mutation("start-" + slot, "box_start", {"box_id": box}))
        steps.extend(ready_steps(slot, box))
    return {"schema_version": 1, "id": "bob-fixture-create", "steps": steps}


def provision_fixtures(client, requests, *, project, commit, output_dir, disposable=False):
    """Create and keep exact fixtures; never clean up or replay an uncertain effect."""
    from mcp_suite import read_json
    from mcp_suite_batch import run_many
    from mcp_suite_ci import fixture_ids
    from mcp_testkit import MCPError

    if not disposable or getattr(client, "allow_mutations", False) is not True:
        raise ValueError("explicit authorized disposable mutation client required")
    case = fixture_create_case(requests)
    identity = controller_identity(client.host_status())
    if identity["project"] != project or identity["commit"] != commit:
        raise ValueError("unexpected controller identity")
    output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
    index = {"schema_version": 1, "verdict": "ERROR", "controller": identity,
             "fixture_ownership": "CALLER_OWNED", "setup": "setup"}
    try:
        result = run_many([case], client, inputs={case["id"]: {}}, output_dir=output_dir / "setup",
                          evidence_kind="BOB_INSTALLED_FIXTURE_SETUP")
        report = read_json(output_dir / "setup" / (case["id"] + ".json"))
        # Report historical original receipts even on a later Start/readiness
        # failure. These are navigation, not a live handoff or retry permit.
        index["recorded_create_receipts"] = []
        for slot in ("a", "b")[:len(requests)]:
            matches = [r for r in report["records"] if r["step"] == "create-" + slot]
            if len(matches) != 1:
                raise ValueError("missing fixture Create report row")
            row = matches[0]
            receipt = row.get("receipt", {})
            original = receipt.get("operation_id")
            if not isinstance(original, str) or not re.fullmatch("[0-9a-f]{32}", original):
                if row["verdict"] == "PASS":
                    raise ValueError("passing Create lacks original ID")
                continue
            recorded = {"slot": slot, "original": original, "verdict": row["verdict"],
                        "state": receipt.get("state", "UNVERIFIED")}
            if row["verdict"] == "PASS":
                # Reuse the same strict UUID checks as successful setup.
                # fixture_ids expects create-a for a single-row report.
                ids = fixture_ids({"records": [dict(row, step="create-a")]}, 1)
                recorded["box_id"] = ids[0]
            index["recorded_create_receipts"].append(recorded)
        if result["verdict"] != "PASS":
            index["verdict"] = result["verdict"]
            return index
        ids = fixture_ids(report, len(requests))
        originals = [r["receipt"]["operation_id"] for slot in ("a", "b")[:len(requests)]
                     for r in report["records"] if r["step"] == "create-" + slot]
        rows = observe_fixtures(client, originals, project)
        if ([r["box_id"] for r in rows] != ids
                or [r["name"] for r in rows] != [r["name"] for r in requests]
                or controller_identity(client.host_status()) != identity):
            raise ValueError("fixture creation postcondition mismatch")
        handoff = {"schema_version": 1, "scope": SCOPE, "controller": identity, "fixtures": rows}
        exclusive_json(output_dir / "fixture-handoff.json", handoff)
        index.update(verdict="PASS", fixtures=rows, handoff="fixture-handoff.json")
        return index
    except KeyboardInterrupt:
        index["verdict"] = "INTERRUPTED"
        return index
    except (MCPError, ValueError, TypeError, KeyError, OSError) as exc:
        index["error_type"] = type(exc).__name__
        return index
    finally:
        exclusive_json(output_dir / "index.json", index)
