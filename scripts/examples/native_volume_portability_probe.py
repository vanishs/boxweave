#!/usr/bin/env python3
"""Opt-in native feasibility witness for a fresh disposable restricted Incus lab.

No BoxWeave runtime integration. Never accept a caller archive or extract an
archive to the controller filesystem. The fixed fixture deliberately contains
only ordinary directories and one small regular file. No production use.
"""
import argparse
import datetime
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-lab", action="store_true", required=True)
    parser.add_argument("--pool", default="default")
    args = parser.parse_args()
    if os.geteuid() == 0:
        raise SystemExit("Run as the dedicated restricted native lab user")
    project = f"user-{os.getuid()}"
    pool = args.pool
    env = dict(os.environ, INCUS_SOCKET="/var/lib/incus/unix.socket.user")

    def incus(*argv):
        result = subprocess.run(
            ["incus", *argv], env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, text=True,
            timeout=60,
        )
        return result.stdout

    def query(path):
        return json.loads(incus("query", f"{path}?project={project}"))

    projects = json.loads(incus("project", "list", "--format", "json"))
    assert len(projects) == 1 and projects[0]["name"] == project
    config = projects[0]["config"]
    assert all(config.get(key) == value for key, value in {
        "restricted": "true", "features.storage.volumes": "true",
        "restricted.backups": "allow", "restricted.snapshots": "allow",
        "restricted.devices.disk": "managed",
    }.items())
    pools = json.loads(incus("storage", "list", "--format", "json"))
    assert any(p["name"] == pool and p["driver"] == "dir" for p in pools)
    assert not json.loads(incus("storage", "volume", "list", pool, "--format", "json"))
    assert not json.loads(incus("list", "--format", "json"))
    version = incus("version")
    assert "Server version: 7.7" in version
    base = Path(tempfile.mkdtemp(prefix="bw-volume-probe-", dir=Path.home()))
    print(f"Private fixture: {base}", flush=True)
    source_id, target_id = uuid.uuid4().hex, uuid.uuid4().hex
    src, dst = f"bw-vol-{source_id}", f"bw-vol-{target_id}"
    raw = f"p2-raw-{uuid.uuid4().hex}"
    original, normalized, roundtrip = (base / n for n in ("source.tar.gz", "normalized.tar.gz", "roundtrip.tar.gz"))
    data = base / "data.txt"
    entries = ["backup/volume", "backup/volume/sample", "backup/volume/sample/data.txt"]

    def observe(name):
        return query(f"/1.0/storage-pools/{pool}/volumes/custom/{name}")

    def export(name, filename):
        incus("storage", "volume", "export", pool, name, str(filename), "--volume-only", "--compression=gzip")

    def snapshots(name):
        return json.loads(incus("storage", "volume", "snapshot", "list", pool, name, "--format", "json"))

    incus("storage", "volume", "create", pool, src, "size=1GiB", f"user.boxweave.volume={source_id}")
    data.write_bytes(b"p2-old\n")
    incus("storage", "volume", "file", "push", "--create-dirs", "--mode=0640", "--uid=1000", "--gid=1000", str(data), pool, f"{src}/sample/data.txt")
    incus("storage", "volume", "snapshot", "create", pool, src, "prior")
    data.write_bytes(b"p2-current\n")
    incus("storage", "volume", "file", "push", "--mode=0640", "--uid=1000", "--gid=1000", str(data), pool, f"{src}/sample/data.txt")
    before = observe(src)
    assert before["used_by"] == [] and before["content_type"] == "filesystem"
    export(src, original)
    assert len(snapshots(src)) == 1
    assert query(f"/1.0/storage-pools/{pool}/volumes/custom/{src}/backups") == []
    with tarfile.open(original, "r:gz") as archive:
        assert archive.getnames() == ["backup/index.yaml", *entries]
        assert archive.getmember(entries[-1]).size == len(data.read_bytes())
        assert archive.extractfile(entries[-1]).read() == data.read_bytes()

    # The known-good native fixture is intentionally imported raw only into
    # this disposable native lab to witness retained source identity.
    incus("storage", "volume", "import", pool, str(original), raw)
    retained = observe(raw)
    assert retained["config"]["user.boxweave.volume"] == source_id
    assert retained["created_at"] == before["created_at"]
    print("PASS raw native import retains source marker and creation time")

    # Fixture-only projection: generate all native config from the target.
    # A production parser must handle complete validation, ownership mapping,
    # links, xattrs, sparse data, limits and durable recovery independently.
    metadata = {
        "name": dst, "backend": "dir", "pool": pool, "optimized": False,
        "optimized_header": False, "type": "custom",
        "config": {"volume": {
            "name": dst, "type": "custom", "project": project,
            "content_type": "filesystem", "used_by": [],
            "description": "BoxWeave native portability fixture",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
            "config": {"size": "1GiB", "user.boxweave.volume": target_id},
        }},
    }
    with tarfile.open(original, "r:gz") as source, tarfile.open(normalized, "x:gz", format=tarfile.PAX_FORMAT) as target:
        info = tarfile.TarInfo("backup/index.yaml")
        payload = json.dumps(metadata).encode()
        info.size, info.mode = len(payload), 0o644
        target.addfile(info, io.BytesIO(payload))
        for name in entries:
            old = source.getmember(name)
            assert old.isdir() or old.isreg()
            info = tarfile.TarInfo(name)
            info.type, info.size, info.mode = old.type, old.size, old.mode
            info.uid, info.gid, info.mtime = old.uid, old.gid, old.mtime
            target.addfile(info, source.extractfile(old) if old.isreg() else None)

    incus("storage", "volume", "import", pool, str(normalized), dst)
    after = observe(dst)
    assert after["name"] == dst and after["project"] == project
    assert after["config"]["user.boxweave.volume"] == target_id
    assert after["config"]["size"] == "1GiB"
    assert after["created_at"] != before["created_at"]
    assert after["content_type"] == "filesystem" and after["used_by"] == []
    assert snapshots(dst) == []
    export(dst, roundtrip)
    with tarfile.open(original) as source, tarfile.open(roundtrip) as target:
        assert target.getnames() == ["backup/index.yaml", *entries]
        for name in entries:
            a, b = source.getmember(name), target.getmember(name)
            assert (a.type, a.uid, a.gid, a.mode) == (b.type, b.uid, b.gid, b.mode)
            if a.isreg():
                assert source.extractfile(a).read() == target.extractfile(b).read()
    try:
        incus("storage", "volume", "import", pool, str(normalized), dst)
    except subprocess.CalledProcessError as exc:
        assert "already exists" in exc.stderr
    else:
        raise AssertionError("same-name restore unexpectedly accepted")
    assert observe(dst) == after
    assert observe(src) == before and len(snapshots(src)) == 1
    print("PASS regenerated identity, data/UID/GID/mode, detached target, no overwrite")
    # Cleanup only after all evidence above passed, and only exact fixture names.
    incus("storage", "volume", "delete", pool, raw)
    incus("storage", "volume", "delete", pool, dst)
    incus("storage", "volume", "snapshot", "delete", pool, src, "prior")
    incus("storage", "volume", "delete", pool, src)
    assert json.loads(incus("storage", "volume", "list", pool, "--format", "json")) == []
    shutil.rmtree(base)
    print("PASS exact fixture cleanup")


if __name__ == "__main__":
    main()
