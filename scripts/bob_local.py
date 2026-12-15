#!/usr/bin/env python3
"""Local BOB development entrypoints; explicit source, evidence and lifecycle boundaries."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from bob_workspace import CHECKS, prepare_bundle, workspace, export_bundle, import_bundle_receipt
from bob_maintenance import observe, plan
from mcp_testkit import MCPError


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="action",required=True)
    p=subs.add_parser("prepare-bundle")
    p.add_argument("--bundle",type=Path,required=True)
    p.add_argument("--sha256",required=True)
    p.add_argument("--destination",type=Path,required=True)
    p.add_argument("--commit",required=True)
    p=subs.add_parser("bundle-export")
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--commit",required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    p=subs.add_parser("bundle-import")
    p.add_argument("--receipt",type=Path,required=True)
    p.add_argument("--receipt-sha256",required=True)
    p.add_argument("--bundle",type=Path,required=True)
    p.add_argument("--commit",required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    for action in ("candidate-export","candidate-import"):
        p=subs.add_parser(action)
        p.add_argument("--root",type=Path,required=True)
        p.add_argument("--commit",required=True)
        p.add_argument("--receipt",type=Path,required=True)
        p.add_argument("--receipt-sha256",required=True)
        p.add_argument("--output-dir",type=Path,required=True)
        if action=="candidate-import":
            p.add_argument("--binary",type=Path,required=True)
    for action in ("workspace","maintenance-observe","maintenance-plan"):
        p=subs.add_parser(action)
        p.add_argument("--root",type=Path,required=True)
        p.add_argument("--commit",required=True)
        p.add_argument("--output-dir",type=Path,required=True)
        if action=="workspace":
            p.add_argument("--check",action="append",choices=tuple(CHECKS),default=[])
            p.add_argument("--build",action="store_true")
        else:
            p.add_argument("--project",required=True)
            if action=="maintenance-observe":
                p.add_argument("--installed-commit",required=True)
            else:
                p.add_argument("--kind",choices=("install","upgrade","retirement","retirement-resume","project-repair","upgrade-preparation"),required=True)
                p.add_argument("--installed-commit")
                p.add_argument("--candidate",type=Path)
                p.add_argument("--sha256")
    for action in ("lifecycle-plan","lifecycle-apply","lifecycle-inspect"):
        p=subs.add_parser(action)
        p.add_argument("--output-dir",type=Path,required=True)
        if action!="lifecycle-inspect":
            p.add_argument("--root",type=Path,required=True)
            p.add_argument("--commit",required=True)
            p.add_argument("--project",required=True)
            p.add_argument("--kind",choices=("install","retirement","upgrade","project-repair","recover-issue"),required=True)
        if action=="lifecycle-plan":
            p.add_argument("--candidate",type=Path)
            p.add_argument("--sha256")
            p.add_argument("--installed-commit")
            p.add_argument("--issue",help="Exact issue ID; omit for a current Doctor lookup of --original")
            p.add_argument("--original")
        elif action=="lifecycle-apply":
            p.add_argument("--receipt-sha256",required=True)
            p.add_argument("--approve-local",action="store_true")
            p.add_argument("--reviewer")
            p.add_argument("--recovery-key")
    p=subs.add_parser("recovery-observe")
    p.add_argument("--review-dir",type=Path,required=True)
    p.add_argument("--receipt-sha256",required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--url",default="http://127.0.0.1:18650/mcp")
    auth=p.add_mutually_exclusive_group(required=True)
    auth.add_argument("--token-env")
    auth.add_argument("--token-file",type=Path)
    for action in ("unknown-lab-enroll-plan","unknown-lab-apply","unknown-lab-create",
                   "unknown-lab-inject-plan","unknown-lab-recover-plan","unknown-lab-recover-apply","unknown-lab-new-work"):
        p=subs.add_parser(action)
        if action=="unknown-lab-enroll-plan":
            p.add_argument("--root",type=Path,required=True)
            p.add_argument("--commit",required=True)
            p.add_argument("--project",required=True)
            p.add_argument("--actor",required=True)
        else:
            p.add_argument("--receipt-dir",type=Path,required=True)
            p.add_argument("--receipt-sha256",required=True)
        if action not in ("unknown-lab-apply","unknown-lab-recover-apply"):
            p.add_argument("--output-dir",type=Path,required=True)
        else:
            p.add_argument("--approve-local",action="store_true")
        if action=="unknown-lab-recover-apply":
            p.add_argument("--reviewer",required=True)
            p.add_argument("--injection-dir",type=Path,required=True)
            p.add_argument("--injection-sha256",required=True)
        if action=="unknown-lab-inject-plan":
            p.add_argument("--power-action",choices=("box_start","box_stop","box_restart"),required=True)
            p.add_argument("--reason",required=True)
        if action=="unknown-lab-create":
            p.add_argument("--slot",choices=("a","b","c"),required=True)
        if action=="unknown-lab-new-work":
            p.add_argument("--recovery-dir",type=Path,required=True)
            p.add_argument("--recovery-sha256",required=True)
        if action in ("unknown-lab-create","unknown-lab-new-work"):
            p.add_argument("--url",default="http://127.0.0.1:18650/mcp")
            auth=p.add_mutually_exclusive_group(required=True)
            auth.add_argument("--token-env")
            auth.add_argument("--token-file",type=Path)
            p.add_argument("--allow-mutations",action="store_true")
            p.add_argument("--ack-disposable",action="store_true")
    p=subs.add_parser("maintenance-triage")
    p.add_argument("--observation",type=Path,required=True)
    p.add_argument("--installed-root",type=Path,required=True)
    p.add_argument("--installed-commit",required=True)
    p.add_argument("--candidate-root",type=Path,required=True)
    p.add_argument("--candidate-commit",required=True)
    p.add_argument("--plan-dir",type=Path,action="append",default=[])
    p=subs.add_parser("maintenance-preflight")
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--commit",required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--project",required=True)
    p.add_argument("--build-receipt",type=Path,required=True)
    p.add_argument("--kind",choices=("install","upgrade","upgrade-preparation"),required=True)
    p.add_argument("--installed-root",type=Path)
    p.add_argument("--installed-commit")
    for action in ("fixture-create","fixture-handoff"):
        p=subs.add_parser(action,help="create and retain, or record already-created disposable Boxes")
        if action=="fixture-create":
            p.add_argument("--args-file",type=Path,action="append",required=True)
            p.add_argument("--allow-mutations",action="store_true",required=True)
        else:
            p.add_argument("--original",action="append",required=True)
        p.add_argument("--project",required=True)
        p.add_argument("--commit",required=True)
        p.add_argument("--output-dir",type=Path,required=True)
        p.add_argument("--url",default="http://127.0.0.1:18650/mcp")
        auth=p.add_mutually_exclusive_group(required=True)
        auth.add_argument("--token-env")
        auth.add_argument("--token-file",type=Path)
        p.add_argument("--ack-disposable",action="store_true",required=True)
    p=subs.add_parser("fixture-acceptance",help="run selected portable acceptance using custom disposable fixtures")
    fixtures=p.add_mutually_exclusive_group(required=True)
    fixtures.add_argument("--args-file",type=Path,action="append")
    fixtures.add_argument("--fixture-handoff",type=Path)
    p.add_argument("--case",action="append",default=[])
    p.add_argument("--tag",action="append",default=[])
    p.add_argument("--endpoint-matrix",action="store_true")
    p.add_argument('--revoke-forward',action='append',default=[])
    p.add_argument("--commit",required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--url",default="http://127.0.0.1:18650/mcp")
    auth=p.add_mutually_exclusive_group(required=True)
    auth.add_argument("--token-env")
    auth.add_argument("--token-file",type=Path)
    p.add_argument("--ack-disposable",action="store_true",required=True)
    subs.add_parser("pipeline-catalog")
    p=subs.add_parser("pipeline-plan")
    p.add_argument("manifest",type=Path)
    for action in ("pipeline-run","pipeline-resume"):
        p=subs.add_parser(action)
        p.add_argument("manifest",type=Path)
        p.add_argument("--plan-sha256",required=True)
        p.add_argument("--output-dir",type=Path,required=True)
        p.add_argument("--stop-after")
        p.add_argument("--url",default="http://127.0.0.1:18650/mcp")
        auth=p.add_mutually_exclusive_group()
        auth.add_argument("--token-env")
        auth.add_argument("--token-file",type=Path)
        p.add_argument("--allow-mutations",action="store_true")
        p.add_argument("--ack-disposable",action="store_true")
    p=subs.add_parser("pipeline-inspect")
    p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--plan-sha256",required=True)
    a=parser.parse_args(argv)
    try:
        if a.action=="fixture-acceptance":
            # Delegate the complete workflow; no second authentication or runner.
            from mcp_acceptance import main as acceptance_main
            argv=["--affected","--ack-disposable","--expected-head",a.commit,
                  "--output-dir",str(a.output_dir),"--url",a.url]
            for name in a.case:
                argv.extend(["--case",name])
            for tag in a.tag:
                argv.extend(["--tag",tag])
            if a.endpoint_matrix:
                argv.append("--endpoint-matrix")
            for fid in a.revoke_forward:
                argv.extend(['--revoke-forward',fid])
            if a.fixture_handoff:
                argv.extend(["--fixture-handoff",str(a.fixture_handoff)])
            else:
                for path in a.args_file:
                    argv.extend(["--fixture-request",str(path)])
            argv.extend(["--token-file",str(a.token_file)] if a.token_file else ["--token-env",a.token_env])
            return acceptance_main(argv)
        if a.action in ("fixture-create","fixture-handoff"):
            from bob_fixture_handoff import create_handoff, provision_fixtures, fixture_create_case
            from mcp_suite import read_json
            from mcp_testkit import LoopbackMCP, token_from_env, token_from_file
            creating=a.action=="fixture-create"
            if creating:
                if not 1<=len(a.args_file)<=2 or any(p.stat().st_size>65536 for p in a.args_file):
                    raise ValueError("one or two bounded fixture arguments required")
                requests=[read_json(p) for p in a.args_file]
                fixture_create_case(requests)
            token=token_from_file(a.token_file) if a.token_file else token_from_env(a.token_env)
            with LoopbackMCP(a.url,token=token,timeout=60,allow_mutations=creating) as client:
                if creating:
                    result=provision_fixtures(client,requests,project=a.project,commit=a.commit,
                                              output_dir=a.output_dir,disposable=a.ack_disposable)
                else:
                    result=create_handoff(client,a.original,project=a.project,commit=a.commit,output_dir=a.output_dir)
            print(json.dumps(result,indent=2,sort_keys=True))
            return 0 if not creating or result["verdict"]=="PASS" else 1
        elif a.action.startswith("pipeline-"):
            from bob_pipeline import catalog,compile_pipeline,read_manifest,run_pipeline,inspect_pipeline
            if a.action=="pipeline-catalog":
                result=catalog()
            elif a.action=="pipeline-inspect":
                result=inspect_pipeline(a.output_dir,a.plan_sha256)
            else:
                manifest=read_manifest(a.manifest)
                compiled,_=compile_pipeline(manifest)
                if a.action=="pipeline-plan":
                    result=compiled
                else:
                    if compiled["plan_sha256"]!=a.plan_sha256:
                        raise ValueError("pipeline plan changed")
                    if compiled["requires_mcp"]:
                        mutation=compiled.get("requires_mcp_mutations",compiled["requires_mcp"])
                        if not (a.token_env or a.token_file) or (a.allow_mutations!=mutation or a.ack_disposable!=mutation):
                            raise ValueError("explicit authorized client and matching authority required")
                        from mcp_testkit import LoopbackMCP, token_from_env, token_from_file
                        token=token_from_file(a.token_file) if a.token_file else token_from_env(a.token_env)
                        with LoopbackMCP(a.url,token=token,timeout=60,allow_mutations=mutation) as client:
                            result=run_pipeline(manifest,a.plan_sha256,a.output_dir,client=client,disposable=mutation,
                                                stop_after=a.stop_after,resume=a.action=="pipeline-resume")
                    else:
                        if a.allow_mutations or a.ack_disposable or a.token_env or a.token_file:
                            raise ValueError("unexpected MCP authority")
                        result=run_pipeline(manifest,a.plan_sha256,a.output_dir,
                                            stop_after=a.stop_after,resume=a.action=="pipeline-resume")
            print(json.dumps(result,indent=2,sort_keys=True))
            return 0 if result.get("verdict","PASS") in ("PASS","RECORDED_COMPLETE","PAUSED") else 1
        elif a.action=="recovery-observe":
            from bob_recovery_observe import observe_recovery
            from mcp_testkit import LoopbackMCP, token_from_env, token_from_file
            token=token_from_file(a.token_file) if a.token_file else token_from_env(a.token_env)
            with LoopbackMCP(a.url,token=token,timeout=60,allow_mutations=False) as client:
                result=observe_recovery(a.review_dir,a.receipt_sha256,a.output_dir,client=client)
            print(json.dumps(result,indent=2,sort_keys=True))
            return 0 if result["verdict"]=="INDEPENDENT_DURABLE_RECOVERY_VERIFIED" else 1
        elif a.action.startswith("unknown-lab-"):
            from bob_unknown_lab import enroll_plan,apply_plan,fixture_create,injection_plan,recover_plan,recover_apply,new_work
            if a.action=="unknown-lab-enroll-plan":
                result=enroll_plan(a.root,a.commit,a.project,a.actor,a.output_dir)
            elif a.action=="unknown-lab-apply":
                result=apply_plan(a.receipt_dir,a.receipt_sha256,approve_local=a.approve_local)
            elif a.action=="unknown-lab-inject-plan":
                result=injection_plan(a.receipt_dir,a.receipt_sha256,a.power_action,a.reason,a.output_dir)
            elif a.action=="unknown-lab-recover-plan":
                result=recover_plan(a.receipt_dir,a.receipt_sha256,a.output_dir)
            elif a.action=="unknown-lab-recover-apply":
                result=recover_apply(a.receipt_dir,a.receipt_sha256,a.injection_dir,a.injection_sha256,reviewer=a.reviewer,approve_local=a.approve_local)
            else:
                if not (a.allow_mutations and a.ack_disposable):
                    raise ValueError("explicit disposable mutation authority required")
                from mcp_testkit import LoopbackMCP,token_from_env,token_from_file
                token=token_from_file(a.token_file) if a.token_file else token_from_env(a.token_env)
                with LoopbackMCP(a.url,token=token,timeout=60,allow_mutations=True) as client:
                    if a.action=="unknown-lab-create":
                        result=fixture_create(a.receipt_dir,a.receipt_sha256,a.slot,a.output_dir,client=client,disposable=True)
                    else:
                        result=new_work(a.receipt_dir,a.receipt_sha256,a.recovery_dir,a.recovery_sha256,a.output_dir,client=client,disposable=True)
            print(json.dumps(result,indent=2,sort_keys=True))
            return 0 if result["verdict"] in ("PLAN_READY_FOR_EXPLICIT_REVIEW","DURABLE_LAB_RESULT_RECORDED",
                                               "FIXTURE_CREATED","FIXTURE_NEW_WORK_VERIFIED","DURABLE_REVIEW_VERIFIED") else 1
        elif a.action.startswith("lifecycle-"):
            from bob_lifecycle import review,apply,inspect
            if a.action=="lifecycle-plan":
                result=review(a.root,a.commit,a.output_dir,action=a.kind,project=a.project,
                              candidate=a.candidate,candidate_sha=a.sha256,installed_commit=a.installed_commit,
                              issue=a.issue,original=a.original)
            elif a.action=="lifecycle-apply":
                result=apply(a.root,a.commit,a.output_dir,receipt_sha=a.receipt_sha256,
                             action=a.kind,project=a.project,approve_local=a.approve_local,
                             reviewer=a.reviewer,recovery_key=a.recovery_key)
            else:
                result=inspect(a.output_dir)
            print(json.dumps(result,indent=2,sort_keys=True))
            return 0 if result["verdict"] in ("PASS","PLAN_READY_FOR_EXPLICIT_REVIEW","NOT_DISPATCHED","NO_CHANGE_REQUIRED","DURABLE_REVIEW_VERIFIED") else 1
        elif a.action=="prepare-bundle":
            result={"scope":"LOCAL_SOURCE_PREPARATION","verdict":"PREPARED",
                    "source":prepare_bundle(a.bundle,a.sha256,a.destination,a.commit)}
        elif a.action=="bundle-export":
            result=export_bundle(a.root,a.commit,a.output_dir)
        elif a.action=="bundle-import":
            result=import_bundle_receipt(a.receipt,a.receipt_sha256,a.bundle,a.output_dir,a.commit)
        elif a.action=="candidate-export":
            from bob_candidate import export_candidate
            result=export_candidate(a.root,a.commit,a.receipt,a.receipt_sha256,a.output_dir)
        elif a.action=="candidate-import":
            from bob_candidate import import_candidate
            result=import_candidate(a.root,a.commit,a.receipt,a.receipt_sha256,a.binary,a.output_dir)
        elif a.action=="workspace":
            result=workspace(a.root,a.commit,a.output_dir,checks=a.check,build=a.build)
        elif a.action=="maintenance-preflight":
            from bob_preflight import preflight
            result=preflight(a.root,a.commit,a.output_dir,project=a.project,
                build_receipt=a.build_receipt,action=a.kind,installed_root=a.installed_root,
                installed_commit=a.installed_commit)
        elif a.action=="maintenance-triage":
            from bob_triage import triage
            result=triage(a.observation,a.installed_root,a.installed_commit,
                          a.candidate_root,a.candidate_commit,a.plan_dir)
        elif a.action=="maintenance-observe":
            result=observe(a.root,a.commit,a.output_dir,project=a.project,installed_commit=a.installed_commit)
        else:
            result=plan(a.root,a.commit,a.output_dir,project=a.project,action=a.kind,
                        candidate=a.candidate,digest=a.sha256,installed_commit=a.installed_commit)
        print(json.dumps(result,indent=2,sort_keys=True))
        return 0 if result["verdict"] in ("PREPARED","PASS","OBSERVED","PLAN_RETURNED_REVIEW_REQUIRED","RECORDED_EVIDENCE_ONLY") else 1
    except (MCPError,ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
        print("BOB_LOCAL_REVIEW_REQUIRED: inspect original private evidence; no automatic replay",file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
