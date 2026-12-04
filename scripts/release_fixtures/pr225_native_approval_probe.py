"""Hosted read-only approval capability probe; never a release authorization.

Run only on the designated lab's protected v1. It checks the same
repository/run, required-reviewer, immutable artifact and attestation
readers as production. A deliberately non-release fixture is bound to the
actual protected lab commit. No App token, journal or publication calls.
"""
import argparse
from pathlib import Path
import os
import subprocess

import release_native_approval as n
import release_artifact_fetch as fetch
import release_version_plan as p

SCOPE=n.LAB_PROBE_READ

def checkout(root,env,api):
    run=n.observe_run(api,env,scope=SCOPE)
    p.require(env.get("GITHUB_REPOSITORY_ID")==str(SCOPE.repository.id)
              and not env.get("GH_TOKEN") and not env.get("BOXWEAVE_RELEASE_APPROVAL_JSON"),
              "probe must use read-only lab workflow credentials")
    p.require(p.git(root,"rev-parse","HEAD").decode().strip()==run["head_sha"]
              and not p.git(root,"status","--porcelain","--untracked-files=all"),
              "lab checkout identity changed")
    observed=p.git(root,"ls-remote","https://github.com/"+SCOPE.repository.name+".git","refs/heads/v1").decode().split()
    p.require(observed==[run["head_sha"],"refs/heads/v1"],"lab protected head changed")
    return run

def fixture_packet(run,config,root,expected):
    p.require(expected in ("approve","reject-attestation"),"unknown probe expectation")
    return {"format":1,"scope":"ISOLATED_READ_ONLY_APPROVAL_PROBE_NOT_RELEASE_AUTHORIZATION",
            "repository":SCOPE.repository.plan_identity(),"run_id":run["id"],"attempt":1,
            "source":run["head_sha"],"workflow_id":run["workflow_id"],
            "tree":p.git(root,"rev-parse","HEAD^{tree}").decode().strip(),
            "expected":expected,"environment":config,"publication_authorized":False,
            "product_acceptance_verified":False}

def prepare(api,root,env,expected):
    p.require(env.get("GITHUB_JOB")=="publication-review","not probe packet job")
    run=checkout(root,env,api)
    config=n.environment(api,scope=SCOPE)
    p.require(n.history(api,run["id"],config,scope=SCOPE)==[],"prior approval exists")
    return fixture_packet(run,config,root,expected)

def verify(api,root,env,expected):
    p.require(env.get("GITHUB_JOB")=="publish-prepared","not protected probe reader")
    current=checkout(root,env,api)
    packet,archive,run=n.load_packet(api,env,scope=SCOPE)
    config=n.environment(api,scope=SCOPE)
    p.require(run==current or all(run.get(k)==current.get(k) for k in ("id","head_sha","run_attempt","workflow_id")),
              "probe run changed")
    p.require(packet==fixture_packet(run,config,root,expected),"immutable probe packet mismatch")
    # Re-read exact real review history. In the negative case we require a
    # real approved review with deliberately missing attestation, not an
    # unrelated read/API failure. GitHub's actual Reject stops the job.
    reviews=n.history(api,run["id"],config,scope=SCOPE)
    p.require(len(reviews)==1 and reviews[0].get("state")=="approved","actual single approval not observed")
    if expected=="reject-attestation":
        # Establish identity first using the very same verification function,
        # except the deliberate invalid comment must cause the exact denial.
        try:
            n.reviewed_attestation(api,run,config,scope=SCOPE)
        except ValueError as exc:
            p.require(str(exc)=="explicit additional gate attestation required",
                      "wrong failure for negative attestation probe")
        else:
            raise ValueError("invalid attestation was accepted")
        status="NEGATIVE_ATTESTATION_REJECTED"
        reviewer=reviews[0].get("user",{}).get("id")
    else:
        human=n.reviewed_attestation(api,run,config,scope=SCOPE)
        p.require(n.environment(api,scope=SCOPE)==config
                  and n.reviewed_attestation(api,n.observe_run(api,env,scope=SCOPE),config,scope=SCOPE)==human,
                  "actual review changed")
        status="NATIVE_APPROVAL_READBACK_PASS"
        reviewer=human["reviewer_id"]
    return {"format":1,"status":status,"repository":SCOPE.repository.plan_identity(),
            "source":run["head_sha"],"run_id":run["id"],"attempt":1,"environment_id":config["id"],
            "reviewer_id":reviewer,"packet_sha256":p.fingerprint(packet),
            "artifact_id":archive["artifact_id"],"archive_sha256":archive["archive_sha256"],
            "publication_authorized":False,"product_acceptance_verified":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("prepare","verify"))
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--expected",choices=("approve","reject-attestation"),required=True)
    parser.add_argument("--root",type=Path,required=True)
    args=parser.parse_args()
    api=fetch.Actions(os.environ["ACTIONS_READ_TOKEN"],repository=SCOPE.repository)
    result=(prepare if args.stage=="prepare" else verify)(api,args.root,os.environ,args.expected)
    with args.output.open("xb") as out:out.write(p.json_bytes(result))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a",encoding="utf-8") as out:
            if args.stage=="prepare":
                out.write("## Isolated read-only approval probe — not a release\n\n")
                out.write("Review the fixture packet. No release, journal or product gate will be authorized.\n\n")
                if args.expected=="approve":
                    out.write("For the positive probe, approve this lab-only Environment and enter the protocol test attestation (fixture only, not real product gates):\n\n")
                    out.write(n.PREFIX+" https://github.com/"+SCOPE.repository.name+"/actions/runs/"+str(result["run_id"])+"\n\n")
                else:
                    out.write("For the negative probe, approve with a deliberately incomplete comment (e.g. Probe only). The reader must reject the attestation.\n")
            else:
                out.write("## "+result["status"]+"\n\nNo publication or product acceptance authorized.\n")
    print(result.get("status","ISOLATED_REVIEW_PACKET_READY"),p.fingerprint(result))
if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
        # Probe never logs raw response payload or credentials.
        raise SystemExit("ISOLATED_NATIVE_PROBE_BLOCKED: "+(str(exc)[:180] if isinstance(exc,ValueError) else type(exc).__name__)) from None
