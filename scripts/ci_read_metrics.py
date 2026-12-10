"""Invocation-local, sanitized HTTP/read counters. No external telemetry.

Observe at the opener/read boundary, not guessed from a CLI command count.
Metrics are advisory and never authorize release effects.
"""
from collections import defaultdict
from contextlib import contextmanager
import argparse
import json
from pathlib import Path
import sys
import time
import urllib.error
from urllib.parse import urlsplit

CLASSES = {"authenticated", "anonymous", "signed-download"}
CATEGORIES = {"actions-metadata", "actions-archive", "release-inventory", "repository-metadata",
              "public-manifest", "preparation-metadata", "preparation-effect",
              "publication-metadata", "publication-effect", "publication-asset",
              "public-asset", "legacy-gh", "diagnostic-gh",
              "request-metadata", "request-effect"}
EVENTS = {"logical", "attempts", "redirects", "retries", "bytes_received", "backoff_ms",
          "elapsed_ms", "commands", "errors", "rate_limited", "permission_denied",
          "not_found", "server_error", "transport_error", "other_http_error"}


def numeric(value):
    return (int(value) if isinstance(value,str) and value.isascii() and value.isdecimal()
            and len(value)<=12 else None)


class Metrics:
    def __init__(self):
        self.rows = defaultdict(lambda: defaultdict(int))
        self.limits = {}

    def add(self, category, auth, event, amount=1):
        if (category not in CATEGORIES or auth not in CLASSES or event not in EVENTS
                or type(amount) is not int or amount < 0):
            raise ValueError("unsupported read metric category")
        self.rows[(category,auth)][event] += amount

    @contextmanager
    def logical(self, category, auth):
        self.add(category,auth,"logical")
        start=time.monotonic()
        try:
            yield
        finally:
            self.add(category,auth,"elapsed_ms",max(0,round((time.monotonic()-start)*1000)))

    def quota(self, category, auth, headers):
        headers=headers or {}
        safe={k:numeric(headers.get(h)) for k,h in
              (("remaining","X-RateLimit-Remaining"),("reset","X-RateLimit-Reset"),
               ("retry_after","Retry-After"))}
        if any(v is not None for v in safe.values()):
            self.limits[(category,auth)] = safe

    def failure(self, category, auth, status=None, headers=None):
        self.add(category,auth,"errors")
        self.quota(category,auth,headers)
        h=headers or {}
        if status==429 or (status==403 and ((h.get("X-RateLimit-Remaining")=="0" and numeric(h.get("X-RateLimit-Reset")) is not None)
                                           or numeric(h.get("Retry-After")) is not None)):
            kind="rate_limited"
        elif status in (401,403):
            kind="permission_denied"
        elif status==404:
            kind="not_found"
        elif status is not None and 500<=status<=599:
            kind="server_error"
        elif status is None:
            kind="transport_error"
        else:
            kind="other_http_error"
        self.add(category,auth,kind)

    def wait(self,category,auth,delay):
        self.add(category,auth,"retries")
        self.add(category,auth,"backoff_ms",round(delay*1000))

    def report(self):
        return {"format":1,"scope":"INVOCATION_LOCAL_ADVISORY",
                "rows":[{"category":category,"auth":auth,**dict(counts),
                         "quota":self.limits.get((category,auth),{}),
                         **({"http_attempts_observed":False} if category.endswith("-gh") else
                            {"http_attempts_observed":True})}
                        for (category,auth),counts in sorted(self.rows.items())]}

    def emit(self,stream=None):
        try:
            print("CI_READ_METRICS="+json.dumps(self.report(),sort_keys=True,separators=(",",":")),
                  file=stream or sys.stderr,flush=True)
        except OSError:
            pass


class Response:
    """Count actual returned body bytes; no headers, URLs or content retained."""
    def __init__(self,response,metrics,category,auth):
        self.response=response
        self.metrics,self.category,self.auth=metrics,category,auth

    @property
    def status(self):
        return self.response.status

    def __enter__(self):
        self.active=self.response.__enter__()
        return self

    def __exit__(self,*args):
        return self.response.__exit__(*args)

    def read(self,*args):
        try:
            data=self.active.read(*args)
        except Exception as exc:
            # IncompleteRead may contain a partial body. Never retain it.
            partial=getattr(exc,"partial",None)
            self.metrics.failure(self.category,self.auth)
            if isinstance(partial,bytes):
                self.metrics.add(self.category,self.auth,"bytes_received",len(partial))
            raise
        self.metrics.add(self.category,self.auth,"bytes_received",len(data))
        return data


def opened(opener,request,metrics,category,auth,*,timeout):
    metrics.add(category,auth,"attempts")
    try:
        response=opener.open(request,timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code in (301,302,303,307,308):
            metrics.add(category,auth,"redirects")
            metrics.quota(category,auth,exc.headers)
        else:
            metrics.failure(category,auth,exc.code,exc.headers)
        raise
    except (OSError,TimeoutError):
        metrics.failure(category,auth)
        raise
    metrics.quota(category,auth,getattr(response,"headers",{}))
    return Response(response,metrics,category,auth)


def request_class(request):
    # Actual request headers determine authentication; redirected signed URLs
    # are a distinct class and are never included in the report.
    if request.has_header("Authorization"):
        return "authenticated"
    if urlsplit(request.full_url).hostname=="api.github.com":
        return "anonymous"
    return "signed-download"


GLOBAL=Metrics()


def summarize(records):
    """Aggregate explicitly supplied invocation records; no authority or dedup guess."""
    totals=Metrics()
    for record in records:
        if (not isinstance(record,dict) or set(record)!={"format","scope","rows"}
                or type(record["format"]) is not int or record["format"]!=1
                or record["scope"]!="INVOCATION_LOCAL_ADVISORY"
                or not isinstance(record["rows"],list)):
            raise ValueError("invalid read metrics record")
        seen=set()
        for row in record["rows"]:
            fixed={"category","auth","quota","http_attempts_observed"}
            if not isinstance(row,dict) or not fixed<=set(row) or set(row)-fixed-EVENTS:
                raise ValueError("invalid read metric row")
            category,auth=row["category"],row["auth"]
            if category not in CATEGORIES or auth not in CLASSES or (category,auth) in seen:
                raise ValueError("unknown or duplicate read metric row")
            seen.add((category,auth))
            observed=not category.endswith("-gh")
            if row["http_attempts_observed"] is not observed or (not observed and "attempts" in row):
                raise ValueError("unobserved HTTP attempts")
            quota=row["quota"]
            if (not isinstance(quota,dict) or set(quota)-{"remaining","reset","retry_after"}
                    or any(v is not None and (type(v) is not int or not 0<=v<10**12) for v in quota.values())):
                raise ValueError("invalid sanitized quota")
            for key in set(row)&EVENTS:
                value=row[key]
                if type(value) is not int or not 0<=value<10**15:
                    raise ValueError("invalid read metric count")
                totals.add(category,auth,key,value)
    report=totals.report()
    report.update(scope="SUPPLIED_INVOCATION_RECORDS_ADVISORY",
                  invocations=len(records),
                  note="No acceptance authority. Count each invocation once. Elapsed sums are not wall time; quota is not aggregated.")
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=("summarize",))
    p.add_argument("files",nargs="+",type=Path,help="JSON records or CI_READ_METRICS lines, one record per invocation")
    a=p.parse_args()
    try:
        records=[]
        for path in a.files:
            if path.stat().st_size>16*1024*1024:
                raise ValueError("read metrics input too large")
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                payload=line.split("CI_READ_METRICS=",1)[1] if "CI_READ_METRICS=" in line else line
                records.append(json.loads(payload))
                if len(records)>10000:
                    raise ValueError("too many read metrics records")
        print(json.dumps(summarize(records),sort_keys=True))
    except (ValueError,OSError,TypeError,KeyError):
        # No untrusted input, URL, local path or record body in output.
        raise SystemExit("invalid supplied read metrics records") from None


if __name__=="__main__":
    main()
