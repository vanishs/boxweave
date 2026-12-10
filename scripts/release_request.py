"""Owner-authenticated, exact-source request bridge; never a release writer.

Only a newly created comment in the dedicated issue can dispatch the existing
protected Unified workflow. No release App credential or PAT, no arbitrary
ref/workflow/input, no automatic retries of a dispatch with an uncertain reply.
"""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

from release_repository import PRODUCTION
from release_version_plan import SHA
from release_plan import load_json, read_response
from ci_read_metrics import GLOBAL, opened

ISSUE=231
ISSUE_ID=6804429762
OWNER_ID=4744312
OWNER="vanishs"
WORKFLOW="v1-release-orchestration.yml"
BRIDGE="v1-release-request.yml"
PREFIX="/boxweave-release "
ACTIVE=("queued","in_progress","waiting","requested","pending")



class RequestBlocked(ValueError):
    """Static local diagnostic, never a remote response body."""


def require(condition,message):
    if not condition:
        raise RequestBlocked(message)

def positive(n):
    return type(n) is int and n>0


def owner(user):
    return isinstance(user,dict) and user.get("id")==OWNER_ID and user.get("login")==OWNER and user.get("type")=="User"


def command(body):
    require(isinstance(body,str) and len(body)<=250,"invalid request command")
    match=re.fullmatch(r"/boxweave-release (rc|stable|diagnose|resume|resume-publication) ([0-9a-f]{40})(?: (rc|stable) ([0-9a-f]{64})| ([0-9a-f]{64}))?",body)
    require(match is not None,"invalid request command")
    action,source,channel,intent,diagnose=match.groups()
    if action in ("rc","stable"):
        require(channel is None and diagnose is None,"unexpected request arguments")
        inputs={"channel":action}
    elif action=="diagnose":
        require(channel is None and diagnose is not None,"diagnosis needs original intent")
        inputs={"diagnose_intent":diagnose}
    else:
        require(channel is not None and intent is not None and diagnose is None,"resume needs original channel and intent")
        inputs={"channel":channel,action.replace("-","_"):intent}
    return source,inputs


def validate_event(env,event):
    source=env.get("GITHUB_SHA","")
    require(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_EVENT_NAME")=="issue_comment"
            and env.get("GITHUB_REPOSITORY")==PRODUCTION.name and env.get("GITHUB_REPOSITORY_ID")==str(PRODUCTION.id)
            and env.get("GITHUB_REF")=="refs/heads/v1" and env.get("GITHUB_REF_PROTECTED")=="true"
            and env.get("GITHUB_WORKFLOW_REF")==PRODUCTION.name+"/.github/workflows/"+BRIDGE+"@refs/heads/v1"
            and env.get("GITHUB_WORKFLOW_SHA")==source and SHA.fullmatch(source)
            and env.get("GITHUB_RUN_ATTEMPT")=="1" and re.fullmatch(r"[1-9][0-9]*",env.get("GITHUB_RUN_ID",""))
            and env.get("GITHUB_ACTOR")==OWNER and env.get("GITHUB_ACTOR_ID")==str(OWNER_ID),
            "request requires first protected owner-triggered v1 invocation")
    repo=event.get("repository",{})
    PRODUCTION.verify(repo)
    require(repo.get("default_branch")=="v1" and owner(repo.get("owner")),"repository owner/default branch changed")
    issue=event.get("issue",{})
    require(issue.get("number")==ISSUE and issue.get("id")==ISSUE_ID and issue.get("state")=="open"
            and "pull_request" not in issue and owner(issue.get("user")),"wrong or closed release request issue")
    comment=event.get("comment",{})
    require(event.get("action")=="created" and owner(event.get("sender")) and owner(comment.get("user"))
            and comment.get("author_association")=="OWNER" and positive(comment.get("id"))
            and isinstance(comment.get("created_at"),str)
            and comment.get("created_at")==comment.get("updated_at"),
            "request must be a newly created unedited owner comment")
    expected,inputs=command(comment.get("body"))
    require(expected==source,"request source differs from protected invocation")
    if "diagnose_intent" not in inputs:
        require(env.get("BOXWEAVE_RELEASE_ROUTE")=="unified","release route paused")
    return comment,{"ref":"v1","inputs":{**inputs,"request_source":source,"request_comment_id":str(comment["id"])}}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("unexpected GitHub API redirect")


class API:
    def __init__(self,token,*,metrics=None):
        require(isinstance(token,str) and token and not any(c.isspace() for c in token),"missing scoped Actions token")
        self.token=token
        self.metrics=GLOBAL if metrics is None else metrics
        self.opener=urllib.request.build_opener(NoRedirect)

    def request(self,path,data=None):
        # The only write endpoint is this fixed workflow dispatch.
        require(data is None or path=="actions/workflows/"+WORKFLOW+"/dispatches","unsupported bridge write")
        request=urllib.request.Request(PRODUCTION.api+path if path else PRODUCTION.api.rstrip("/"),
            data=None if data is None else json.dumps(data,separators=(",",":")).encode(),
            headers={"Authorization":"Bearer "+self.token,"Accept":"application/vnd.github+json",
                     "X-GitHub-Api-Version":"2026-03-10","Content-Type":"application/json",
                     "User-Agent":"boxweave-release-request"})
        auth="authenticated"
        limit=1024*1024
        if data is None:
            category="request-metadata"
            def open_read():
                response=opened(self.opener,request,self.metrics,category,auth,timeout=30)
                if response.status!=200:
                    # Close a non-successful read; do not accept partial data.
                    with response:
                        raise RequestBlocked("request API read unavailable")
                return response
            with self.metrics.logical(category,auth):
                raw=read_response(open_read,limit,"release request metadata",
                                  metrics=self.metrics,category=category,auth=auth)
            return 200,load_json(raw)
        # A dispatch is an effect, never part of the read retry helper.
        category="request-effect"
        with self.metrics.logical(category,auth):
            with opened(self.opener,request,self.metrics,category,auth,timeout=30) as response:
                raw=response.read(limit+1)
                require(len(raw)<=limit,"request API response exceeds bound")
                return response.status,load_json(raw) if raw else None

    def get(self,path):
        status,value=self.request(path)
        require(status==200 and isinstance(value,dict),"request API read unavailable")
        return value

    def dispatch(self,payload):
        try:
            status,value=self.request("actions/workflows/"+WORKFLOW+"/dispatches",payload)
        except (ValueError,OSError,RuntimeError,http.client.IncompleteRead,http.client.RemoteDisconnected):
            # The POST may have reached GitHub. Never automatically repeat it.
            raise ValueError("DISPATCH_UNCERTAIN: inspect original request run and downstream Actions; do not replay") from None
        if status==204 and value is None:
            return {"status":"DISPATCH_ACCEPTED_NO_RUN_ID"}
        require(status==200 and isinstance(value,dict) and positive(value.get("workflow_run_id")),
                "DISPATCH_UNCERTAIN: missing original downstream receipt; do not replay")
        rid=value["workflow_run_id"]
        require(value.get("html_url")=="https://github.com/"+PRODUCTION.name+"/actions/runs/"+str(rid)
                and value.get("run_url")==PRODUCTION.api+"actions/runs/"+str(rid),
                "DISPATCH_UNCERTAIN: downstream receipt identity mismatch; do not replay")
        return {"status":"DISPATCH_ACCEPTED","run_id":rid,"url":value["html_url"]}


def verify_live(api,env,event,comment,payload):
    # Observe the authoritative comment, issue and protected v1 before effect.
    live=api.get("issues/comments/"+str(comment["id"]))
    require(all(live.get(k)==comment.get(k) for k in ("id","body","created_at","updated_at","author_association"))
            and owner(live.get("user"))
            and live.get("issue_url")==PRODUCTION.api+"issues/"+str(ISSUE),"original request changed")
    issue=api.get("issues/"+str(ISSUE))
    require(issue.get("id")==ISSUE_ID and issue.get("number")==ISSUE and issue.get("state")=="open"
            and "pull_request" not in issue and owner(issue.get("user")),"release request issue changed")
    repo=api.get("")
    PRODUCTION.verify(repo)
    require(repo.get("default_branch")=="v1" and owner(repo.get("owner")),"repository identity changed")
    # Prevent repeat delivery of the same comment (including a lost POST reply).
    since=urllib.parse.urlencode({"event":"issue_comment","created":">="+comment["created_at"],"per_page":100})
    inventory=api.get("actions/workflows/"+BRIDGE+"/runs?"+since)
    rows=inventory.get("workflow_runs")
    require(isinstance(rows,list) and inventory.get("total_count")==len(rows) and len(rows)<=100,
            "request run history incomplete")
    matches=[x for x in rows if x.get("display_title")=="Release request #"+str(comment["id"])]
    current=int(env["GITHUB_RUN_ID"])
    require(any(x.get("id")==current for x in matches)
            and all(positive(x.get("id")) and x["id"]>=current for x in matches),
            "request already observed or duplicate invocation; do not replay")
    # Avoid starting another heavyweight CD while any existing request runs.
    for status in ACTIVE:
        active=api.get("actions/workflows/"+WORKFLOW+"/runs?status="+status+"&per_page=1")
        require(active.get("total_count")==0 and active.get("workflow_runs")==[],
                "Unified workflow already active; inspect original run")
    branch=api.get("branches/v1")
    require(branch.get("protected") is True and branch.get("commit",{}).get("sha")==payload["inputs"]["request_source"],
            "protected v1 advanced; request a new exact source")


def dispatch(api,env,event):
    comment,payload=validate_event(env,event)
    verify_live(api,env,event,comment,payload)
    result=api.dispatch(payload)
    return {**result,"comment_id":comment["id"],"source":payload["inputs"]["request_source"]}


def main():
    env=os.environ
    event=load_json(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    result=dispatch(API(env["GH_TOKEN"]),env,event)
    line=json.dumps(result,sort_keys=True)
    print("RELEASE_REQUEST_RECEIPT",line)
    if env.get("GITHUB_STEP_SUMMARY"):
        with Path(env["GITHUB_STEP_SUMMARY"]).open("a") as out:
            out.write("## Unified dispatch receipt\n\n"+line+"\n\nDispatch is not release success.\n")


if __name__=="__main__":
    import atexit
    atexit.register(GLOBAL.emit)
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError) as exc:
        # The controlled error message may report a known refusal/uncertainty;
        # never print arbitrary remote response bodies or credentials.
        msg=str(exc)
        if msg.startswith("DISPATCH_UNCERTAIN"):
            raise SystemExit(msg) from None
        if isinstance(exc,RequestBlocked):
            raise SystemExit("RELEASE_REQUEST_BLOCKED: "+msg) from None
        raise SystemExit("RELEASE_REQUEST_BLOCKED: "+type(exc).__name__) from None
