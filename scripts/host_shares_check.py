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
            require(shares, "SHARE_DEVICE_WITHOUT_POLICY")
            spec = {"type": "disk", "source": str(VIEWS / uuid), "path": "/mnt/shares",
                    "readonly": "false", "recursive": "true", "propagation": "rslave", "required": "true"}
            require(local.get(DEVICE) == spec and expanded.get(DEVICE) == spec, "SHARE_DEVICE_MISMATCH")
            found.add(uuid)
        for devices in (local, expanded):
            for name, device in devices.items():
                if name == DEVICE or device.get("type") != "disk":
                    continue
                if not device.get("pool"):
                    require(device.get("path") == "/" and not device.get("source"), "FOREIGN_HOST_DISK")
                elif DEVICE in local or DEVICE in expanded:
                    path = device.get("path", "")
                    if path == "/" and not device.get("source"):
                        continue
                    require(path.startswith("/") and os.path.normpath(path) == path and
                            path != "/" and path != "/mnt/shares" and
                            not path.startswith("/mnt/shares/") and
                            not "/mnt/shares".startswith(path + "/"), "SHARES_DISK_PATH_CONFLICT")
    require(found == expected_shares, "SHARE_GENERATION_INVENTORY_MISMATCH")
    return found


def trusted_dir(path, mode):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and info.st_gid == 0
            and stat.S_IMODE(info.st_mode) == mode, "SHARE_DIRECTORY_UNTRUSTED")
    return info


def check_mounts(text, generations):
    expected = {str(VIEWS / uuid) for uuid in generations}
    found, seen, groups = set(), set(), set()
    counts = {}
    for line in text.splitlines():
        fields = line.split()
        require(len(fields) >= 10 and "-" in fields[6:], "MOUNTINFO_MALFORMED")
        sep = fields.index("-", 6)
        require(len(fields) >= sep + 4, "MOUNTINFO_MALFORMED")
        # Decode once, as mountinfo encodes space, tab, newline and backslash.
        target = re.sub(r"\\(040|011|012|134)", lambda m: chr(int(m[1], 8)), fields[4])
        peers = [x[7:] for x in fields[6:sep] if x.startswith("shared:")]
        require(len(peers) <= 1 and all(p.isascii() and p.isdecimal() and int(p) > 0 for p in peers),
                "SHARE_PEER_GROUP_INVALID")
        peer = int(peers[0]) if peers else None
        if peer is not None:
            counts[peer] = counts.get(peer, 0) + 1
        if target == str(VIEWS):
            raise ValueError("SHARE_NAMESPACE_MOUNTED")
        if not target.startswith(str(VIEWS) + "/"):
            continue
        require(any(target == root or target.startswith(root + "/") for root in expected)
                and target not in seen, "UNEXPECTED_SHARE_MOUNT")
        require({"ro", "nosuid", "nodev"} <= set(fields[5].split(",")), "SHARE_MOUNT_FLAGS_MISMATCH")
        require(peer is not None and not any(x.startswith(("master:", "propagate_from:"))
                                             for x in fields[6:sep]), "SHARE_MOUNT_PROPAGATION_UNVERIFIED")
        require(peer not in groups, "SHARE_VIEW_PEER_GROUP_COLLISION")
        groups.add(peer)
        seen.add(target)
        if target in expected:
            found.add(target)
    require(found == expected, "SHARE_MOUNT_INVENTORY_MISMATCH")
    require(all(counts[p] == 1 for p in groups), "SHARE_VIEW_PEER_GROUP_COLLISION")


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
