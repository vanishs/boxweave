"""Installed root-only portability and independent Volume compatibility with active Shares."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tarfile

from mcp_acceptance import LocalLease, status_identity
from mcp_testkit import LoopbackMCP, MCPToolError
from host_shares_lifecycle_check import (
    ROOT, SHARES, SOURCE, NAMES, RETAINED, COMMIT, SHA, Operations,
    require, run, inventory, instance, guest, wait_read, readonly, check_device,
)

ARTIFACT_STAGE = Path("/var/lib/boxweave/state/ledger.sqlite.artifact-stage")
ROOT_MARKER = "/root/pr293-p47-root"
VOLUME_PATH = "/mnt/pr293-p47-volume"


class ArchiveOperations(Operations):
    def settle(self, original, key):
        result = self.client.poll_operation(original, seconds=600)
        (self.root / (key + "-final.json")).write_text(json.dumps(result))
        require(result["state"] == "SUCCEEDED", "ORIGINAL_NOT_SUCCESSFUL:" + key + ":" + result["state"])
        return result


def resource(result, key):
    value = result[key]
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value),
            "RESOURCE_ID_UNVERIFIED:" + key)
    return value


def artifact_detail(client, artifact, kind):
    rows = client.call("artifact_read", {"mode": "detail", "artifact_id": artifact}).structured["artifacts"]
    require(len(rows) == 1, "ARTIFACT_INVENTORY_MISMATCH")
    d = rows[0]
    require(d["artifact_id"] == artifact and d["state"] == "SEALED" and d["kind"] == kind
            and re.fullmatch(r"[0-9a-f]{64}", d["sha256"]) and d["size"] > 0, "ARTIFACT_IDENTITY_MISMATCH")
    return d


def check_archive(client, artifact, kind, evidence):
    # Observe only this test's exact sealed stage file, never extract a
    # tar or read arbitrary guest data. Match the authenticated digest.
    d = artifact_detail(client, artifact, kind)
    path = ARTIFACT_STAGE / artifact
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == 1001
                and info.st_size == d["size"], "SEALED_FILE_IDENTITY_MISMATCH")
        require(hashlib.file_digest(f, "sha256").hexdigest() == d["sha256"], "SEALED_DIGEST_MISMATCH")
        f.seek(0)
        prefix = "backup/container/rootfs/" if kind == "instance_backup" else "rootfs/"
        root_found = False
        root_marker = prefix + ROOT_MARKER.lstrip("/")
        excluded = (prefix + "mnt/shares/plain", prefix + "mnt/shares/bind/marker",
                    prefix + VOLUME_PATH.lstrip("/") + "/marker")
        with tarfile.open(fileobj=f, mode="r:*") as archive:
            for member in archive:
                name = member.name.removeprefix("./").rstrip("/")
                require(name not in excluded, "HOST_OR_VOLUME_BYTES_IN_ROOT_ARCHIVE")
                if name == root_marker:
                    require(member.isfile() and member.size == len("root-original"), "ROOT_MARKER_INVALID")
                    with archive.extractfile(member) as marker:
                        require(marker.read() == b"root-original", "ROOT_MARKER_CHANGED")
                    root_found = True
        require(root_found, "ROOT_MARKER_MISSING")
    (evidence / (kind + "-artifact.json")).write_text(json.dumps(
        {"artifact_id": artifact, "sha256": d["sha256"], "size": d["size"],
         "root_marker": "PASS", "external_data_excluded": "PASS"}, sort_keys=True))


def fresh_target(ops, name, key, source_uuid, tool="box_create", **args):
    uuid = ops.create(name, key, tool=tool, **args)
    require(uuid != source_uuid and not list((SHARES / "input" / uuid).iterdir()),
            "INHERITED_SHARES_AUTHORITY")
    check_device(name, uuid)
    require(guest(name, uuid, "cat", ROOT_MARKER).stdout == "root-original", "ROOT_DATA_MISSING")
    wait_read(name, uuid, "plain", None)
    wait_read(name, uuid, "bind/marker", None)
    readonly(name, uuid, "denied")
    # Keep the verified target and its receipts, but avoid leaving every
    # imported test workload running.
    ops.op("box_stop", key + "-stop", box_id=uuid)
    return uuid


def volume_compatibility(ops, a, ua, b, ub):
    vol = resource(ops.op("volume_apply", "volume-create", action="create",
                          name="pr293-p47-volume", size_gib=1), "volume_id")
    # Verify an attempted overlapping managed Volume cannot change the
    # exact current instance device projection. Do not retry a refusal.
    before = instance(a)["devices"]
    try:
        original = ops.admit("volume_apply", "volume-conflict", action="attach", volume_id=vol,
                             box_id=ua, path="/mnt/shares/p47-overlap")
    except MCPToolError as exc:
        (ops.root / "volume-conflict-refusal.json").write_text(json.dumps(exc.diagnostic))
    else:
        final = ops.client.poll_operation(original, seconds=120)
        (ops.root / "volume-conflict-final.json").write_text(json.dumps(final))
        require(final["state"] == "FAILED", "OVERLAPPING_VOLUME_NOT_REFUSED")
    require(instance(a)["devices"] == before, "OVERLAP_CHANGED_NATIVE_DEVICES")
    ops.op("volume_apply", "volume-attach", action="attach", volume_id=vol,
           box_id=ua, path=VOLUME_PATH, readonly=False)
    guest(a, ua, "sh", "-c", "printf volume-original > " + VOLUME_PATH + "/marker")
    require(guest(a, ua, "cat", VOLUME_PATH + "/marker").stdout == "volume-original", "VOLUME_WRITE_MISSING")
    wait_read(a, ua, "bind/marker", "new-a")
    readonly(a, ua, "bind/denied")
    ops.op("volume_apply", "volume-detach", action="detach", volume_id=vol, box_id=ua)
    exported = resource(ops.op("volume_apply", "volume-export", action="export", volume_id=vol), "artifact_id")
    artifact_detail(ops.client, exported, "volume_backup")
    imported = resource(ops.op("volume_apply", "volume-import", action="import", artifact_id=exported,
                              name="pr293-p47-volume-import", size_gib=1), "volume_id")
    require(imported != vol, "VOLUME_ID_REUSED")
    ops.op("volume_apply", "volume-import-attach", action="attach", volume_id=imported,
           box_id=ub, path=VOLUME_PATH, readonly=True)
    require(guest(b, ub, "cat", VOLUME_PATH + "/marker").stdout == "volume-original", "VOLUME_IMPORT_DATA_MISSING")
    denied = guest(b, ub, "touch", VOLUME_PATH + "/denied", check=False)
    require(denied.returncode != 0 and "Read-only file system" in denied.stderr, "VOLUME_RO_NOT_ENFORCED")
    wait_read(b, ub, "bind/marker", "b-during-stop")
    ops.op("volume_apply", "volume-import-detach", action="detach", volume_id=imported, box_id=ub)
    ops.op("volume_apply", "volume-reattach-ro", action="attach", volume_id=vol,
           box_id=ua, path=VOLUME_PATH, readonly=True)
    require(guest(a, ua, "cat", VOLUME_PATH + "/marker").stdout == "volume-original", "VOLUME_SOURCE_CHANGED")
    ops.op("volume_apply", "volume-final-detach", action="detach", volume_id=vol, box_id=ua)
    require(instance(a)["devices"] == before, "VOLUME_DETACH_CHANGED_SHARES")
    print("VOLUME_COEXISTENCE_PORTABILITY_PASS", flush=True)
    return {"volume": vol, "volume_import": imported, "volume_artifact": exported}


def archive_compatibility(ops, a, ua, b, ub, snapshot=None):
    if snapshot is None:
        guest(a, ua, "sh", "-c", "printf root-original > " + ROOT_MARKER)
        wait_read(a, ua, "plain", "new-a")
        ops.op("box_stop", "archive-stop", box_id=ua)
        snapshot = resource(ops.op("box_snapshot_apply", "snapshot", action="create", box_id=ua,
                                   name="p47-root"), "snapshot_id")
    require(instance(a)["status"] == "Stopped", "SOURCE_NOT_STOPPED")
    source_device = instance(a)["devices"]["bw-host-shares"]
    root_mount = run("findmnt", "-n", "--mountpoint", str(SHARES / "views" / ua), "-o", "ID").stdout.strip()
    clone = fresh_target(ops, "pr293-p47-clone", "clone", ua, tool="box_clone",
                         source_box_id=ua, snapshot_id=snapshot)
    print("SNAPSHOT_CLONE_ISOLATION_PASS", flush=True)
    backup = resource(ops.op("box_backup_apply", "backup", action="create", box_id=ua,
                             name="p47-root"), "backup_id")
    artifact = resource(ops.op("box_backup_apply", "backup-export", action="export",
                               box_id=ua, backup_id=backup), "artifact_id")
    check_archive(ops.client, artifact, "instance_backup", ops.root)
    imported = fresh_target(ops, "pr293-p47-backup-import", "backup-import", ua, artifact_id=artifact)
    print("BACKUP_ARTIFACT_IMPORT_ISOLATION_PASS", flush=True)
    image = resource(ops.op("image_apply", "image-publish", action="publish", source_box_id=ua,
                            compression_algorithm="gzip"), "image_id")
    image_artifact = resource(ops.op("image_apply", "image-export", action="export",
                                     image_id=image), "artifact_id")
    check_archive(ops.client, image_artifact, "image", ops.root)
    imported_image = resource(ops.op("image_apply", "image-import", action="import",
                                      artifact_id=image_artifact), "image_id")
    booted = fresh_target(ops, "pr293-p47-image-import", "image-boot", ua, image_id=imported_image)
    print("IMAGE_ARTIFACT_IMPORT_ISOLATION_PASS", flush=True)
    # Restore only the root disk: operator data must remain at its new
    # value and the existing generation/view must not change.
    ops.op("box_start", "before-restore-start", box_id=ua)
    ops.op("box_wait_ready", "before-restore-ready", box_id=ua)
    guest(a, ua, "sh", "-c", "printf root-changed > " + ROOT_MARKER)
    plain = SHARES / "input" / ua / "plain"
    plain.write_text("host-after-snapshot")
    (SOURCE / "new-a" / "marker").write_text("bind-after-snapshot")
    wait_read(a, ua, "bind/marker", "bind-after-snapshot")
    ops.op("box_stop", "before-restore-stop", box_id=ua)
    ops.op("box_snapshot_apply", "restore", action="restore", box_id=ua, snapshot_id=snapshot)
    require(instance(a)["config"]["volatile.uuid"] == ua and
            instance(a)["devices"]["bw-host-shares"] == source_device, "RESTORE_CHANGED_SHARES_AUTHORITY")
    require(run("findmnt", "-n", "--mountpoint", str(SHARES / "views" / ua), "-o", "ID").stdout.strip()
            == root_mount, "RESTORE_CHANGED_SHARE_MOUNT")
    ops.op("box_start", "restore-start", box_id=ua)
    ops.op("box_wait_ready", "restore-ready", box_id=ua)
    require(guest(a, ua, "cat", ROOT_MARKER).stdout == "root-original", "ROOT_RESTORE_FAILED")
    wait_read(a, ua, "plain", "host-after-snapshot")
    wait_read(a, ua, "bind/marker", "bind-after-snapshot")
    readonly(a, ua, "bind/denied")
    wait_read(b, ub, "bind/marker", "b-during-stop")
    print("DISK_ONLY_RESTORE_HOST_DATA_RETAINED_PASS", flush=True)
    return {"snapshot":snapshot, "backup":backup, "backup_artifact":artifact,
            "image":image, "image_artifact":image_artifact, "imported_image":imported_image,
            "clone":clone, "backup_import":imported, "image_import":booted}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--continue-after-snapshot", action="store_true",
                        help="Use only the previously settled exact snapshot and Volume evidence; no repeat effects")
    args = parser.parse_args()
    os.umask(0o077)
    prior = json.loads((ROOT / "lifecycle.json").read_text())
    concurrent = json.loads((ROOT / "concurrent.json").read_text())
    a,b = NAMES
    ua,ub = prior["a"],prior["b"]
    expected = {**RETAINED, a:ua, b:ub, concurrent["name"]:concurrent["new"]}
    require(os.geteuid() == 0 and inventory() == expected, "EXACT_DISPOSABLE_FIXTURE_REQUIRED")
    root = ROOT / "archive"
    if not args.continue_after_snapshot:
        root.mkdir()
    else:
        require(root.is_dir() and not (root / "clone-admission.json").exists()
                and not (root / "result.json").exists() and instance(a)["status"] == "Stopped",
                "EXACT_SNAPSHOT_CHECKPOINT_REQUIRED")
    lease_dir = root / ("continuation-lease" if args.continue_after_snapshot else "lease")
    lease_dir.mkdir()
    lease = LocalLease(lease_dir)
    ok = False
    try:
        token = lease.acquire()
        with LoopbackMCP(token=token, timeout=60, allow_mutations=True) as client:
            identity = status_identity(client.host_status())
            require(identity["commit"] == COMMIT and identity["binary_sha256"] == SHA
                    and identity["owned"] == len(expected) and identity["pending_creates"] == 0,
                    "BUILD_OR_LEDGER_MISMATCH")
            ops = ArchiveOperations(client, root, "pr293-p47-archive")
            snapshot = None
            if args.continue_after_snapshot:
                volumes = json.loads((root / "volumes.json").read_text())
                # All previous mutating originals must still have their
                # exact terminal outcome. The malformed clone key was
                # rejected before admission; never continue an uncertain
                # clone or repeat a settled snapshot.
                for key in ("volume-create", "volume-conflict", "volume-attach", "volume-detach",
                            "volume-export", "volume-import", "volume-import-attach",
                            "volume-import-detach", "volume-reattach-ro", "volume-final-detach",
                            "archive-stop", "snapshot"):
                    old = json.loads((root / (key + "-final.json")).read_text())
                    now = client.operation_get(old["operation_id"])
                    require(now["operation_id"] == old["operation_id"] and now["state"] == old["state"]
                            and now["state"] == ("FAILED" if key == "volume-conflict" else "SUCCEEDED"),
                            "CHECKPOINT_ORIGINAL_CHANGED:" + key)
                old = json.loads((root / "snapshot-final.json").read_text())
                snapshot = resource(old, "snapshot_id")
                require(old["box_uuid"] == ua and (SHARES / "input" / ua / "plain").read_text() == "new-a"
                        and (SOURCE / "new-a" / "marker").read_text() == "new-a", "SOURCE_CHANGED")
            else:
                volumes = volume_compatibility(ops, a, ua, b, ub)
                (root / "volumes.json").write_text(json.dumps(volumes, sort_keys=True))
            archives = archive_compatibility(ops, a, ua, b, ub, snapshot)
            require(all(inventory().get(n) == u for n,u in expected.items()), "RETAINED_GENERATION_CHANGED")
            report = {"result":"PASS","volume_compatibility":"PASS","archive_root_only":"PASS",
                      "new_generation_isolation":"PASS","restore_retained_host":"PASS",**volumes,**archives}
            (root / "result.json").write_text(json.dumps(report, sort_keys=True))
            print(json.dumps(report, sort_keys=True), flush=True)
            ok = True
    finally:
        revoked = lease.release()
        print("credential=" + revoked, flush=True)
    require(ok and revoked == "REVOKED", "ARCHIVE_ACCEPTANCE_FAILED")


if __name__ == "__main__":
    main()
