"""Protected metadata-only closeout; no release mutation entrypoint."""
from __future__ import annotations

import os
import time

import release_closeout as closeout
import release_closeout_github as github
import release_publication_http as http
import release_version_plan as policy
from release_intent_http import Transport
from release_intent_remote_store import RemoteStore
from release_build_claim import validate
from release_plan import load_json


def context(env):
    policy.require(env.get("GITHUB_ACTIONS")=="true"
                   and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
                   and env.get("GITHUB_REPOSITORY")=="vanishs/boxweave"
                   and env.get("GITHUB_REF")=="refs/heads/v1"
                   and env.get("GITHUB_REF_PROTECTED")=="true"
                   and env.get("GITHUB_WORKFLOW_REF")=="vanishs/boxweave/.github/workflows/v1-release-orchestration.yml@refs/heads/v1"
                   and env.get("GITHUB_JOB")=="closeout"
                   and env.get("BOXWEAVE_RELEASE_CLOSEOUT_ENABLED")=="true",
                   "protected closeout environment not enabled")


def run(store,api,key,budget=900):
    row=store.get(key)
    policy.require(row is not None and row["state"]=="PUBLISHED","original published intent not established")
    if "closeout" not in row:
        row=closeout.begin(store,api,row)
    deadline=time.monotonic()+budget
    while closeout.pending(row):
        old=row["revision"]
        row=closeout.advance(store,api,row)
        if row["revision"]==old:
            if time.monotonic()>=deadline:
                break
            time.sleep(min(15,max(0,deadline-time.monotonic())))
    return row


def main():
    context(os.environ)
    key=os.environ.get("BW_PUBLICATION_RESUME") or validate(load_json(os.environ["BW_BUILD_CLAIM"]))["intent_id"]
    policy.require(policy.DIGEST.fullmatch(key),"invalid closeout identity")
    token=os.environ["GH_TOKEN"]
    transport=Transport(token)
    transport.require_write_access()
    publisher=http.Publisher(http.HTTP(token),None,None)
    row=run(RemoteStore(transport),github.CloseoutAPI(transport,publisher),key)
    if closeout.pending(row):
        raise SystemExit("PUBLISHED_METADATA_PENDING: resume original intent "+key)
    print("PUBLISHED_METADATA_COMPLETE",row["plan"]["tag"],key)


if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError) as exc:
        raise SystemExit("PUBLISHED_METADATA_NOT_CONFIRMED: "+(str(exc)[:240] if isinstance(exc,ValueError) else type(exc).__name__)) from None
