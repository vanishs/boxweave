#!/usr/bin/env python3
"""Optional one-command local MCP acceptance on an authorized installation."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import pwd
import re
import signal
import subprocess
import sys
import time
import uuid

from mcp_suite_batch import exclusive_json, inspect_journal
from mcp_suite_ci import execute, fixture_count, verify_status, write_index
from bob_fixture_handoff import controller_identity, verify_handoff, fixture_create_case, provision_fixtures
from mcp_suite import read_json
from mcp_suite_profiles import READONLY_CASES, cases_for, plan
from mcp_testkit import LoopbackMCP, MCPError, token_from_env, token_from_file

ENDPOINT = "http://127.0.0.1:18650/mcp"
BIN = "/usr/local/bin/boxweave"


class LocalLease:
    """Use only ordinary installed CLI authority; no password or sudo automation."""
    def __init__(self, root):
        self.root = root
        self.actor_id = None
        self.state = "NOT_STARTED"
        account = pwd.getpwnam("boxweave")
        self.project = "user-" + str(account.pw_uid)
        if os.geteuid() == account.pw_uid:
            self.prefix = [BIN]
        elif os.geteuid() == 0:
            self.prefix = ["/usr/sbin/runuser", "-u", "boxweave", "--", BIN]
        else:
            raise ValueError("local CLI authority required")
        if not Path(BIN).is_file():
            raise ValueError("installed CLI unavailable")

    def command(self, *args):
        return subprocess.run(self.prefix + list(args), capture_output=True,
                              text=True, timeout=30, check=False)

    def acquire(self):
        # No plaintext receipt is ever written. A missing receipt is uncertain.
        exclusive_json(self.root / "credential-intent.json",
                       {"project": self.project, "ttl": "30m", "action": "token-create"})
        self.state = "ISSUANCE_UNCERTAIN"
        result = self.command("token-create", "-project", self.project, "-ttl", "30m")
        lines = result.stdout.splitlines()
        match = re.fullmatch(r"id=([0-9a-f]{32}) expires=(\S+)", lines[0]) if lines else None
        if match:
            self.actor_id = match[1]
            self.state = "ISSUED"
            exclusive_json(self.root / "credential-id.json",
                           {"project": self.project, "id": self.actor_id, "expires": match[2]})
        if result.returncode or not match or len(lines) != 2 or not lines[1].startswith("token="):
            raise ValueError("invalid CLI issuance receipt")
        value = lines[1][6:]
        if not value or len(value) > 8192 or any(ch in value for ch in "\r\n\x00"):
            raise ValueError("invalid credential")
        return value

    def release(self):
        if self.actor_id is None:
            return self.state
        self.state = "REVOCATION_UNCERTAIN"
        result = self.command("token-revoke", "-project", self.project, "-id", self.actor_id)
        if result.returncode == 0:
            self.state = "REVOKED"
        return self.state


def status_identity(status):
    identity = controller_identity(status)
    for key, value in (("owned", status["project_capacity"]["owned"]),
                       ("pending_creates", status["project_capacity"]["pending_creates"]),
                       ("active_directions", status["scoped_peer_capacity"]["active_directions"])):
        if type(value) is not int or value < 0:
            raise ValueError("invalid observed capacity")
        identity[key] = value
    return identity


def inspect_run(root, *, compact=False):
    """Offline only: never resume mutations, revoke a guessed ID, or delete resources."""
    suite = root / "suite"
    paths = sorted([p for stage in ("setup", "cases", "teardown")
                    for p in (suite / stage).glob("*.jsonl")]
                   + list((root / "fixture" / "setup").glob("*.jsonl"))
                   + list((suite / "payload").glob("*/*.jsonl")))
    result = {"scope": "OFFLINE_INSPECTION_ONLY", "journals": []}
    for path in paths:
        try:
            value = inspect_journal(path, compact=compact)
        except (ValueError, OSError, KeyError, TypeError):
            value = {"journal_complete": False, "error": "INVALID_OR_PARTIAL_JOURNAL"}
        result["journals"].append({"path": str(path.relative_to(root)), "inspection": value})
    result["credential_intent_present"] = (root / "credential-intent.json").is_file()
    result["credential_id_present"] = (root / "credential-id.json").is_file()
    result["final_index_present"] = (root / "index.json").is_file()
    return result


def run_local(args, cases, root, *, supplied_token=None, expected_binary=None,
              native_empty=None, evidence_kind="INSTALLED_LOCAL_MCP"):
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    start = time.monotonic()
    index = {"schema_version": 1, "profile": args.profile, "evidence_kind": evidence_kind,
             "verdict": "ERROR", "credential": "NOT_STARTED", "stages": [],
             "selected_cases": [c["id"] for c in cases]}
    lease = None
    try:
        payload_matrix = getattr(args, "endpoint_matrix", False)
        revoke_ids = getattr(args, "revoke_forward", None) or []
        if revoke_ids and (not payload_matrix or not getattr(args, 'fixture_handoff', None) or cases
                           or len(revoke_ids) > 8 or len(set(revoke_ids)) != len(revoke_ids)
                           or any(not re.fullmatch('[0-9a-f]{32}', fid) for fid in revoke_ids)):
            raise ValueError('explicit prior revoke requires standalone matrix and existing handoff')
        mutate = payload_matrix or any(c["id"] not in READONLY_CASES for c in cases)
        count = fixture_count(cases) or (1 if payload_matrix and not cases else 0)
        if not cases and not payload_matrix:
            raise ValueError("no selected acceptance cases")
        handoff_path = getattr(args, "fixture_handoff", None)
        request_paths = getattr(args, "fixture_request", None) or []
        if handoff_path is not None and request_paths:
            raise ValueError("choose existing or new fixtures")
        handoff, requests = None, None
        if payload_matrix and (not (handoff_path or request_paths) or args.url != ENDPOINT):
            raise ValueError("payload matrix requires explicit custom fixtures on the local endpoint")
        if handoff_path is not None or request_paths:
            if (args.profile != "affected" or not getattr(args, "ack_disposable", False)
                    or native_empty is not None or count == 0
                    or any(not set(c.get("inputs", [])) & {"box", "box_a", "box_b"} for c in cases)
                    or any(s["tool"] in {"box_create", "box_clone", "box_delete", "box_rebuild"}
                           for c in cases for s in c["steps"])):
                raise ValueError("custom fixtures require explicit selected disposable cases")
            if not (supplied_token is not None or args.token_file or args.token_env
                    or os.environ.get("BOXWEAVE_MCP_TOKEN")):
                raise ValueError("custom fixtures require an existing authorized client")
            if request_paths:
                if (not args.expected_head or not re.fullmatch("[0-9a-f]{40}", args.expected_head)
                        or len(request_paths) != count
                        or any(p.stat().st_size > 65536 for p in request_paths)):
                    raise ValueError("exact bounded fixture requests required")
                requests = [read_json(p) for p in request_paths]
                fixture_create_case(requests)
            else:
                if handoff_path.stat().st_size > 65536:
                    raise ValueError("fixture handoff exceeds limit")
                handoff = read_json(handoff_path)
                if not isinstance(handoff, dict):
                    raise ValueError("invalid fixture handoff")
        if supplied_token is not None:
            value = supplied_token
            index["credential"] = "SUPPLIED_NOT_REVOKED"
        elif args.token_file:
            value = token_from_file(args.token_file)
            index["credential"] = "SUPPLIED_NOT_REVOKED"
        elif args.token_env or os.environ.get("BOXWEAVE_MCP_TOKEN"):
            value = token_from_env(args.token_env or "BOXWEAVE_MCP_TOKEN")
            index["credential"] = "SUPPLIED_NOT_REVOKED"
        else:
            if args.url != ENDPOINT:
                raise ValueError("automatic CLI issuance supports only default loopback endpoint")
            lease = LocalLease(root)
            value = lease.acquire()
        with LoopbackMCP(args.url, token=value, allow_mutations=mutate, timeout=60) as client:
            baseline = status_identity(client.host_status())
            if lease is not None and baseline["project"] != lease.project:
                raise ValueError("local CLI and MCP project mismatch")
            if args.expected_head and baseline["commit"] != args.expected_head:
                raise ValueError("installed source mismatch")
            index["candidate"] = baseline
            if payload_matrix:
                import hashlib
                if hashlib.sha256(Path(BIN).read_bytes()).hexdigest() != baseline["binary_sha256"]:
                    raise ValueError("payload probe host is not the installed candidate")
            borrowed_ids = None
            if requests is not None:
                index["fixture_ownership"] = "CREATED_CALLER_CLEANUP"
                index["fixture_setup"] = "fixture/index.json"
                outcome = provision_fixtures(client, requests, project=baseline["project"],
                                             commit=baseline["commit"], output_dir=root / "fixture",
                                             disposable=True)
                index["recorded_create_receipts"] = outcome.get("recorded_create_receipts", [])
                if outcome["verdict"] != "PASS":
                    index["verdict"] = outcome["verdict"]
                    return index
                handoff = read_json(root / "fixture" / "fixture-handoff.json")
                index["fixture_handoff"] = "fixture/fixture-handoff.json"
                expected = dict(baseline, owned=baseline["owned"] + len(requests))
                if status_identity(client.host_status()) != expected:
                    raise ValueError("unexpected capacity change after fixture setup")
                baseline = expected
                index["candidate_after_fixture_setup"] = baseline
            if handoff is not None:
                borrowed_ids = verify_handoff(client, handoff, count=count)
                index["fixture_ids"] = borrowed_ids
                index.setdefault("fixture_ownership", "BORROWED_CALLER_CLEANUP")

            def verify(status):
                if expected_binary is not None:
                    verify_status(status, args.expected_head, expected_binary)
                if status_identity(status) != baseline:
                    raise ValueError("installed identity or observed capacity changed")

            result = execute(client, cases, root / "suite", profile=args.profile,
                             head=baseline["commit"], status_check=verify, native_empty=native_empty,
                             evidence_kind=evidence_kind, progress=lambda name: print("MCP stage: " + name, file=sys.stderr, flush=True),
                             **({"borrowed_ids": borrowed_ids} if borrowed_ids is not None else {}),
                             **({"payload_matrix": True} if payload_matrix else {}),
                             **({"revoke_ids": revoke_ids} if revoke_ids else {}))
            index["verdict"] = result["verdict"]
            index["stages"] = result["stages"]
            index["suite_index"] = "suite/index.json"
            if "fixture_ids" in result:
                index["fixture_ids"] = result["fixture_ids"]
            if handoff is not None and index["verdict"] == "PASS":
                index["verdict"] = "ERROR"
                verify_handoff(client, handoff, count=count)
                verify(client.host_status())
                index["verdict"] = "PASS"
    except KeyboardInterrupt:
        index["verdict"] = "INTERRUPTED"
    except (MCPError, ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError) as exc:
        index["error_type"] = type(exc).__name__
    finally:
        if lease is not None:
            try:
                index["credential"] = lease.release()
            except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt):
                index["credential"] = lease.state
            if index["credential"] != "REVOKED" and index["verdict"] == "PASS":
                index["verdict"] = "ERROR"
        index["elapsed_seconds"] = round(time.monotonic() - start, 3)
        write_index(root, index)
    return index


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    selection = p.add_mutually_exclusive_group()
    selection.add_argument("--full", action="store_true", help="authorize mutating disposable-fixture suite")
    selection.add_argument("--affected", action="store_true", help="authorize selected disposable-fixture cases")
    selection.add_argument("--inspect-run", type=Path, help="offline inspect a previous run, never replay")
    selection.add_argument("--plan", choices=("contract", "smoke", "affected", "full", "specialist"))
    p.add_argument("--compact", action="store_true", help="compact offline journal evidence with --inspect-run")
    p.add_argument("--case", action="append", default=[])
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--output-dir", type=Path)
    p.add_argument("--url", default=ENDPOINT)
    p.add_argument("--expected-head")
    fixtures = p.add_mutually_exclusive_group()
    fixtures.add_argument("--fixture-handoff", type=Path, help="borrow exact caller-owned disposable fixtures")
    fixtures.add_argument("--fixture-request", type=Path, action="append",
                          help="create named disposable fixtures, run selected cases and retain them")
    p.add_argument("--ack-disposable", action="store_true", help="confirm custom fixture use")
    p.add_argument("--endpoint-matrix", action="store_true", help="verify local installed endpoint payloads and FD, optionally with selected cases")
    p.add_argument('--revoke-forward', action='append', default=[], help='explicit confirmed Unix Forward to revoke before standalone matrix; repeat for all existing listeners')
    creds = p.add_mutually_exclusive_group()
    creds.add_argument("--token-file", type=Path)
    creds.add_argument("--token-env")
    args = p.parse_args(argv)
    try:
        custom = bool(args.fixture_handoff or args.fixture_request)
        if (custom != args.ack_disposable or (custom and not args.affected)
                or (args.endpoint_matrix and not custom)):
            raise ValueError("custom fixtures require affected mode and explicit disposable acknowledgement")
        if args.compact and not args.inspect_run:
            raise ValueError("compact requires offline inspection")
        if args.inspect_run or args.plan:
            if args.output_dir or args.token_file or args.token_env or args.expected_head or args.url != ENDPOINT or custom or args.endpoint_matrix or args.revoke_forward:
                raise ValueError("offline selection does not accept live options")
            if args.inspect_run:
                if args.case or args.tag or not args.inspect_run.is_dir():
                    raise ValueError("invalid run directory")
                result = inspect_run(args.inspect_run, compact=args.compact)
            else:
                result = plan(args.plan, case_ids=args.case, tags=args.tag)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0
        args.profile = "full" if args.full else "affected" if args.affected else "smoke"
        cases = ([] if args.endpoint_matrix and not (args.case or args.tag)
                 else cases_for(args.profile, case_ids=args.case, tags=args.tag))
        if args.expected_head and not re.fullmatch("[0-9a-f]{40}", args.expected_head):
            raise ValueError("invalid expected source")
        root = args.output_dir or Path.cwd() / ("mcp-acceptance-" + uuid.uuid4().hex[:16])
        print("MCP acceptance: " + args.profile + "; report: " + str(root), flush=True)
        result = run_local(args, cases, root)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["verdict"] == "PASS" else 130 if result["verdict"] == "INTERRUPTED" else 1
    except (MCPError, ValueError, TypeError, KeyError, OSError):
        print("ERROR: invalid selection, output path or local prerequisites (details omitted)", file=sys.stderr)
        return 2


def terminate(_signum, _frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, terminate)
    raise SystemExit(main())
