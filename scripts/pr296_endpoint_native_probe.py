#!/usr/bin/env python3
"""Disposable Incus 7.7 native endpoint probes; never target a managed BW Project."""
import array
import json
import os
import pathlib
import socket
import stat
import subprocess
import sys
import tempfile
import time

PROJECT = "pr296-p0-native"
BOX = "endpoint-fixture"
IMAGE_PROJECT = "user-1001"
IMAGE = "39a353ac5c849ea8c39dc45e6eeb04357c515c4360e8f3938e2d0b3f2904f9e0"
EXPECTED_HOST = "pr293-recursive-fresh-lab"
SERVER = r'''
import array, os, socket, struct, sys
kind, name, mode = sys.argv[1:]
addr = ("127.0.0.1", int(name)) if kind != "unix" else ("\0"+name[1:] if name.startswith("@") else name)
s = socket.socket(socket.AF_UNIX if kind == "unix" else socket.AF_INET, socket.SOCK_DGRAM if kind == "udp" else socket.SOCK_STREAM)
s.bind(addr)
if kind == "unix" and not name.startswith("@"):
    os.chmod(name, 0o666)
if kind != "udp":
    s.listen(8)
print("READY", flush=True)
while True:
    if kind == "udp":
        data, peer = s.recvfrom(65536)
        s.sendto(b"echo:"+data, peer)
        continue
    c, _ = s.accept()
    with c:
        if mode == "fd":
            data, anc, flags, _ = c.recvmsg(1024, socket.CMSG_SPACE(4))
            fds = array.array("i")
            for level, typ, value in anc:
                if level == socket.SOL_SOCKET and typ == socket.SCM_RIGHTS:
                    fds.frombytes(value[:4])
            assert len(fds) == 1
            fd = fds[0]
            assert os.pread(fd, 20, 0) == b"client-fd"
            os.close(fd)
            back = os.memfd_create("server-fd")
            os.write(back, b"server-fd")
            cred = struct.unpack("3i", c.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            c.sendmsg([str(cred).encode()], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i",[back]))])
            os.close(back)
        else:
            while True:
                data = c.recv(65536)
                if not data:
                    break
                c.sendall(b"echo:"+data)
'''

def call(*args, check=True):
    p = subprocess.run(["incus", *args], text=True, capture_output=True, timeout=120)
    if check and p.returncode:
        raise RuntimeError(f"{args}: {p.stderr.strip()}")
    return p

def guest(*args, check=True):
    return call("exec", BOX, "--project", PROJECT, "--", *args, check=check)

def device(action, name, *args, check=True):
    return call("config", "device", action, BOX, name, *args, "--project", PROJECT, check=check)

def address(kind, name):
    if kind == "unix":
        return "\0" + name[1:] if name.startswith("@") else name
    return ("127.0.0.1", int(name))

def endpoint(kind, name):
    return f"{kind}:{name}" if kind == "unix" else f"{kind}:127.0.0.1:{name}"

def free_port(kind):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM if kind == "udp" else socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return str(s.getsockname()[1])

def connect(kind, name):
    s = socket.socket(socket.AF_UNIX if kind == "unix" else socket.AF_INET, socket.SOCK_DGRAM if kind == "udp" else socket.SOCK_STREAM)
    s.settimeout(3)
    s.connect(address(kind, name))
    return s

def emit(**data):
    print(json.dumps(data, sort_keys=True), flush=True)

def server(kind, name, mode):
    p = subprocess.Popen(["incus","exec",BOX,"--project",PROJECT,"--","python3","-u","-c",SERVER,kind,name,mode], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    import select
    if not select.select([p.stdout], [], [], 15)[0] or p.stdout.readline().strip() != "READY":
        p.terminate()
        raise RuntimeError("server did not start")
    return p

def run_case(root, index, listen, target, abstract=False, fd=False):
    local = str(root / f"l{index}.sock") if listen == "unix" else free_port(listen)
    remote = ("@bw296-"+str(index) if abstract else f"/tmp/bw296-{index}.sock") if target == "unix" else str(27000+index)
    name = f"probe-{index}"
    result = dict(case=f"{listen}->{target}", abstract_target=abstract, fd=fd)
    p = None
    added = False
    try:
        p = server(target, remote, "fd" if fd else "echo")
        opts = ["proxy","bind=host",f"listen={endpoint(listen,local)}",f"connect={endpoint(target,remote)}","nat=false"]
        if listen == "unix":
            opts += ["uid=0","gid=0","mode=0660"]
        device("add", name, *opts)
        added = True
        if listen == "unix":
            st = os.lstat(local)
            result["listener_mode"] = oct(stat.S_IMODE(st.st_mode))
            result["listener_uid_gid"] = [st.st_uid,st.st_gid]
            assert stat.S_ISSOCK(st.st_mode) and stat.S_IMODE(st.st_mode)==0o660
        with connect(listen,local) as c:
            if fd:
                f = os.memfd_create("client")
                try:
                    os.write(f,b"client-fd")
                    c.sendmsg([b"fd"],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array("i",[f]))])
                    msg, anc, flags, _ = c.recvmsg(1024,socket.CMSG_SPACE(4))
                    fds=array.array("i")
                    for lev, typ, val in anc:
                        if lev == socket.SOL_SOCKET and typ == socket.SCM_RIGHTS:
                            fds.frombytes(val[:4])
                    assert len(fds)==1
                    try:
                        assert os.pread(fds[0],20,0)==b"server-fd"
                    finally:
                        os.close(fds[0])
                    result["server_observed_peercred"] = msg.decode()
                finally:
                    os.close(f)
            else:
                for msg in (b"one", b"two-two"):
                    c.sendall(msg)
                    expected=b"echo:"+msg
                    got=c.recv(65536)
                    if listen != "udp":
                        while len(got)<len(expected):
                            chunk=c.recv(65536)
                            if not chunk:
                                break
                            got+=chunk
                    assert got==expected, repr(got)
        result["payload"]="PASS"
        if listen == "udp" and target == "udp":
            with connect(listen,local) as c:
                c.send(b"first")
                c.send(b"second")
                assert {c.recv(65536),c.recv(65536)}=={b"echo:first",b"echo:second"}
            result["datagram_boundaries"]="PASS"
    except Exception as e:
        result["payload"]="FAIL"
        result["error"]=str(e)
    finally:
        if added:
            result["remove_rc"]=device("remove",name,check=False).returncode
            if listen=="unix":
                result["listener_absent_after_remove"]=not os.path.lexists(local)
        if p is not None:
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
    emit(**result)

def main():
    assert socket.gethostname() == EXPECTED_HOST
    assert all(x["name"] != PROJECT for x in json.loads(call("project","list","--format=json").stdout))
    emit(version=call("version").stdout.strip(), apparmor=pathlib.Path("/proc/self/attr/current").read_text().strip())
    root = pathlib.Path(tempfile.mkdtemp(prefix="bw296-", dir="/run"))
    created=False
    try:
        call("project","create",PROJECT,"-c","restricted=true","-c","restricted.devices.proxy=allow")
        created=True
        call("profile","device","add","default","root","disk","pool=default","path=/","--project",PROJECT)
        with tempfile.TemporaryDirectory(prefix="bw296-image-") as tmp:
            call("image","export",IMAGE,tmp,"--project",IMAGE_PROJECT)
            files = sorted(pathlib.Path(tmp).iterdir(), key=lambda p: (not p.name.startswith("meta-"), p.name))
            assert 1 <= len(files) <= 2 and all(p.is_file() for p in files), files
            call("image","import",*(str(p) for p in files),"--project",PROJECT)
            emit(image_import=[p.name for p in files])
        call("launch",IMAGE,BOX,"--project",PROJECT)
        for attempt in range(20):
            if guest("python3","-V",check=False).returncode==0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("guest Python unavailable")
        emit(project=PROJECT, config=call("project","show",PROJECT).stdout, guest_apparmor=guest("cat","/proc/self/attr/current").stdout.strip(), guest_uid_map=guest("cat","/proc/self/uid_map").stdout.strip())
        for i,(l,t) in enumerate((("tcp","tcp"),("udp","udp"),("unix","unix"),("tcp","unix"),("unix","tcp"),("udp","unix"),("unix","udp"),("tcp","udp"),("udp","tcp"))):
            run_case(root,i,l,t)
        run_case(root,10,"unix","unix",abstract=True)
        run_case(root,11,"unix","unix",fd=True)
        name="lifecycle"
        listener=str(root/"life.sock")
        device("add",name,"proxy","bind=host","listen=unix:"+listener,"connect=unix:/tmp/bw296-life.sock","mode=0660")
        before=stat.S_ISSOCK(os.lstat(listener).st_mode)
        call("stop",BOX,"--project",PROJECT)
        stopped=not os.path.lexists(listener)
        call("start",BOX,"--project",PROJECT)
        started=stat.S_ISSOCK(os.lstat(listener).st_mode)
        call("delete",BOX,"--force","--project",PROJECT)
        emit(lifecycle=dict(created=before,stopped_absent=stopped,restarted=started,deleted_absent=not os.path.lexists(listener)))
    finally:
        if created:
            call("delete",BOX,"--force","--project",PROJECT,check=False)
            for img in json.loads(call("image","list","--project",PROJECT,"--format=json").stdout):
                call("image","delete",img["fingerprint"],"--project",PROJECT)
            call("project","delete",PROJECT)
        root.rmdir()
        emit(cleanup="PASS")
if __name__=="__main__":
    main()
