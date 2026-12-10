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
import tempfile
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


def run(project, receipt, image, attachment, named_zstd):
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

    def archive(c, artifact, kind="volume_backup", magic=None):
        item = call(c, "artifact_read", mode="detail", artifact_id=artifact)["artifacts"][0]
        assert item["kind"] == kind and item["state"] == "SEALED", item
        offset, digest = 0, hashlib.sha256()
        while True:
            chunk = call(c, "artifact_read", mode="read", artifact_id=artifact,
                         offset=offset, length=65536)["range"]
            raw = base64.b64decode(chunk["content_base64"], validate=True)
            assert chunk["offset"] == offset and chunk["sha256"] == hashlib.sha256(raw).hexdigest()
            if offset == 0 and magic is not None:
                assert raw.startswith(magic), "named backup did not use expected compression"
            digest.update(raw)
            offset += len(raw)
            assert offset <= item["size"]
            if chunk["eof"]:
                break
            assert chunk["next_offset"] == offset and raw
        assert offset == item["size"] and digest.hexdigest() == item["sha256"]
        return item

    def upload_chunk(c, artifact, offset, raw, key):
        mutate(c, "artifact_apply", key, action="chunk", artifact_id=artifact,
               offset=offset, size=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
               content_base64=base64.b64encode(raw).decode("ascii"))

    def begin(c, key, kind, raw):
        return mutate(c, "artifact_apply", key, action="begin", kind=kind,
                      size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), chunk_bytes=65536)

    def named_backup(c, volume):
        if not named_zstd:
            return mutate(c, "volume_apply", "backup", action="backup_create", volume_id=volume)
        # Only the disposable hosted fixture changes this compression preference.
        # Preserve absence as well as a prior explicit value; no policy changes.
        setting = "backups.compression_algorithm"
        config = json.loads(subprocess.check_output(["incus", "query", "/1.0"], text=True, timeout=30))["config"]
        old = config.get(setting)
        subprocess.run(["incus", "config", "set", setting, "zstd"], check=True, timeout=30)
        try:
            return mutate(c, "volume_apply", "backup", action="backup_create", volume_id=volume)
        finally:
            args = ["unset", setting] if old is None else ["set", setting, old]
            subprocess.run(["incus", "config", *args], check=True, timeout=30)
            config = json.loads(subprocess.check_output(["incus", "query", "/1.0"], text=True, timeout=30))["config"]
            assert config.get(setting) == old, "backup compression preference not restored"

    payload = "installed portable volume fixture\n"
    digest = hashlib.sha256(payload.encode()).hexdigest()
    large = hashlib.shake_256(b"pr268 deterministic staged fixture").digest(1 << 20)
    large_digest = hashlib.sha256(large).hexdigest()
    empty_digest = hashlib.sha256(b"").hexdigest()
    with connect() as c:
        status = c.host_status()
        assert status["ready"] and status["native"]["project"] == project
        assert len(c.all_tools()) == 37
        source = mutate(c, "volume_apply", "source", action="create", name=prefix + "-source", size_gib=1)
        mutate(c, "volume_apply", "file", action="file_create", volume_id=source,
               file={"path": "/fixture.txt", "content_text": payload, "permissions": 420})
        assert read(c, source, "/fixture.txt")["sha256"] == digest
        snapshot = mutate(c, "volume_apply", "snapshot", action="snapshot_create", volume_id=source)
        backup = named_backup(c, source)
        direct = mutate(c, "volume_apply", "direct", action="export", volume_id=source)
        named = mutate(c, "volume_apply", "named", action="export", volume_id=source, backup_id=backup)
        direct_meta = archive(c, direct, magic=b"\x1f\x8b")
        named_meta = archive(c, named, magic=b"\x28\xb5\x2f\xfd" if named_zstd else None)
        if named_zstd:
            print("PR268_INSTALLED_ZSTD_NAMED_EXPORT=PASS", flush=True)
        assert direct_meta["source_volume_id"] == source and not direct_meta.get("source_backup_id")
        assert named_meta["source_volume_id"] == source and named_meta["source_backup_id"] == backup
        copy = mutate(c, "volume_apply", "copy", action="copy", name=prefix + "-copy", volume_id=source)
        restored = mutate(c, "volume_apply", "import", action="import", name=prefix + "-restored",
                          artifact_id=named, size_gib=2)
        assert read(c, restored, "/fixture.txt")["sha256"] == digest
        assert read(c, copy, "/fixture.txt")["sha256"] == digest
        if named_zstd:
            print("PR268_INSTALLED_ZSTD_NAMED_IMPORT=PASS", flush=True)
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
        # Native installed admission and pre-dispatch validation, not just parser tests.
        rejects(c, "artifact_apply", action="begin", kind="volume_backup", size=(2 << 30) + 1,
                sha256=empty_digest, idempotency_key=prefix + "-oversized")
        malformed = b"not a valid Volume archive"
        bad = begin(c, "bad-begin", "volume_backup", malformed)
        upload_chunk(c, bad, 0, malformed, "bad-chunk")
        mutate(c, "artifact_apply", "bad-seal", action="commit", artifact_id=bad)
        original = call(c, "volume_apply", action="import", name=prefix + "-bad",
                        size_gib=1, artifact_id=bad, idempotency_key=prefix + "-bad-import")
        bad_result = c.poll_operation(original["operation_id"], seconds=90)
        assert bad_result["state"] == "FAILED" and not bad_result.get("native_operation_id"), bad_result
        assert "bw-vol-" + original["operation_id"] not in native_inventory(project)[2]
        mutate(c, "artifact_apply", "bad-delete", action="delete", artifact_id=bad)
        print("PR268_INSTALLED_INVALID_ARCHIVE_REFUSALS=PASS", flush=True)
        mutate(c, "volume_apply", "empty-file", action="file_create", volume_id=copy,
               file={"path": "/empty"})
        assert read(c, copy, "/empty")["sha256"] == empty_digest
        empty = mutate(c, "volume_apply", "empty-export", action="file_export", volume_id=copy,
                       file={"path": "/empty"})
        assert archive(c, empty, kind="file")["size"] == 0
        mutate(c, "volume_apply", "empty-import", action="file_import", volume_id=restored,
               artifact_id=empty, file={"path": "/empty-copy"})
        assert read(c, restored, "/empty-copy")["sha256"] == empty_digest
        mutate(c, "artifact_apply", "empty-delete", action="delete", artifact_id=empty)
        print("PR268_INSTALLED_EMPTY_FILE_ROUNDTRIP=PASS", flush=True)
        # An intentionally incomplete staged upload survives a normal restart.
        # The first acknowledged range is immutable; finish only the remaining ranges.
        staged = begin(c, "large-begin", "file", large)
        upload_chunk(c, staged, 0, large[:65536], "large-chunk-0")
        open_stage = call(c, "artifact_read", mode="detail", artifact_id=staged)["artifacts"][0]
        assert open_stage["state"] == "OPEN" and open_stage["verified_bytes"] == 65536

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
        open_stage = call(c, "artifact_read", mode="detail", artifact_id=staged)["artifacts"][0]
        assert open_stage["state"] == "OPEN" and open_stage["verified_bytes"] == 65536
        for offset in range(65536, len(large), 65536):
            upload_chunk(c, staged, offset, large[offset:offset + 65536], "large-chunk-" + str(offset))
        mutate(c, "artifact_apply", "large-seal", action="commit", artifact_id=staged)
        mutate(c, "volume_apply", "large-import", action="file_import", volume_id=copy,
               artifact_id=staged, file={"path": "/large.bin"})
        assert read(c, copy, "/large.bin")["sha256"] == large_digest
        exported = mutate(c, "volume_apply", "large-export", action="file_export", volume_id=copy,
                          file={"path": "/large.bin"})
        meta = archive(c, exported, kind="file")
        assert meta["size"] == len(large) and meta["sha256"] == large_digest
        if named_zstd:
            # Reuse this independently authorized existing fixture connection
            # and its exact sealed file. No new credential or native mutation.
            from bob_artifact import receive, target
            root = Path(__file__).resolve().parents[1]
            commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"],
                                             text=True, timeout=30).strip()
            expected = target(project, commit, exported, len(large), large_digest)
            with tempfile.TemporaryDirectory(prefix="bw-bob-handoff-") as work:
                with LoopbackMCP(token=credential, allow_mutations=False, timeout=60) as recipient:
                    delivered = receive(recipient, Path(work)/"copy", expected)
                assert delivered["verdict"] == "PASS", delivered
                assert Path(delivered["file"]["path"]).read_bytes() == large
            print("BOB_INSTALLED_ARTIFACT_RECIPIENT=PASS", exported, len(large), flush=True)
        mutate(c, "volume_apply", "large-copy", action="file_import", volume_id=restored,
               artifact_id=exported, file={"path": "/large-copy.bin"})
        assert read(c, restored, "/large-copy.bin")["sha256"] == large_digest
        for key, artifact in (("large-staged", staged), ("large-export", exported)):
            mutate(c, "artifact_apply", key + "-delete", action="delete", artifact_id=artifact)
        print("PR268_INSTALLED_STAGED_RESTART_AND_FILE_TRANSFER=PASS", len(large), flush=True)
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
            guest("guest-write", "import os;from pathlib import Path;p=Path('/mnt/pr268/user.txt');p.write_text('mapped fixture');os.chown(p,1234,1234);os.chmod(p,0o640);s=p.stat();assert (s.st_uid,s.st_gid,s.st_mode&0o777)==(1234,1234,0o640);os.setxattr(p,'user.pr268',b'fixture');os.link(p,p.with_name('hard.txt'));os.symlink('user.txt',p.with_name('link.txt'))")
            mutate(c, "box_stop", "stop", box_id=box)
            mutate(c, "volume_apply", "detach", action="detach", volume_id=restored, box_id=box)
            assert read(c, restored, "/user.txt")["sha256"] == hashlib.sha256(b"mapped fixture").hexdigest()
            migrated = mutate(c, "volume_apply", "mapped-export", action="export", volume_id=restored)
            mapped = mutate(c, "volume_apply", "mapped-import", action="import", name=prefix + "-mapped",
                            artifact_id=migrated, size_gib=2)
            mutate(c, "volume_apply", "mapped-attach", action="attach", volume_id=mapped, box_id=box, path=mount)
            mutate(c, "box_start", "mapped-start", box_id=box)
            guest("mapped-guest", "import os;from pathlib import Path;p=Path('/mnt/pr268/user.txt');s=p.stat();print('fixture owner and mode',s.st_uid,s.st_gid,oct(s.st_mode&0o777));assert p.read_text()=='mapped fixture','content mismatch';assert (s.st_uid,s.st_gid,s.st_mode&0o777)==(1234,1234,0o640),'owner or mode mismatch'")
            guest("mapped-metadata", "import os;from pathlib import Path;p=Path('/mnt/pr268/user.txt');assert os.getxattr(p,'user.pr268')==b'fixture';assert p.stat().st_ino==p.with_name('hard.txt').stat().st_ino;assert os.readlink(p.with_name('link.txt'))=='user.txt';assert p.with_name('link.txt').read_text()=='mapped fixture'")
            print("PR268_INSTALLED_LINK_XATTR_ROUNDTRIP=PASS", flush=True)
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
    parser.add_argument("--named-zstd", action="store_true", help="temporarily select zstd on the isolated native host")
    args = parser.parse_args()
    run(args.project, args.receipt, args.image, not args.without_attachment, args.named_zstd)
