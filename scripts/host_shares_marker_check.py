"""Content acceptance for an already provisioned disposable default-Shares Box.

Never creates a Project, changes disk policy, provisions a mount, creates
credentials or starts a Box. The only written file is an exclusive synthetic
marker in the verified, initially empty generation input. A managed-only
installation fails before marker creation.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

import host_shares_check as shape


def verify_disposable(project_name, box_name, uuid):
    shape.require(os.geteuid() == 0, "HOST_OBSERVER_ROOT_REQUIRED")
    shape.require(shape.PROJECT.fullmatch(project_name), "INVALID_PROJECT")
    shape.require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}", box_name), "INVALID_BOX")
    shape.require(shape.valid_uuid(uuid), "INVALID_GENERATION")
    project = shape.query("/1.0/projects/" + project_name)
    shape.require(project["name"] == project_name, "PROJECT_IDENTITY_MISMATCH")
    instances = shape.query("/1.0/instances?recursion=1&project=" + project_name)
    shape.require(len(instances) == 1, "DISPOSABLE_SINGLE_BOX_REQUIRED")
    instance = instances[0]
    shape.require(instance["name"] == box_name and instance["config"]["volatile.uuid"] == uuid
                  and instance["status"] == "Running", "RUNNING_GENERATION_MISMATCH")
    shape.check_inventory(project, instances, "shares", {uuid})
    shape.check_filesystem("shares", {uuid})
    return shape.ROOT / "input" / uuid


def guest(project, box, *argv):
    return subprocess.run(["incus", "exec", box, "--project", project, "--", *argv],
                          check=True, capture_output=True, text=True, timeout=30).stdout


def probe(project, box, uuid):
    source = verify_disposable(project, box, uuid)
    shape.require(not any(source.iterdir()), "DISPOSABLE_EMPTY_INPUT_REQUIRED")
    fd, marker = tempfile.mkstemp(prefix="bw-acceptance-", dir=source)
    name = os.path.basename(marker)
    target = "/mnt/shares/" + name
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o644)
            for value in ("boxweave-shares-initial\n", "boxweave-shares-updated\n"):
                stream.seek(0)
                stream.truncate()
                stream.write(value)
                stream.flush()
                os.fsync(stream.fileno())
                shape.require(verify_disposable(project, box, uuid) == source, "GENERATION_CHANGED")
                shape.require(guest(project, box, "cat", target) == value, "GUEST_CONTENT_MISMATCH")
            result = guest(project, box, "sh", "-c",
                           'if (printf test > "$1") 2>/dev/null; then exit 1; fi; printf denied',
                           "shares-probe", target)
            shape.require(result == "denied", "GUEST_WRITE_NOT_REFUSED")
            stream.seek(0)
            with open(marker, encoding="utf-8") as check:
                shape.require(check.read() == value, "HOST_MARKER_CHANGED")
            shape.require(guest(project, box, "cat", target) == value, "GUEST_CONTENT_CHANGED")
            verify_disposable(project, box, uuid)
    finally:
        os.unlink(marker)
    return {"result": "PASS", "evidence": "INSTALLED_DISPOSABLE_MARKER",
            "project": project, "box": box, "uuid": uuid,
            "read": "PASS", "live_update": "PASS", "guest_write_refused": "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--box", required=True)
    parser.add_argument("--uuid", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(probe(args.project, args.box, args.uuid), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"result": "FAIL", "detail": str(exc) if type(exc) is ValueError
                          else "MARKER_OBSERVATION_FAILED"}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
