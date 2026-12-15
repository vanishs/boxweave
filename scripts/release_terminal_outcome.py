"""Read-only final classification of a settled release invocation.

Job success alone is not publication evidence. The current protected journal
must agree with the exact requested route; no release effects are performed.
"""
import json
import os

import release_version_plan as policy
from release_intent_http import Transport
from release_intent_remote_store import RemoteStore
from release_diagnostics import describe
from release_status import write_summary

JOBS = ("validate-inputs", "capture", "prepare", "candidate-build",
        "candidate-package", "candidate-recover", "candidate-bind",
        "native-plan", "prepared-n2", "prepared-s25", "prepared-crosswalk", "acceptance-bind",
        "publication-review", "publish-prepared", "closeout",
        "retire-intent", "diagnose-intent")
NATIVE = {"native-plan", "prepared-n2", "prepared-s25", "prepared-crosswalk", "acceptance-bind"}
WAITING = {"PLANNED", "BRANCH_PENDING", "BRANCH_READY", "PR_PENDING",
           "PR_READY", "MERGE_PENDING"}


def identity(needs, inputs):
    outputs = needs.get("prepare", {}).get("outputs", {})
    keys = {x for x in (outputs.get("intent_id"), inputs.get("resume"),
                        inputs.get("resume_publication"), inputs.get("retire_intent"),
                        inputs.get("diagnose_intent")) if x}
    policy.require(len(keys) <= 1 and all(policy.DIGEST.fullmatch(x) for x in keys),
                   "terminal intent identity mismatch")
    return next(iter(keys), None)


def classify(needs, inputs, controls, row, *, protected):
    """Return (status, success, reason, next action); require exact route results."""
    def result(status, ok, reason, action):
        return status, ok, reason, action

    def blocked(reason):
        return result("BLOCKED", False, reason,
                      "Inspect the original invocation and journal; resume the exact intent, not a competing release.")

    if set(needs) != set(JOBS):
        return blocked("Terminal dependency coverage is incomplete.")
    states = {name: needs[name].get("result") for name in JOBS}
    outputs = needs["prepare"].get("outputs", {})
    review = needs["publication-review"].get("outputs", {})
    expected = {"validate-inputs"}

    def matches():
        return all(states[name] == ("success" if name in expected else "skipped") for name in JOBS)

    def expect(status, reason, action, ok=True):
        if not matches():
            return blocked("Unexpected failed, cancelled or skipped job for the requested route.")
        return result(status, ok, reason, action)

    if states["validate-inputs"] != "success":
        return blocked("Release request validation did not succeed.")
    key = identity(needs, inputs)
    if key and (row is None or row["intent_id"] != key or (not inputs.get("diagnose_intent") and row["plan"]["channel"] != inputs["channel"])):
        return blocked("Original journal identity or channel is not established.")
    if not protected:
        return blocked("Terminal readback is outside the protected dispatch.")
    if inputs.get("diagnose_intent"):
        expected.add("diagnose-intent")
        return expect("DIAGNOSED", "Read-only original intent diagnostics completed.",
                      "Follow the original intent diagnostic guidance.")
    if inputs.get("retire_intent"):
        expected.add("retire-intent")
        if not row or row["state"] != "RETIRED":
            return blocked("Original retirement is not recorded.")
        return expect("RETIRED", "Original intent retirement is recorded; no publication requested.",
                      "Do not reuse the retired intent.")
    if inputs.get("review_capture_only"):
        expected.add("capture")
        return expect("CAPTURE_ONLY", "Read-only capture completed; no publication requested.",
                      "Review the capture before requesting a release.")
    resume_pub = bool(inputs.get("resume_publication"))
    route, preparation, publication, closeout = controls
    if not resume_pub:
        expected.add("capture")
    if route != "unified" or (not preparation and not resume_pub):
        return expect("CONFIGURED_PAUSE", "Release preparation route is disabled.",
                      "Review release configuration before a fresh request or exact resume.")
    if not resume_pub:
        expected.add("prepare")
        if states["prepare"] != "success":
            return blocked("Protected preparation failed or did not run.")
        state = outputs.get("state")
        if not row:
            return blocked("Prepared intent readback is missing.")
        if state == "NO_RELEASE":
            if row["state"] != "NO_RELEASE":
                return blocked("No-release decision differs from the journal.")
            return expect("NO_RELEASE", "No release was planned or published.", "No further release action.")
        if state in WAITING:
            if row["state"] != state:
                return blocked("Preparation handoff differs from the journal.")
            return expect("PREPARATION_PENDING", "Preparation budget ended before source readiness.",
                          "Resume the original intent after its checks settle.", ok=False)
        if state != "SOURCE_READY":
            return blocked("Preparation did not establish an admissible source.")
        from release_build_claim import validate
        from release_plan import load_json
        claim = validate(load_json(outputs.get("claim", "")))
        if claim != row.get("candidate_build") or claim["intent_id"] != key:
            return blocked("Prepared claim differs from the original journal.")
        if outputs.get("build_new") == "true":
            expected.update(("candidate-build", "candidate-package"))
        elif outputs.get("build_new") != "false":
            return blocked("Missing original build route.")
        expected.update(("candidate-recover", "candidate-bind"))
        seal = needs["candidate-recover"].get("outputs", {}).get("seal_sha256")
        if not seal or seal != row.get("candidate_seal_sha256"):
            return blocked("Exact candidate seal binding is not established.")
        if claim["format"] != 2:
            expected.update(("native-plan","prepared-crosswalk","acceptance-bind"))
            selected = needs["native-plan"].get("outputs", {})
            for job,flag in (("prepared-n2","n2_needed"),("prepared-s25","s25_needed")):
                if selected.get(flag) == "true":
                    expected.add(job)
                elif selected.get(flag) != "false":
                    return blocked("Native lane selection is missing.")
            from release_acceptance_reference import current_reference
            ref=current_reference(row)
            if not ref or needs["acceptance-bind"].get("outputs",{}).get("report_sha256") != ref["report_sha256"]:
                return blocked("Exact native acceptance reference is not established.")
        if outputs.get("lightweight_rc") != ("true" if claim["format"] == 2 else "false"):
            return blocked("Candidate distribution scope differs from the original claim.")
    if not publication:
        return expect("CONFIGURED_PAUSE", "Publication is disabled; no new publication requested by the configured route.",
                      "Enable publication only after reviewing the original intent; resume rather than rebuild.")
    expected.add("publication-review")
    if not row or row["state"] != "PUBLISHED" or not row.get("publication_receipt"):
        return blocked("The original public release readback is not recorded.")
    lightweight = row["plan"].get("version_mode") == "rc-tag-only-v1"
    if review.get("lightweight_rc") != ("true" if lightweight else "false"):
        return blocked("Review distribution scope differs from the journal.")
    # recorded_resume is a distinct read-only review result: it supplies no
    # publication environment. A completed historic delivery must not require
    # a new writer or a redundant metadata PR. A normal review with a
    # publication environment still requires its writer.
    recorded_only = (resume_pub and review.get("publication_environment") == ""
                     and review.get("closeout_only") in ("true", "false"))
    if not recorded_only:
        expected.add("publish-prepared")
    if lightweight:
        return expect("RC_PUBLISHED", "Exact RC distribution receipt is recorded; no Stable metadata change.",
                      "No further RC publication action.")
    if closeout and (not recorded_only or review["closeout_only"] == "true"):
        expected.add("closeout")
    if row.get("closeout", {}).get("stage") != "COMPLETE":
        # Public effects may already exist even when closeout failed or was paused.
        return result("PUBLISHED_METADATA_PENDING", False,
                      "Public release is recorded; metadata closeout is incomplete.",
                      "Use resume_publication for the original intent; do not rebuild or republish.")
    return expect("PUBLISHED_METADATA_COMPLETE", "Exact public receipt and metadata closeout are recorded.",
                  "No further publication action.")


def main():
    from release_plan import load_json
    env = os.environ
    needs = load_json(env["BW_TERMINAL_NEEDS"])
    inputs = load_json(env["BW_TERMINAL_INPUTS"])
    protected = (env.get("GITHUB_REPOSITORY") == "vanishs/boxweave"
                 and env.get("GITHUB_REF") == "refs/heads/v1"
                 and env.get("GITHUB_REF_PROTECTED") == "true"
                 and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch")
    row = None
    key = identity(needs, inputs)
    if key and protected:
        row = RemoteStore(Transport(env["GH_TOKEN"])).get(key)
    controls = (env.get("BOXWEAVE_RELEASE_ROUTE"),
                *(env.get("BOXWEAVE_RELEASE_" + name + "_ENABLED") == "true"
                  for name in ("PREPARATION", "PUBLICATION", "CLOSEOUT")))
    status, ok, reason, action = classify(needs, inputs, controls, row, protected=protected)
    info = describe(row) if row else {}
    info.update(status=status, reason=reason, next_action=action,
                scope="TERMINAL_ROUTE_AND_RECORDED_JOURNAL_NOT_FRESH_PUBLIC_VERIFICATION",
                source=info.get("prepared_source"))
    write_summary(info)
    print("RELEASE_TERMINAL_OUTCOME=" + json.dumps(info, sort_keys=True), flush=True)
    return 0 if ok else 2


if __name__ == "__main__":
    from ci_read_metrics import GLOBAL
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        from release_status import emit_failure
        raise SystemExit("TERMINAL_OUTCOME_UNAVAILABLE: " + emit_failure(exc, "terminal-outcome")) from None
    finally:
        GLOBAL.emit()
