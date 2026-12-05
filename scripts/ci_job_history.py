"""Resolve GitHub partial-rerun job aliases to their original executions.

GitHub can create a new job ID/attempt for an unchanged completed job, while
retaining its previous execution and step timestamps. An alias is not a new
execution, and must never confer a new native artifact identity.
"""
from datetime import datetime


def positive(value):
    return type(value) is int and value > 0


def stamp(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("invalid job history timestamp")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("job history timestamp requires offset")
    return result


# Identity, outcome and complete execution/step observations must agree.
# New record ID, attempt, created_at and record URLs are deliberately excluded.
EXECUTION = ("run_id", "head_sha", "name", "status", "conclusion",
             "started_at", "completed_at", "steps", "runner_id",
             "runner_name", "runner_group_id", "runner_group_name", "labels")


def execution_signature(row):
    # Actual hosted copy rows change the GitHub Actions default group ID
    # from 0 to null; all other runner identity and steps still agree.
    return tuple(None if field=="runner_group_id" and row.get("runner_group_name")=="GitHub Actions"
                 and row.get(field) in (0,None) else row.get(field) for field in EXECUTION)


def original_jobs(rows):
    """Return actual rows and explicit copy->original locators.

    The API supplies the complete original-attempt census. Only a later
    completed record created after its entire execution and exactly matching
    the latest actual prior execution can be classified as retained. A changed
    or unbound copy fails closed. Missing timing is not evidence of retention.
    """
    seen_ids=set()
    seen_attempts=set()
    for row in rows:
        if (not isinstance(row, dict) or not positive(row.get("id"))
                or not positive(row.get("run_id")) or not positive(row.get("run_attempt"))
                or not isinstance(row.get("name"),str)):
            raise ValueError("invalid job history identity")
        key=(row["run_id"],row["name"],row["run_attempt"])
        if row["id"] in seen_ids or key in seen_attempts:
            raise ValueError("invalid DAG producer attempt: duplicate job history")
        seen_ids.add(row["id"])
        seen_attempts.add(key)
    actual=[]
    aliases=[]
    latest={}
    for row in sorted(rows,key=lambda x:x["run_attempt"]):
        key=(row["run_id"],row["name"])
        created,start,end=map(stamp,(row.get("created_at"),row.get("started_at"),row.get("completed_at")))
        prior=latest.get(key)
        # GitHub skipped records have no execution and can have completed_at
        # one second before started_at. A retained skipped row can also
        # receive the new created_at as started_at. It can never prove PASS.
        skipped=row.get("status")=="completed" and row.get("conclusion")=="skipped"
        if skipped:
            if (row["run_attempt"]>1 and prior is not None
                    and prior.get("status")=="completed" and prior.get("conclusion")=="skipped"
                    and created is not None and end is not None and end<created
                    and not row.get("steps") and not prior.get("steps")
                    and row.get("runner_id") is None and prior.get("runner_id") is None
                    and execution_signature({**row,"started_at":prior.get("started_at")})==execution_signature(prior)):
                aliases.append({"job_id":row["id"],"attempt":row["run_attempt"],
                                "original_job_id":prior["id"],"original_attempt":prior["run_attempt"],
                                "name":row["name"]})
                continue
        else:
            if start is not None and end is not None and end < start:
                raise ValueError("negative original job execution interval")
            if created is not None and start is not None and start < created:
                if (row["run_attempt"]<=1 or row.get("status")!="completed"
                        or end is None or end >= created or prior is None
                        or prior["run_attempt"]>=row["run_attempt"]
                        or prior.get("status")!="completed"
                        or not isinstance(row.get("steps"),list)
                        or not row["steps"]
                        or execution_signature(row)!=execution_signature(prior)):
                    raise ValueError("unbound retained job record: "+row["name"])
                # Never reinterpret a copy as an independent artifact producer.
                aliases.append({"job_id":row["id"],"attempt":row["run_attempt"],
                                "original_job_id":prior["id"],"original_attempt":prior["run_attempt"],
                                "name":row["name"]})
                continue
        actual.append(row)
        latest[key]=row
    return actual,aliases
