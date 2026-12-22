#!/usr/bin/env python3
"""Offline nested Incus bootstrap for the A7 child on an ordinary-LAN parent.

The surviving parent was installed with reviewed exit s25s6host. Guest public
apt is therefore unavailable. This helper copies the parent's already-fetched
package cache and exported Ubuntu image into the child, installs the same
nested-host packages, and completes the remaining nested bootstrap steps.
It does not change parent firewall policy or reboot any host.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tarfile
import time
from pathlib import Path

RECEIPT = Path("/root/pr333/a7p.receipt")
NAME = "pr333-a7-child"
PROJECT = "user-1001"
WORK = Path("/root/pr333/a7-offline")
CHILD_WORK = "/root/pr333/offline"
SETUP_REMAINDER = r"""
set -eu
test "$(id -u)" = 0
test ! -e /var/lib/incus
test ! -e /var/lib/boxweave
test ! -e /usr/local/bin/boxweave
. /etc/os-release
test "$ID" = ubuntu && test "$VERSION_ID" = 24.04
test "$(ps -p 1 -o comm=)" = systemd
export DEBIAN_FRONTEND=noninteractive
umask 022
test -d /root/pr333/offline/debs
dpkg -i /root/pr333/offline/debs/*.deb || true
apt-get install -y --no-install-recommends --no-download \
  ca-certificates curl gpg git openssl iproute2 python3 nftables conntrack \
  dnsmasq-base zstd build-essential incus incus-client incus-base
systemctl start incus.service
incus version
test -S /var/lib/incus/unix.socket
test -z "$(incus list --all-projects --format csv -c n)"
incus admin init --auto --storage-backend=dir
test -S /var/lib/incus/unix.socket.user
test ! -e /var/lib/boxweave
getent passwd boxweave >/dev/null && {
  echo "boxweave account already exists" >&2
  exit 1
}
mkdir -m 0755 /var/lib/boxweave
mkdir -m 0711 /var/lib/boxweave/maintenance /var/lib/boxweave/upgrade
useradd --create-home --home-dir /var/lib/boxweave/home --gid incus --shell /usr/sbin/nologin boxweave
chmod 0700 /var/lib/boxweave/home
uid="$(id -u boxweave)"
project="user-$uid"
runuser -u boxweave -- incus project list >/dev/null
incus project show "$project" >/dev/null
test "$(incus project get "$project" restricted)" = true
bridge="incusbr-$uid"
incus network show "$bridge" >/dev/null
echo "PR333_NESTED_HOST_SETUP=PASS project=$project bridge=$bridge incus=$(incus version | awk '/Server version/{print $3}')"
ip -br addr
ip route
"""
IMAGE_IMPORT = r"""
set -eu
test "$(id -u)" = 0
PROJECT=user-1001
incus project show "$PROJECT" >/dev/null
test -f /root/pr333/offline/ubuntu-image.tar.gz
if incus image info boxweave-ubuntu-24.04 --project "$PROJECT" >/dev/null 2>&1; then
  echo "PR333_DEFAULT_IMAGE=REUSED"
else
  incus image import /root/pr333/offline/ubuntu-image.tar.gz --project "$PROJECT" --alias boxweave-ubuntu-24.04
fi
incus image info boxweave-ubuntu-24.04 --project "$PROJECT" | awk '/Fingerprint:/{print}'
echo "PR333_DEFAULT_IMAGE=PASS"
"""


def run(argv: list[str], timeout: int = 120) -> str:
    done = subprocess.run(argv, check=True, capture_output=True, text=True, timeout=timeout)
    return done.stdout


def incus(*args: str, timeout: int = 120) -> str:
    return run(["incus", "--project", PROJECT, *args], timeout=timeout)


def child_name() -> str:
    listed = incus("list", "--format", "csv", "-c", "n")
    names = {line.strip() for line in listed.splitlines() if line.strip()}
    if NAME not in names:
        raise SystemExit("child instance missing")
    return NAME


def pack() -> tuple[Path, Path]:
    WORK.mkdir(mode=0o700, parents=True, exist_ok=True)
    debs = WORK / "debs"
    debs.mkdir(mode=0o700, exist_ok=True)
    env = os.environ.copy()
    env["DEBIAN_FRONTEND"] = "noninteractive"
    subprocess.run(
        [
            "apt-get",
            "install",
            "-y",
            "--download-only",
            "--reinstall",
            "-o",
            f"Dir::Cache::archives={debs}",
            "ca-certificates",
            "curl",
            "gpg",
            "git",
            "openssl",
            "iproute2",
            "python3",
            "nftables",
            "conntrack",
            "dnsmasq-base",
            "zstd",
            "build-essential",
            "incus",
            "incus-client",
            "incus-base",
        ],
        check=True,
        env=env,
        timeout=180,
    )
    archives = list(Path("/var/cache/apt/archives").glob("*.deb"))
    for src in archives:
        dest = debs / src.name
        if not dest.exists():
            dest.write_bytes(src.read_bytes())
    bundle = WORK / "debs.tar"
    if bundle.exists():
        bundle.unlink()
    with tarfile.open(bundle, "w") as tar:
        tar.add(debs, arcname="debs")
    image = WORK / "ubuntu-image.tar.gz"
    if not image.exists():
        fingerprint = ""
        aliases = incus("image", "alias", "list", "--format", "csv")
        for line in aliases.splitlines():
            parts = line.split(",")
            if parts and parts[0] == "boxweave-ubuntu-24.04":
                fingerprint = parts[1]
                break
        if not fingerprint:
            rows = incus("image", "list", "--format", "csv", "-c", "f")
            fingerprint = rows.splitlines()[0].strip()
        if not fingerprint:
            raise SystemExit("parent image fingerprint missing")
        print("EXPORT", fingerprint, flush=True)
        incus("image", "export", fingerprint, str(WORK / "ubuntu-image"), timeout=300)
        exported = WORK / "ubuntu-image.tar.gz"
        if not exported.exists():
            candidates = list(WORK.glob("ubuntu-image*"))
            if not candidates:
                raise SystemExit("image export produced no file")
            if candidates[0] != exported:
                candidates[0].rename(exported)
    print("DEB_TAR", bundle, bundle.stat().st_size, hashlib.sha256(bundle.read_bytes()).hexdigest(), flush=True)
    print("IMAGE", image, image.stat().st_size, hashlib.sha256(image.read_bytes()).hexdigest(), flush=True)
    return bundle, image


def push(src: Path, dest: str) -> None:
    incus("file", "push", str(src), f"{NAME}{dest}", timeout=300)
    remote = incus("exec", NAME, "--", "sha256sum", dest)
    local = hashlib.sha256(src.read_bytes()).hexdigest()
    print("PUSH", dest, remote.strip(), flush=True)
    if local not in remote:
        raise SystemExit(f"digest mismatch for {dest}")


def exec_child(script: str, timeout: int = 600) -> str:
    done = subprocess.run(
        ["incus", "--project", PROJECT, "exec", NAME, "--", "/bin/sh", "-c", script],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    if done.returncode != 0:
        raise SystemExit(f"child exec failed rc={done.returncode}")
    return done.stdout


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-surviving-parent"]:
        raise SystemExit("usage: pr333_bb2f_a7_child_offline_setup.py --exact-surviving-parent")
    child_name()
    bundle, image = pack()
    exec_child("mkdir -p /root/pr333/offline && chmod 0700 /root/pr333 /root/pr333/offline")
    push(bundle, f"{CHILD_WORK}/debs.tar")
    push(image, f"{CHILD_WORK}/ubuntu-image.tar.gz")
    exec_child(f"tar -C {CHILD_WORK} -xf {CHILD_WORK}/debs.tar && ls {CHILD_WORK}/debs | wc -l")
    out = exec_child(SETUP_REMAINDER, timeout=600)
    if "PR333_NESTED_HOST_SETUP=PASS" not in out:
        raise SystemExit("child nested host setup failed")
    # Image import uses the child's new Incus after bootstrap.
    time.sleep(1)
    imported = exec_child(IMAGE_IMPORT, timeout=300)
    if "PR333_DEFAULT_IMAGE=" not in imported:
        raise SystemExit("child image import failed")
    print("PR333_A7_CHILD_OFFLINE_SETUP=PASS", flush=True)


if __name__ == "__main__":
    main()
