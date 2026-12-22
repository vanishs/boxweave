#!/usr/bin/env python3
"""Loopback MCP test helper CLI. Python suites should import mcp_testkit directly."""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

from mcp_testkit import (LoopbackMCP, MCPError, ProbeReport,
                         token_from_env, token_from_file, token_from_receipt)


def credential(args):
    if getattr(args, "token_receipt", None):
        return token_from_receipt(args.token_receipt)
    if args.token_file:
        return token_from_file(args.token_file)
    return token_from_env(args.token_env)


from mcp_suite import Journal, read_json, run, validate
from mcp_suite_batch import inspect_journal, observe_journal, run_many, select_cases


def cli_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Read-only-by-default local BoxWeave MCP protocol tester")
    ap.add_argument("--url", default="http://127.0.0.1:18650/mcp", help="loopback http://127.0.0.1:PORT/mcp only")
    creds = ap.add_mutually_exclusive_group()
    creds.add_argument("--token-env", default="BOXWEAVE_MCP_TOKEN", help="environment variable containing Bearer token")
    creds.add_argument("--token-file", type=Path, help="owner-only file (chmod 600), never CLI argv raw token")
    creds.add_argument("--token-receipt", type=Path,
                       help="owner-only token-create receipt; the token is never printed")
    ap.add_argument("--timeout", type=float, default=12.0)
    ap.add_argument("--report", type=Path, help="write sanitized JSON report (no tokens/arguments)")
    ap.add_argument("--allow-mutations", action="store_true", help="opt in for disposable test fixtures only")
    ap.add_argument("--ack-disposable", action="store_true", help="acknowledge safe isolated environment for mutation")
    subs = ap.add_subparsers(dest="action", required=True)
    subs.add_parser("inspect", help="get current tool catalog, read-only annotations and negotiated protocol")
    p = subs.add_parser("smoke", help="read-only metadata, tool catalog, history and optional Activity tests")
    p.add_argument("--expected-tools", type=int)
    p.add_argument("--expected-schema", type=int)
    p.add_argument("--require-activity", action="store_true")
    p = subs.add_parser("call", help="typed tool call; default blocks all mutation and unannotated tools")
    p.add_argument("name")
    p.add_argument("--args-file", type=Path, help="JSON object containing tool parameters")
    p = subs.add_parser("operation", help="read-only wait and optional Exec stream digest")
    p.add_argument("operation_id")
    p.add_argument("--wait-seconds", type=float, default=30)
    p.add_argument("--exec-output", action="store_true")
    p.add_argument("--expected-exit", type=int, default=0)
    p.add_argument("--max-stream-bytes", type=int, default=1024*1024)
    p.add_argument("--keep-output", action="store_true",
                   help="keep bounded guest stdout/stderr after complete pagination")
    p = subs.add_parser("transfer-status", help="read-only original staged-transfer progress")
    p.add_argument("transfer_id")
    p = subs.add_parser("transfer-copy", help="verified exclusive copy on disposable fixtures")
    p.add_argument("--source-box", required=True)
    p.add_argument("--source-path", required=True)
    p.add_argument("--destination-box", required=True)
    p.add_argument("--destination-path", required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--journal", type=Path, required=True)
    p = subs.add_parser("transfer-upload", help="bounded verified staged upload on a disposable fixture")
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--destination-box", required=True)
    p.add_argument("--destination-path", required=True)
    p.add_argument("--chunk-bytes", type=int, default=65536,
                   help="upload quantum, 1..1048576; omitted uses 65536")
    p.add_argument("--journal", type=Path, required=True)
    p = subs.add_parser("transfer-resume", help="continue an original staged upload from next_range")
    p.add_argument("transfer_id")
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--destination-box", required=True)
    p.add_argument("--destination-path", required=True)
    p.add_argument("--run-id", required=True, help="original or resume run identity; reuse only for exact retries")
    p.add_argument("--journal", type=Path, required=True)
    p = subs.add_parser("artifact-seal", help="seal an exact reviewed disposable guest file")
    p.add_argument("--source-box", required=True)
    p.add_argument("--source-path", required=True)
    p.add_argument("--size", type=int, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--journal", type=Path, required=True)
    p = subs.add_parser("artifact-publish", help="publish a reviewed file Artifact into a disposable guest")
    p.add_argument("--artifact-id", required=True)
    p.add_argument("--size", type=int, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--destination-box", required=True)
    p.add_argument("--destination-path", required=True)
    p.add_argument("--journal", type=Path, required=True)
    p = subs.add_parser("artifact-verify", help="read-only verify all bytes of a reviewed file Artifact")
    p.add_argument("--artifact-id", required=True)
    p.add_argument("--project", required=True)
    p.add_argument("--size", type=int, required=True)
    p.add_argument("--sha256", required=True)
    subs.add_parser("workflow-catalog", help="discover typed workflow stage inputs offline")
    p = subs.add_parser("workflow-plan", help="compile typed workflow without connecting")
    p.add_argument("manifest", type=Path)
    p = subs.add_parser("workflow-run", help="execute a reviewed typed disposable-fixture workflow")
    p.add_argument("manifest", type=Path)
    p.add_argument("--plan-sha256", required=True)
    p.add_argument("--journal", type=Path, required=True)
    p = subs.add_parser("recover", help="read-only bounded original/UNKNOWN recovery by work_ref")
    p.add_argument("--work-ref", required=True)
    p.add_argument("--max-items", type=int, default=100)
    p = subs.add_parser("validate", help="validate a scenario without connecting")
    p.add_argument("scenario", type=Path)
    p = subs.add_parser("run", help="run a single optional scenario")
    p.add_argument("scenario", type=Path)
    p.add_argument("--inputs", type=Path, help="JSON object with declared fixture inputs")
    p.add_argument("--run-id", default=None, help="unique run identity; do not reuse after an uncertain effect")
    p.add_argument("--journal", type=Path, required=True, help="new private append-only evidence file")
    p = subs.add_parser("list", help="list selected manifest cases without connecting")
    p.add_argument("manifest", type=Path)
    p.add_argument("--case", action="append", default=[])
    p.add_argument("--tag", action="append", default=[])
    p = subs.add_parser("run-many", help="run selected cases sequentially")
    p.add_argument("manifest", type=Path)
    p.add_argument("--case", action="append", default=[])
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--batch-id")
    p = subs.add_parser("recovery-review", help="inspect exact original using native read-only recovery diagnosis")
    p.add_argument("operation_id")
    p.add_argument("--project",required=True)
    p.add_argument("--commit",required=True)
    p = subs.add_parser("continue-review", help="review exact journal and optionally original receipts")
    p.add_argument("journal", type=Path)
    p.add_argument("--run-id", required=True)
    p.add_argument("--observe", action="store_true")
    p.add_argument("--project")
    p.add_argument("--commit")
    p = subs.add_parser("recover-journal", help="inspect journal; optional live read-only observation")
    p.add_argument("journal", type=Path)
    p.add_argument("--observe", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = cli_parser().parse_args(argv)
    if args.allow_mutations and not args.ack_disposable:
        print("ERROR: --allow-mutations requires --ack-disposable", file=sys.stderr)
        return 2
    if args.ack_disposable and not args.allow_mutations:
        print("ERROR: --ack-disposable is meaningful only with --allow-mutations", file=sys.stderr)
        return 2
    if args.action == "recovery-review":
        try:
            from mcp_continue import recovery_review
            if args.allow_mutations or args.report:
                raise ValueError("recovery review is read-only")
            token = credential(args)
            with LoopbackMCP(args.url,token=token,timeout=args.timeout,allow_mutations=False) as client:
                result=recovery_review(client,args.operation_id,project=args.project,commit=args.commit)
            print(json.dumps(result,indent=2,sort_keys=True))
            return 0 if result["verdict"]=="NOT_REQUIRED" else 1
        except (MCPError,ValueError,KeyError,TypeError,OSError):
            print("ERROR: recovery observation unavailable or mismatched",file=sys.stderr)
            return 2
    if args.action == "continue-review":
        try:
            from mcp_continue import review
            if args.allow_mutations or args.report:
                raise ValueError("continuation review is read-only")
            if args.observe:
                token = credential(args)
                with LoopbackMCP(args.url,token=token,timeout=args.timeout,allow_mutations=False) as client:
                    result=review(args.journal,expected_run=args.run_id,client=client,
                                  project=args.project,commit=args.commit)
            else:
                result=review(args.journal,expected_run=args.run_id)
            print(json.dumps(result,indent=2,sort_keys=True))
            return 0 if result["verdict"]!="REVIEW_REQUIRED" else 1
        except (MCPError,ValueError,KeyError,TypeError,OSError):
            print("ERROR: continuation evidence unavailable or mismatched",file=sys.stderr)
            return 2
    if args.action == "validate":
        try:
            suite = validate(read_json(args.scenario))
            print(json.dumps({"id": suite["id"], "steps": len(suite["steps"]), "valid": True}))
            return 0
        except (ValueError, KeyError, TypeError, OSError):
            print("ERROR: invalid scenario (details omitted)", file=sys.stderr)
            return 2
    if args.action in ("list", "recover-journal", "operation", "transfer-status", "artifact-verify") and args.allow_mutations:
        print("ERROR: selected action is read-only", file=sys.stderr)
        return 2
    if args.action == "list" or (args.action == "recover-journal" and not args.observe):
        try:
            if args.action == "list":
                cases = select_cases(args.manifest, case_ids=args.case, tags=args.tag)
                result = [{"id": c["id"], "tags": c.get("tags", []), "inputs": c.get("inputs", []),
                           "steps": len(c["steps"])} for c in cases]
            else:
                result = inspect_journal(args.journal)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0
        except (ValueError, KeyError, TypeError, OSError):
            print("ERROR: invalid manifest or journal", file=sys.stderr)
            return 2
    if args.action in ("workflow-catalog", "workflow-plan", "workflow-run"):
        try:
            from mcp_workflow import compile_workflow, compact_result, read_manifest, catalog
            from mcp_transfer import execute
            if args.report or (args.action != "workflow-run" and args.allow_mutations):
                raise ValueError("workflow plan is offline; run uses its own journal")
            if args.action == "workflow-run" and not (args.allow_mutations and args.ack_disposable):
                raise ValueError("workflow run requires explicit disposable-fixture opt-in")
            if args.action == "workflow-catalog":
                print(json.dumps(catalog(), indent=2, sort_keys=True))
                return 0
            case, plan = compile_workflow(read_manifest(args.manifest))
            if args.action == "workflow-plan":
                print(json.dumps(plan, indent=2, sort_keys=True))
                return 0
            if plan["plan_sha256"] != args.plan_sha256:
                raise ValueError("reviewed workflow plan changed")
            token = credential(args)
            with LoopbackMCP(args.url, token=token, timeout=args.timeout,
                             allow_mutations=args.allow_mutations) as mcp:
                result = execute(mcp, case, args.journal, uuid.uuid4().hex)
            print(json.dumps(compact_result(result, plan, args.journal), indent=2, sort_keys=True))
            return 0 if result["verdict"] == "PASS" else 1
        except (MCPError, ValueError, KeyError, TypeError, OSError):
            print("ERROR: workflow rejected or incomplete; inspect any original journal", file=sys.stderr)
            return 1
    if args.action in ("transfer-copy", "transfer-upload", "transfer-resume", "transfer-status",
                       "artifact-seal", "artifact-publish", "artifact-verify"):
        artifact_errors = ()
        try:
            from mcp_transfer import (copy_case, upload_case, read_source, execute, status,
                                      target, inspect_source, stream_upload, stream_resume,
                                      MAX_UPLOAD)
            artifact_errors = ()
            if args.action.startswith("artifact-"):
                from mcp_artifact import seal_case, publish_case, verify
                from artifact_handoff import HandoffError
                artifact_errors = (HandoffError,)
            if args.report:
                raise ValueError("transfer uses its own bounded JSON and journal")
            stream = False
            dest = None
            case = None
            if args.action not in ("transfer-status", "artifact-verify"):
                if not args.allow_mutations or not args.ack_disposable:
                    raise ValueError("mutation requires explicit disposable-fixture opt-in")
                if args.action == "artifact-seal":
                    case = seal_case(target(args.source_box, args.source_path), args.size, args.sha256)
                else:
                    dest = target(args.destination_box, args.destination_path)
                    if args.action == "transfer-copy":
                        case = copy_case(target(args.source_box, args.source_path), dest, args.sha256)
                    elif args.action == "transfer-upload":
                        source_record = inspect_source(args.source)
                        if source_record["size"] > MAX_UPLOAD:
                            stream = True
                        else:
                            case = upload_case(read_source(args.source), dest,
                                               chunk_bytes=args.chunk_bytes)
                    elif args.action == "transfer-resume":
                        inspect_source(args.source)
                        stream = True
                    else:
                        case = publish_case(args.artifact_id, args.size, args.sha256, dest)
            token = credential(args)
            with LoopbackMCP(args.url, token=token, timeout=args.timeout,
                             allow_mutations=args.allow_mutations) as mcp:
                if args.action == "transfer-status":
                    result = status(mcp, args.transfer_id)
                    rc = 0
                elif args.action == "artifact-verify":
                    result = verify(mcp, project=args.project, artifact_id=args.artifact_id,
                                    size=args.size, digest=args.sha256)
                    rc = 0 if result["verdict"] == "VERIFIED_ARTIFACT" else 1
                elif args.action == "transfer-resume":
                    result = stream_resume(mcp, args.source, dest, args.transfer_id,
                                           args.journal, args.run_id)
                    rc = 0 if result["verdict"] == "PASS" else 1
                elif stream:
                    run_id = uuid.uuid4().hex
                    result = stream_upload(mcp, args.source, dest, args.journal, run_id,
                                           chunk_bytes=args.chunk_bytes)
                    rc = 0 if result["verdict"] == "PASS" else 1
                else:
                    run_id = uuid.uuid4().hex
                    result = execute(mcp, case, args.journal, run_id)
                    result = {"run_id": run_id, "verdict": result["verdict"],
                              "journal": str(args.journal), "tool_calls": result["tool_calls"],
                              "steps": [{"step": r["step"], "verdict": r["verdict"],
                                         **({"receipt": r["receipt"]} if "receipt" in r else {}),
                                         **({"diagnostic": r["diagnostic"]} if "diagnostic" in r else {})}
                                        for r in result["records"]]}
                    rc = 0 if result["verdict"] == "PASS" else 1
            print(json.dumps(result, indent=2, sort_keys=True))
            return rc
        except artifact_errors as exc:
            print(exc.code + ": Artifact verification refused", file=sys.stderr)
            return 1
        except (MCPError, ValueError, KeyError, TypeError, OSError, ImportError):
            print("ERROR: preparation or observation failed; preserve any existing journal", file=sys.stderr)
            return 1
    report = ProbeReport("boxweave-python-loopback-" + args.action)
    try:
        if args.action in ("run-many", "recover-journal"):
            if args.action == "run-many":
                cases = select_cases(args.manifest, case_ids=args.case, tags=args.tag)
                inputs = read_json(args.inputs)
            token = credential(args)
            with LoopbackMCP(args.url, token=token, timeout=args.timeout,
                             allow_mutations=args.allow_mutations) as mcp:
                if args.action == "run-many":
                    result = run_many(cases, mcp, inputs=inputs, output_dir=args.output_dir,
                                      batch_id=args.batch_id)
                else:
                    result = observe_journal(args.journal, mcp)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if args.action == "recover-journal" or result["verdict"] == "PASS" else 1
        if args.action == "run":
            suite = validate(read_json(args.scenario))
            inputs = read_json(args.inputs) if args.inputs else {}
            with Journal(args.journal) as journal:
                token = credential(args)
                with LoopbackMCP(args.url, token=token, timeout=args.timeout,
                                 allow_mutations=args.allow_mutations) as mcp:
                    result = run(suite, mcp, inputs=inputs, run_id=args.run_id or uuid.uuid4().hex,
                                 journal=journal)
                if args.report:
                    with args.report.open("x", encoding="utf-8") as out:
                        json.dump(result, out, indent=2, sort_keys=True)
                        out.write("\n")
                print(json.dumps(result, indent=2, sort_keys=True))
                return 0 if result["verdict"] == "PASS" else 1
        token = credential(args)
        with LoopbackMCP(args.url, token=token, timeout=args.timeout,
                         allow_mutations=args.allow_mutations) as mcp:
            tools = mcp.all_tools()
            if args.action == "inspect":
                result = {
                    "tool_count": len(tools), "names": sorted(tools),
                    "read_only": sorted(n for n, t in tools.items() if (t.get("annotations") or {}).get("readOnlyHint") is True),
                    "protocol": mcp.protocol,
                    "scope": "LOCAL_LOOPBACK_ONLY",
                }
                report.check("tools_list", bool(tools))
            elif args.action == "smoke":
                report.check("tools_list_nonempty", bool(tools))
                if args.expected_tools is not None:
                    report.check("expected_tool_count", len(tools) == args.expected_tools)
                status = mcp.host_status()
                report.check("host_status_schema_present", isinstance(status.get("schema_version"), int))
                if args.expected_schema is not None:
                    report.check("expected_schema_version", status["schema_version"] == args.expected_schema)
                page = mcp.operation_list(limit=2)
                report.check("operation_list_bounded", isinstance(page.get("operations"), list))
                if "box_activity_get" in tools:
                    act = mcp.activity("issues", limit=2)
                    report.check("activity_source_sqlite", act.get("source") == "SQLITE_SNAPSHOT")
                    report.check("activity_does_not_claim_complete_native", act.get("attention_complete") is False)
                elif args.require_activity:
                    report.check("required_activity_exposed", False)
                result = report.as_dict()
            elif args.action == "operation":
                from mcp_operation import observe
                if args.report:
                    raise ValueError("operation emits its own bounded JSON; redirect stdout")
                result = observe(mcp, args.operation_id, seconds=args.wait_seconds,
                                 exec_output=args.exec_output, expected_exit=args.expected_exit,
                                 max_stream_bytes=args.max_stream_bytes,
                                 keep_output=args.keep_output)
                print(json.dumps(result, indent=2, sort_keys=True))
                return 0 if result["verdict"] in ("OPERATION_SUCCEEDED", "EXEC_VERIFIED") else 1
            elif args.action == "call":
                params = json.loads(args.args_file.read_text(encoding="utf-8")) if args.args_file else {}
                if not isinstance(params, dict):
                    raise ValueError("tool args-file must contain a JSON object")
                reply = mcp.call(args.name, params)
                report.check("tool_result_valid", isinstance(reply.structured, dict))
                # Do not print arbitrary guest/file/output data. Tests may
                # inspect the returned structure in memory via the library.
                result = {"tool": args.name, "keys": sorted(reply.structured),
                          "tracking_id": reply.structured.get("tracking_id"),
                          "scope": "LOCAL_LOOPBACK_ONLY", "outcome": "MCP_CALL_RETURNED_NOT_NATIVE_PROOF"}
            else:
                result = mcp.recover_work(args.work_ref, max_items=args.max_items)
                report.check("manifest_is_explicitly_read_only", result["safe_to_retry_unknown"] is False)
        if args.report:
            report.write(args.report)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except (MCPError, ValueError, KeyError, TypeError, OSError, json.JSONDecodeError, AssertionError) as exc:
        # CLI never echoes exception text from server or raw credential.
        if args.report and args.action not in ("run", "run-many", "recover-journal"):
            try:
                report.write(args.report)
            except OSError:
                pass
        print(f"ERROR: {type(exc).__name__}: local MCP probe failed (details omitted)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
