"""Read-only installed Host Shares shape check; not a lifecycle acceptance test.

Uses the caller's existing local Incus authority. Never provisions a fixture,
changes a Project, mounts a directory, creates credentials or reads share data.
"""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

ROOT = Path("/var/lib/boxweave/shares")
VIEWS = ROOT / "views"
DEVICE = "bw-host-shares"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PROJECT = re.compile(r"user-[1-9][0-9]*")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def valid_uuid(value):
    return isinstance(value, str) and UUID.fullmatch(value) and value != "00000000-0000-0000-0000-000000000000"


def check_inventory(project, instances, expected_policy, expected_shares):
    require(project["config"]["restricted"] == "true", "PROJECT_NOT_RESTRICTED")
    config = project["config"]
    managed = config.get("restricted.devices.disk") == "managed"
    shares = config.get("restricted.devices.disk") == "allow" and config.get("restricted.devices.disk.paths") == str(VIEWS)
    require(managed if expected_policy == "managed" else shares, "PROJECT_DISK_POLICY_MISMATCH")
    found = set()
    seen = set()
    for instance in instances:
        require(instance["project"] == project["name"], "INSTANCE_PROJECT_MISMATCH")
        uuid = instance["config"]["volatile.uuid"]
        require(valid_uuid(uuid) and uuid not in seen, "INSTANCE_GENERATION_UNVERIFIED")
        seen.add(uuid)
        local = instance["devices"]
        expanded = instance["expanded_devices"]
        if DEVICE in local or DEVICE in expanded:
            require(shares, "SHARE_DEVICE_WITHOUT_OPT_IN")
            spec = {"type": "disk", "source": str(VIEWS / uuid), "path": "/mnt/shares",
                    "readonly": "false", "recursive": "true", "propagation": "rslave", "required": "true"}
            require(local.get(DEVICE) == spec and expanded.get(DEVICE) == spec, "SHARE_DEVICE_MISMATCH")
            found.add(uuid)
        for devices in (local, expanded):
            for name, device in devices.items():
                if name != DEVICE and device.get("type") == "disk" and not device.get("pool"):
                    require(device.get("path") == "/" and not device.get("source"), "FOREIGN_HOST_DISK")
    require(found == expected_shares, "SHARE_GENERATION_INVENTORY_MISMATCH")
    return found


def trusted_dir(path, mode):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and info.st_gid == 0
            and stat.S_IMODE(info.st_mode) == mode, "SHARE_DIRECTORY_UNTRUSTED")
    return info


def check_mounts(text, generations):
    expected = {str(VIEWS / uuid) for uuid in generations}
    found = set()
    seen = set()
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 7:
            raise ValueError("MOUNTINFO_MALFORMED")
        target = fields[4]
        if not target.startswith(str(VIEWS) + "/"):
            continue
        require(any(target == root or target.startswith(root + "/") for root in expected)
                and target not in seen, "UNEXPECTED_SHARE_MOUNT")
        require({"ro", "nosuid", "nodev"} <= set(fields[5].split(",")), "SHARE_MOUNT_FLAGS_MISMATCH")
        optional = fields[6:fields.index("-")]
        require(any(x.startswith("shared:") for x in optional)
                and not any(x.startswith(("master:", "propagate_from:")) for x in optional),
                "SHARE_MOUNT_PROPAGATION_UNVERIFIED")
        seen.add(target)
        if target in expected:
            found.add(target)
    require(found == expected, "SHARE_MOUNT_INVENTORY_MISMATCH")


def check_filesystem(policy, generations):
    if not os.path.lexists(ROOT):
        require(policy == "managed" and not generations, "SHARE_NAMESPACE_MISSING")
    else:
        trusted_dir(ROOT, 0o755)
        trusted_dir(ROOT / "input", 0o700)
        trusted_dir(VIEWS, 0o755)
        require({entry.name for entry in VIEWS.iterdir()} == generations, "SHARE_VIEW_INVENTORY_MISMATCH")
        for uuid in generations:
            source = trusted_dir(ROOT / "input" / uuid, 0o755)
            view = trusted_dir(VIEWS / uuid, 0o755)
            require((source.st_dev, source.st_ino) == (view.st_dev, view.st_ino), "SHARE_SOURCE_IDENTITY_MISMATCH")
    check_mounts(Path("/proc/self/mountinfo").read_text(), generations)


def query(path):
    result = subprocess.run(["incus", "query", path], check=True, capture_output=True, text=True, timeout=30)
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="existing restricted service Project")
    parser.add_argument("--expect-policy", required=True, choices=("managed", "shares"))
    parser.add_argument("--expect-share", action="append", default=[], help="exact expected shared Box UUID; repeat for each")
    args = parser.parse_args()
    try:
        require(os.geteuid() == 0, "HOST_OBSERVER_ROOT_REQUIRED")
        require(PROJECT.fullmatch(args.project), "INVALID_PROJECT")
        require(all(valid_uuid(value) for value in args.expect_share)
                and len(set(args.expect_share)) == len(args.expect_share), "INVALID_EXPECTED_GENERATIONS")
        require(args.expect_policy == "shares" or not args.expect_share, "MANAGED_EXPECTS_NO_SHARES")
        project_path = "/1.0/projects/" + args.project
        instance_path = "/1.0/instances?recursion=1&project=" + args.project
        project = query(project_path)
        require(project["name"] == args.project, "PROJECT_IDENTITY_MISMATCH")
        instances = query(instance_path)
        generations = check_inventory(project, instances, args.expect_policy, set(args.expect_share))
        check_filesystem(args.expect_policy, generations)
        # Fail on a changed authority or device shape during the observation.
        require(query(project_path)["config"] == project["config"], "PROJECT_CHANGED")
        again = query(instance_path)
        require(check_inventory(project, again, args.expect_policy, generations) == generations, "INVENTORY_CHANGED")
        check_filesystem(args.expect_policy, generations)
        print(json.dumps({"result": "PASS", "evidence": "READ_ONLY_INSTALLED_SHAPE",
                          "project": args.project, "policy": args.expect_policy,
                          "instances": len(instances), "shared_generations": sorted(generations),
                          "lifecycle_acceptance": "NOT_RUN"}, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        # Avoid printing command output or instance configuration/credentials.
        print(json.dumps({"result": "FAIL", "reason": type(exc).__name__,
                          "detail": str(exc) if type(exc) is ValueError else "OBSERVATION_UNAVAILABLE"}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
