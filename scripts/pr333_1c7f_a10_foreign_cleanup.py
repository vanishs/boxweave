#!/usr/bin/env python3
"""Remove the disposable nested default-project foreign guest after A10 churn."""
from __future__ import annotations

import os
import subprocess
import sys

FOREIGN = "pr333-a10-foreign"


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a10_foreign_cleanup.py --exact-installed-lab")
    listed = subprocess.check_output(
        ["incus", "list", "--project", "default", FOREIGN, "-c", "ns4", "--format", "csv"],
        text=True,
    ).strip()
    print("FOREIGN_BEFORE", listed, flush=True)
    if listed:
        subprocess.check_call(["incus", "stop", "--project", "default", FOREIGN])
        subprocess.check_call(["incus", "delete", "--project", "default", FOREIGN])
    after = subprocess.check_output(
        ["incus", "list", "--project", "default", FOREIGN, "-c", "n", "--format", "csv"],
        text=True,
    ).strip()
    print("FOREIGN_AFTER", after or "ABSENT", flush=True)
    if after:
        raise SystemExit("foreign guest still present")
    owned = subprocess.check_output(
        ["incus", "list", "--project", "user-1001", "-c", "n,s,4", "--format", "csv"],
        text=True,
    )
    print("OWNED", owned, flush=True)
    print("PR333_A10_FOREIGN_CLEANUP=PASS", flush=True)


if __name__ == "__main__":
    main()
