#!/usr/bin/env python3
"""Black-box Volume portability on an authorized disposable installed controller.

Reuse the loopback test client and an independently provisioned lab receipt.
No native permissions are changed. A failed original is retained for inspection.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import pwd
import subprocess
import time

from mcp_testkit import LoopbackMCP, MCPToolError, MCPTransportError, token_from_receipt


def native_inventory(project):
    def run(*args):
        return json.loads(subprocess.check_output(
            ["incus", *args, "--project", project, "--format", "json"], text=True, timeout=30))
    pool = subprocess.check_output(
        ["incus", "profile", "device", "get", "default", "root", "pool", "--project", project],
        text=True, timeout=30).strip()
    return pool, {x["name"] for x in run("list")}, {
        x["name"] for x in run("storage", "volume", "list", pool) if x["type"] == "custom"
    }


def run(project, receipt, image, attachment):
    assert os.geteuid() == 0 and project == "user-" + str(pwd.getpwnam("boxweave").pw_uid)
    before = native_inventory(project)
    assert not before[1] and not before[2], "requires empty disposable native project"
    prefix = "pr268-installed-" + str(time.time_ns())
    credential = token_from_receipt(receipt)

    def connect():
        return LoopbackMCP(token=credential, allow_mutations=True, timeout=60)

    def call(c, tool, **args):
        return c.call(tool, args).structured

    def mutate(c, tool, key, **args):
        original = call(c, tool, idempotency_key=prefix + "-" + key, **args)
        ident = original["operation_id"]
        result = c.poll_operation(ident, seconds=180)
        print("PR268_INSTALLED_ORIGINAL", key, ident, result["state"], flush=True)
        assert result["state"] == "SUCCEEDED", (key, result)
        return ident

    def rejects(c, tool, **args):
        try:
            call(c, tool, **args)
        except MCPToolError:
            return
        raise AssertionError("expected admission refusal: " + tool)

    def read(c, volume, path):
        return call(c, "volume_list", mode="files", volume_id=volume,
                    file={"mode": "digest", "path": path})["file"]

    def archive(c, artifact):
        item = call(c, "artifact_read", mode="detail", artifact_id=artifact)["artifacts"][0]
        assert item["kind"] == "volume_backup" and item["state"] == "SEALED", item
        offset, digest = 0, hashlib.sha256()
        while True:
            chunk = call(c, "artifact_read", mode="read", artifact_id=artifact,
                         offset=offset, length=65536)["range"]
            raw = base64.b64decode(chunk["content_base64"], validate=True)
            assert chunk["offset"] == offset and chunk["sha256"] == hashlib.sha256(raw).hexdigest()
            digest.update(raw)
            offset += len(raw)
            assert offset <= item["size"]
            if chunk["eof"]:
                break
            assert chunk["next_offset"] == offset and raw
        assert offset == item["size"] and digest.hexdigest() == item["sha256"]
        return item

    payload = "installed portable volume fixture\n"
    digest = hashlib.sha256(payload.encode()).hexdigest()
    with connect() as c:
        status = c.host_status()
        assert status["ready"] and status["native"]["project"] == project
        assert len(c.all_tools()) == 37
        source = mutate(c, "volume_apply", "source", action="create", name=prefix + "-source", size_gib=1)
        mutate(c, "volume_apply", "file", action="file_create", volume_id=source,
               file={"path": "/fixture.txt", "content_text": payload, "permissions": 420})
        assert read(c, source, "/fixture.txt")["sha256"] == digest
        snapshot = mutate(c, "volume_apply", "snapshot", action="snapshot_create", volume_id=source)
        backup = mutate(c, "volume_apply", "backup", action="backup_create", volume_id=source)
        direct = mutate(c, "volume_apply", "direct", action="export", volume_id=source)
        named = mutate(c, "volume_apply", "named", action="export", volume_id=source, backup_id=backup)
        direct_meta, named_meta = archive(c, direct), archive(c, named)
        assert direct_meta["source_volume_id"] == source and not direct_meta.get("source_backup_id")
        assert named_meta["source_volume_id"] == source and named_meta["source_backup_id"] == backup
        copy = mutate(c, "volume_apply", "copy", action="copy", name=prefix + "-copy", volume_id=source)
        restored = mutate(c, "volume_apply", "import", action="import", name=prefix + "-restored",
                          artifact_id=named, size_gib=2)
        assert read(c, restored, "/fixture.txt")["sha256"] == digest
        assert read(c, copy, "/fixture.txt")["sha256"] == digest
        assert call(c, "volume_list", mode="snapshots", volume_id=source)["snapshots"][0]["snapshot_id"] == snapshot
        rejects(c, "volume_list", mode="files", volume_id="f" * 32, file={"mode": "list", "path": "/"})
        # Native local delivery is a separate durable original; check actual
        # delivered bytes and remove only this test's verified private file.
        delivery = Path("/var/lib/boxweave-delivery") / (prefix + ".bin")
        assert not delivery.exists() and not delivery.is_symlink()
        mutate(c, "artifact_apply", "delivery", action="export_local", artifact_id=direct,
               size=direct_meta["size"], sha256=direct_meta["sha256"], delivery_filename=delivery.name)
        assert delivery.is_file() and not delivery.is_symlink()
        assert hashlib.sha256(delivery.read_bytes()).hexdigest() == direct_meta["sha256"]
        assert delivery.stat().st_size == direct_meta["size"]
        delivery.unlink()
        print("PR268_INSTALLED_DELIVERY_AND_PORTABILITY=PASS", flush=True)

    # Restart the actual controller, not the independent Incus daemon. All
    # mutations above have terminal originals; no lost-effect replay.
    subprocess.run(["systemctl", "restart", "boxweave.service"], check=True, timeout=60)
    # systemd active is not HTTP readiness; retry only read-only connection
    # and status observations, never the original mutation.
    deadline = time.monotonic() + 45
    while True:
        try:
            with LoopbackMCP(token=credential, timeout=3) as observer:
                if observer.host_status()["ready"]:
                    break
        except MCPTransportError:
            pass
        if time.monotonic() >= deadline:
            raise AssertionError("controller MCP did not become ready after restart")
        time.sleep(0.5)
    with connect() as c:
        assert c.host_status()["ready"]
        replay = call(c, "volume_apply", action="create", name=prefix + "-source", size_gib=1,
                      idempotency_key=prefix + "-source")
        assert replay["duplicate"] and replay["operation_id"] == source
        assert archive(c, named)["sha256"] == named_meta["sha256"]
        assert read(c, restored, "/fixture.txt")["sha256"] == digest
        print("PR268_INSTALLED_RESTART_AND_REPLAY=PASS", flush=True)
        if attachment:
            args = {"name": prefix + "-box", "cpu": 1, "memory_mib": 256,
                    "disk_gib": 2, "internet": False, "start": False}
            if image:
                args["image"] = image
            original = mutate(c, "box_create", "box", **args)
            box = c.operation_get(original)["box_uuid"]
            mount = "/mnt/pr268"
            mutate(c, "volume_apply", "attach", action="attach", volume_id=restored, box_id=box, path=mount)
            mutate(c, "box_start", "start", box_id=box)
            rejects(c, "volume_list", mode="files", volume_id=restored, file={"mode": "list", "path": "/"})
            rejects(c, "volume_apply", action="file_create", volume_id=restored,
                    file={"path": "/refused", "content_text": "no"}, idempotency_key=prefix + "-attached-refusal")

            def guest(key, code):
                operation = mutate(c, "box_exec", key, box_id=box, argv=["python3", "-c", code])
                result = c.operation_output(operation)
                if result["exit_code"] != 0:
                    # Only fixed synthetic fixture output, never credentials.
                    for stream in ("stdout", "stderr"):
                        raw = c.operation_output(operation, stream=stream, limit=4096)
                        print("PR268_GUEST_DIAGNOSTIC", key, stream,
                              base64.b64decode(raw["content_base64"]).decode("utf-8", errors="replace"), flush=True)
                assert result["exit_code"] == 0, (key, result["exit_code"])

            guest("guest-read", "from pathlib import Path;assert Path('/mnt/pr268/fixture.txt').read_text()==" + repr(payload))
            guest("guest-write", "import os;from pathlib import Path;p=Path('/mnt/pr268/user.txt');p.write_text('mapped fixture');os.chown(p,1234,1234);os.chmod(p,0o640);s=p.stat();assert (s.st_uid,s.st_gid,s.st_mode&0o777)==(1234,1234,0o640)")
            mutate(c, "box_stop", "stop", box_id=box)
            mutate(c, "volume_apply", "detach", action="detach", volume_id=restored, box_id=box)
            migrated = mutate(c, "volume_apply", "mapped-export", action="export", volume_id=restored)
            mapped = mutate(c, "volume_apply", "mapped-import", action="import", name=prefix + "-mapped",
                            artifact_id=migrated, size_gib=2)
            mutate(c, "volume_apply", "mapped-attach", action="attach", volume_id=mapped, box_id=box, path=mount)
            mutate(c, "box_start", "mapped-start", box_id=box)
            guest("mapped-guest", "import os;from pathlib import Path;p=Path('/mnt/pr268/user.txt');s=p.stat();print('fixture owner and mode',s.st_uid,s.st_gid,oct(s.st_mode&0o777));assert p.read_text()=='mapped fixture','content mismatch';assert (s.st_uid,s.st_gid,s.st_mode&0o777)==(1234,1234,0o640),'owner or mode mismatch'")
            mutate(c, "box_stop", "mapped-stop", box_id=box)
            mutate(c, "volume_apply", "mapped-detach", action="detach", volume_id=mapped, box_id=box)
            mutate(c, "box_delete", "box-delete", box_id=box)
            mutate(c, "volume_apply", "mapped-delete", action="delete", volume_id=mapped)
            mutate(c, "artifact_apply", "mapped-artifact-delete", action="delete", artifact_id=migrated)
            print("PR268_INSTALLED_ATTACHED_IDMAP_ROUNDTRIP=PASS", flush=True)
        else:
            print("PR268_INSTALLED_ATTACHMENT=NOT_RUN", flush=True)
        mutate(c, "volume_apply", "snapshot-delete", action="snapshot_delete", volume_id=source, snapshot_id=snapshot)
        mutate(c, "volume_apply", "backup-delete", action="backup_delete", volume_id=source, backup_id=backup)
        for key, volume in (("source", source), ("copy", copy), ("restored", restored)):
            mutate(c, "volume_apply", key + "-delete", action="delete", volume_id=volume)
        for key, artifact in (("direct", direct), ("named", named)):
            mutate(c, "artifact_apply", key + "-delete", action="delete", artifact_id=artifact)
    assert native_inventory(project) == before
    print("PR268_INSTALLED_VOLUME_CLEANUP=PASS", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("receipt")
    parser.add_argument("--disposable-lab", action="store_true", required=True)
    parser.add_argument("--image", default="local:boxweave-ubuntu-24.04")
    parser.add_argument("--without-attachment", action="store_true")
    args = parser.parse_args()
    run(args.project, args.receipt, args.image, not args.without_attachment)
