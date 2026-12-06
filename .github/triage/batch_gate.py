"""A publisher-only PR failure is not a Copilot/account-wide failure."""
import os
from pathlib import Path

from receipts import original_jobs


def may_continue(assess, apply_pr, jobs):
    if assess in {"success", "skipped"} and apply_pr in {"success", "skipped"}:
        return True
    if assess not in {"success", "skipped"} or apply_pr != "failure":
        return False
    relevant = [job for job in jobs if job.get("name", "").split(" / ")[0].split(" (", 1)[0] == "apply-pr"]
    failures = [job for job in relevant if job.get("conclusion") == "failure"]
    if not failures or any(not job.get("name", "").split(" / ")[-1].startswith("ct-publish-") for job in failures):
        return False
    for job in relevant:
        tail = job.get("name", "").split(" / ")[-1]
        if job.get("status") != "completed":
            return False
        if tail.startswith("ct-assess-") and job.get("conclusion") not in {"success", "skipped"}:
            return False
        if job.get("conclusion") not in {"success", "skipped", "failure", "cancelled"}:
            return False
    return True


def main():
    allowed = may_continue(os.environ["CT_PREVIEW_RESULT"], os.environ["CT_PR_RESULT"],
                           original_jobs(int(os.environ["GITHUB_RUN_ID"])))
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"continue={'true' if allowed else 'false'}\n")
    print(f"CT_BATCH={'CONTINUE' if allowed else 'STOP'} (unknown/model failures stop scheduled inference)")


if __name__ == "__main__":
    main()
