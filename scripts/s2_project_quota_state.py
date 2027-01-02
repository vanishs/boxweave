#!/usr/bin/env python3
"""Read-only ext4/XFS project-quota state for the disposable S2 quota lab.

Prints KEY=VALUE lines for the project that owns PATH. Requires enough
privilege for FS_IOC_FSGETXATTR and quotactl. This is not a product entry
point and does not change quota limits.
"""
from __future__ import annotations

import ctypes
import fcntl
import os
import struct
import subprocess
import sys

FS_IOC_FSGETXATTR = 0x801C581F
PRJQUOTA = 2
Q_GETQUOTA = 0x800007
QIF_DQBLKSIZE = 1024


class Dqblk(ctypes.Structure):
    _fields_ = [
        ("dqb_bhardlimit", ctypes.c_uint64),
        ("dqb_bsoftlimit", ctypes.c_uint64),
        ("dqb_curspace", ctypes.c_uint64),
        ("dqb_ihardlimit", ctypes.c_uint64),
        ("dqb_isoftlimit", ctypes.c_uint64),
        ("dqb_curinodes", ctypes.c_uint64),
        ("dqb_btime", ctypes.c_uint64),
        ("dqb_itime", ctypes.c_uint64),
        ("dqb_valid", ctypes.c_uint32),
    ]


def qcmd(cmd: int, typ: int) -> int:
    return (cmd << 8) | (typ & 0xFF)


def hard_limit_bytes(raw: int) -> int:
    if raw <= 0:
        raise ValueError("project quota hard limit is unset")
    # Linux Q_GETQUOTA reports block limits in 1024-byte units.
    return raw * QIF_DQBLKSIZE


def project_id(path: str) -> int:
    fd = os.open(path, os.O_RDONLY)
    try:
        buf = bytearray(28)
        fcntl.ioctl(fd, FS_IOC_FSGETXATTR, buf)
    finally:
        os.close(fd)
    return struct.unpack_from("I", buf, 12)[0]


def backing_device(path: str) -> str:
    source = subprocess.check_output(
        ["findmnt", "-n", "--nofsroot", "-o", "SOURCE", "--target", path],
        text=True,
    ).strip()
    if not source:
        raise RuntimeError("project quota path has no backing device")
    return source


def read_quota(path: str) -> dict[str, int]:
    projid = project_id(path)
    if projid <= 0:
        raise RuntimeError("path is not on a project quota")
    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    dq = Dqblk()
    rc = libc.quotactl(
        qcmd(Q_GETQUOTA, PRJQUOTA),
        backing_device(path).encode(),
        projid,
        ctypes.byref(dq),
    )
    if rc != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), path)
    return {
        "PROJECT_ID": projid,
        "USED_BYTES": int(dq.dqb_curspace),
        "HARD_LIMIT_BYTES": hard_limit_bytes(int(dq.dqb_bhardlimit)),
        "RAW_HARD_LIMIT": int(dq.dqb_bhardlimit),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: s2_project_quota_state.py PATH", file=sys.stderr)
        return 2
    state = read_quota(argv[1])
    for key in ("PROJECT_ID", "USED_BYTES", "HARD_LIMIT_BYTES", "RAW_HARD_LIMIT"):
        print(f"{key}={state[key]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
