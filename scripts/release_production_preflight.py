"""Production App credential preflight, without release or ref mutations."""
import hashlib
import json
import os

from release_intent_http import Transport
from release_intent_github import GithubIntentAPI
from release_intent_remote_store import RemoteStore
from release_repository import PRODUCTION
import release_version_plan as policy

STAGES = ("preparation", "publication", "closeout")
INITIAL = b'{"format":1,"intents":{}}\n'
INITIAL_SHA = hashlib.sha1(b"blob " + str(len(INITIAL)).encode() + b"\0" + INITIAL).hexdigest()


def inspect(env, transport):
    stage = env.get("PREFLIGHT_STAGE")
    policy.require(stage in STAGES, "invalid preflight stage")
    policy.require(env.get("GITHUB_REPOSITORY") == PRODUCTION.name
                   and env.get("GITHUB_REF") == "refs/heads/v1"
                   and env.get("GITHUB_REF_PROTECTED") == "true"
                   and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch",
                   "preflight requires protected production v1 dispatch")
    policy.require(env.get("BOXWEAVE_RELEASE_ROUTE") in ("", "paused")
                   and all(env.get("BOXWEAVE_RELEASE_" + x.upper() + "_ENABLED") == "false"
                           for x in STAGES), "preflight requires disabled writer stages")
    api = GithubIntentAPI(transport)
    head = api.protected_head()
    policy.require(head == env.get("GITHUB_SHA"), "preflight source changed")
    # First confirm the exact repository scope, then the journal and the
    # existing content-addressed object. The only POST reuses that object.
    transport.verify_installation_scope()
    store = RemoteStore(transport)
    journal_head, journal = store.read()
    blob = transport.get("git/blobs/" + INITIAL_SHA)
    policy.require(blob.get("sha") == INITIAL_SHA and blob.get("size") == len(INITIAL),
                   "existing initial journal blob unavailable")
    transport.require_write_access()
    if stage != "publication":
        policy.require(isinstance(transport.get("pulls"), list), "PR read unavailable")
        api.check_runs(head)
    after, data = store.read()
    policy.require(after == journal_head and data == journal
                   and api.protected_head() == head, "preflight observed concurrent changes")
    return {"stage": stage, "repository": PRODUCTION.plan_identity(),
            "protected_head": head, "journal_head": journal_head,
            "intent_count": len(journal["intents"]),
            "existing_blob_contents_write": "PASS",
            "pr_checks_read": "NOT_REQUESTED" if stage == "publication" else "PASS",
            "pr_write": "REQUESTED_TOKEN_PERMISSION_NOT_EXERCISED" if stage != "publication" else "NOT_REQUESTED",
            "ref_mutations": 0, "publication": "NOT_RUN"}


def main():
    env = os.environ
    result = inspect(env, Transport(env["GH_TOKEN"], installation=True))
    print("PRODUCTION_APP_PREFLIGHT_PASS " + json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        raise SystemExit("PRODUCTION_APP_PREFLIGHT_BLOCKED: " + type(exc).__name__) from None
