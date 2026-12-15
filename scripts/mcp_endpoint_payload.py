#!/usr/bin/env python3
"""Reusable Linux loopback payload oracle. No MCP, Incus or credential access."""
from __future__ import annotations

import array
import json
import os
from pathlib import Path
import socket
import stat
import sys
import threading

PAIRS = (("tcp", "tcp", False), ("udp", "udp", False),
         ("unix", "unix", False), ("unix", "unix", True),
         ("tcp", "unix", False), ("unix", "tcp", False),
         ("unix", "udp", False), ("tcp", "udp", False))
REQUEST, RESPONSE = b"bw-accept-client", b"bw-accept-server"
MESSAGES = (b"one-0001", b"two-0002")
FD_REQUEST = b"fd?"
FD_RESPONSE = b"fd!"


def address(kind, target):
    if kind == "unix":
        return "\0" + target[1:] if target.startswith("@") else target
    if kind not in ("tcp", "udp"):
        raise ValueError("unsupported socket type")
    return ("127.0.0.1", int(target))


def sock(kind):
    if kind not in ("unix", "tcp", "udp"):
        raise ValueError("unsupported socket type")
    return socket.socket(socket.AF_UNIX if kind == "unix" else socket.AF_INET,
                         socket.SOCK_DGRAM if kind == "udp" else socket.SOCK_STREAM)


def exact(s, length):
    result = bytearray()
    while len(result) < length:
        chunk = s.recv(length - len(result))
        if not chunk:
            raise ValueError("short stream")
        result.extend(chunk)
    return bytes(result)


def receive_right(s, prefix):
    size = array.array("i").itemsize
    data, anc, flags, _ = s.recvmsg(len(prefix), socket.CMSG_SPACE(size * 4),
                                  getattr(socket, "MSG_CMSG_CLOEXEC", 0))
    descriptors = []
    try:
        for level, kind, raw in anc:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                values = array.array("i")
                values.frombytes(raw[:len(raw) - len(raw) % size])
                descriptors.extend(values)
        if (flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)) or len(descriptors) != 1:
            raise ValueError("expected exactly one descriptor")
        if data + exact(s, len(prefix) - len(data)) != prefix:
            raise ValueError("incorrect descriptor marker")
        return descriptors.pop()
    finally:
        for fd in descriptors:
            os.close(fd)


def send_right(s, prefix, content):
    fd = os.memfd_create("bw-acceptance")
    try:
        os.write(fd, content)
        count = s.sendmsg([prefix], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))])
        if count != len(prefix):
            raise ValueError("short descriptor marker")
    finally:
        os.close(fd)


def verify_content(fd, expected):
    try:
        if os.pread(fd, len(expected) + 1, 0) != expected:
            raise ValueError("descriptor content mismatch")
    finally:
        os.close(fd)


def probe(kind, target, *, fd=False, datagrams=False):
    if fd and kind != "unix" or datagrams and kind != "udp":
        raise ValueError("incompatible payload oracle")
    with sock(kind) as s:
        s.settimeout(4)
        s.connect(address(kind, target))
        for data in MESSAGES:
            s.sendall(data)
            expected = b"echo:" + data
            got = s.recv(65536) if kind == "udp" else exact(s, len(expected))
            if got != expected:
                raise ValueError("incorrect echo")
        if datagrams:
            s.send(b"first")
            s.send(b"second")
            if {s.recv(65536), s.recv(65536)} != {b"echo:first", b"echo:second"}:
                raise ValueError("datagram boundaries changed")
    if fd:
        with sock(kind) as s:
            s.settimeout(4)
            s.connect(address(kind, target))
            send_right(s, FD_REQUEST, REQUEST)
            verify_content(receive_right(s, FD_RESPONSE), RESPONSE)
    return {"payload": "PASS", "fd": fd, "datagrams": datagrams}


def serve_connection(c, kind):
    with c:
        c.settimeout(4)
        if kind == "unix":
            # Peek at the first bytes without consuming ancillary data.
            marker = c.recv(3, socket.MSG_PEEK | socket.MSG_WAITALL)
            if marker == FD_REQUEST:
                verify_content(receive_right(c, FD_REQUEST), REQUEST)
                send_right(c, FD_RESPONSE, RESPONSE)
                return
        while True:
            first = c.recv(1)
            if not first:
                return
            data = first + exact(c, len(MESSAGES[0]) - 1)
            if data not in MESSAGES:
                raise ValueError("unexpected test message")
            c.sendall(b"echo:" + data)


def serve(listener, kind):
    while True:
        if kind == "udp":
            data, peer = listener.recvfrom(65536)
            listener.sendto(b"echo:" + data, peer)
        else:
            c, _ = listener.accept()
            try:
                serve_connection(c, kind)
            except (OSError, ValueError):
                # A failed client receives no successful FD witness.
                continue


def listen(kind, target):
    s = sock(kind)
    try:
        s.bind(address(kind, target))
        if kind != "udp":
            s.listen(8)
        return s
    except BaseException:
        s.close()
        raise


def socket_identity(path):
    s = os.lstat(path)
    if not stat.S_ISSOCK(s.st_mode):
        raise ValueError("not a socket")
    return {"device": s.st_dev, "inode": s.st_ino, "ctime_ns": s.st_ctime_ns,
            "mode": stat.S_IMODE(s.st_mode), "uid": s.st_uid, "gid": s.st_gid}


def guest_server(root):
    # This directory must be created exclusively by the caller for this run.
    root = Path(root)
    if not root.is_dir() or not root.name.startswith("bw-accept-"):
        raise ValueError("invalid test directory")
    targets = {"tcp": ("tcp", 0), "udp": ("udp", 0),
               "pathname": ("unix", str(root / "echo.sock")),
               "abstract": ("unix", "@" + root.name)}
    sockets = []
    result = {}
    for name, (kind, target) in targets.items():
        s = listen(kind, target)
        sockets.append(s)
        if name == "pathname":
            os.chmod(target, 0o660)
        result[name] = {"type": kind, **({"path": target} if kind == "unix" else {"port": s.getsockname()[1]})}
        threading.Thread(target=serve, args=(s, kind), daemon=True).start()
    with (root / "ready.json").open("x") as stream:
        json.dump(result, stream)
    threading.Event().wait()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "serve":
        raise SystemExit("usage: mcp_endpoint_payload.py serve DIRECTORY")
    guest_server(sys.argv[2])
