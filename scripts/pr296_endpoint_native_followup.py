#!/usr/bin/env python3
"""Follow-up: prove stale listener behavior, permissions, and native two-hop FD."""
import array
import errno
import hashlib
import importlib.util
import json
import os
import pathlib
import select
import socket
import stat
import subprocess
import tempfile
import time

# The first probe is the immutable evidence script delivered to this lab.
spec = importlib.util.spec_from_file_location("p0", "/root/pr296_endpoint_native_probe_v3.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
p.PROJECT = "pr296-p0-followup"
p.BOX = "nested-endpoint-fixture"
OLD = pathlib.Path("/run/bw296-03d3kk_z")
OLD_NAMES = {"l2.sock", "l4.sock", "l6.sock", "l10.sock", "l11.sock", "life.sock"}
INNER_PROJECT = "pr296-p0-inner"
INNER_BOX = "inner-endpoint-fixture"

def emit(**kw):
    p.emit(**kw)

def call(*args, input_text=None, check=True, timeout=180):
    q = subprocess.run(["incus", *args], input=input_text, capture_output=True, text=True, timeout=timeout)
    if check and q.returncode:
        raise RuntimeError(f"{args}: {q.stderr[-4000:]} {q.stdout[-2000:]}")
    return q

def guest(*args, **kw):
    return call("exec",p.BOX,"--project",p.PROJECT,"--",*args,**kw)

def inner(*args, **kw):
    return guest("incus",*args,**kw)

def dev(action, name, *args, **kw):
    return call("config","device",action,p.BOX,name,*args,"--project",p.PROJECT,**kw)

def live(path):
    try:
        with p.connect("unix",str(path)):
            return True
    except OSError as e:
        if e.errno not in (errno.ENOENT, errno.ECONNREFUSED):
            raise
        return False

def clean_stale(path):
    if os.path.lexists(path):
        assert stat.S_ISSOCK(os.lstat(path).st_mode)
        assert not live(path)
        path.unlink()

def inventory():
    projects=sorted(x["name"] for x in json.loads(call("project","list","--format=json").stdout))
    boxes=sorted((x["project"],x["name"],x.get("config",{}).get("volatile.uuid")) for x in json.loads(call("list","--all-projects","--format=json").stdout))
    return (projects,boxes)

def make_local_repo(root):
    cache=pathlib.Path("/var/cache/apt/archives")
    files=sorted(cache.glob("*.deb"))
    assert files
    with (root/"Packages").open("w") as out:
        for f in files:
            os.link(f, root/f.name) if f.stat().st_dev==root.stat().st_dev else __import__("shutil").copyfile(f,root/f.name)
            meta=subprocess.check_output(["dpkg-deb","-f",str(f)],text=True).rstrip()
            with f.open("rb") as stream:
                digest=hashlib.file_digest(stream,"sha256").hexdigest()
            out.write(f"{meta}\nFilename: ./{f.name}\nSize: {f.stat().st_size}\nSHA256: {digest}\n\n")
    emit(local_packages=len(files))

def test_security(root):
    sentinel=root/"sentinel"
    sentinel.write_bytes(b"foreign-control")
    path=root/"collision.sock"
    path.write_bytes(b"disposable-collision-marker")
    dev("add","collision","proxy","bind=host","listen=unix:"+str(path),"connect=unix:/tmp/bw296-unused.sock","mode=0660")
    replaced=stat.S_ISSOCK(os.lstat(path).st_mode)
    dev("remove","collision")
    time.sleep(0.5)
    emit(native_path_collision_replaced_file=replaced, stale_after_remove=os.path.lexists(path), stale_live=live(path), sentinel_preserved=sentinel.read_bytes()==b"foreign-control")
    clean_stale(path)
    assert sentinel.read_bytes()==b"foreign-control"
    sentinel.unlink()
    root.chmod(0o755)
    path=root/"permission.sock"
    server=p.server("unix","/tmp/bw296-permission.sock","echo")
    try:
        dev("add","permission","proxy","bind=host","listen=unix:"+str(path),"connect=unix:/tmp/bw296-permission.sock","uid=1001","gid=990","mode=0660")
        st=path.stat()
        code='import socket,sys;s=socket.socket(socket.AF_UNIX);s.settimeout(2);s.connect(sys.argv[1]);s.sendall(b"hello");assert s.recv(100)==b"echo:hello"'
        ok=subprocess.run(["runuser","-u","boxweave","--","python3","-c",code,str(path)],capture_output=True,text=True,timeout=6)
        denied=subprocess.run(["runuser","-u","nobody","--","python3","-c",code,str(path)],capture_output=True,text=True,timeout=6)
        emit(permissions={"uid":st.st_uid,"gid":st.st_gid,"mode":oct(stat.S_IMODE(st.st_mode)),"authorized_rc":ok.returncode,"unauthorized_rc":denied.returncode,"authorized_error":ok.stderr,"unauthorized_error":denied.stderr})
    finally:
        dev("remove","permission",check=False)
        time.sleep(0.3)
        clean_stale(path)
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        root.chmod(0o700)

def test_nested(root, image_files):
    with tempfile.TemporaryDirectory(prefix="bw296-pkgs-") as tmp:
        repo=pathlib.Path(tmp)/"repo"
        repo.mkdir()
        make_local_repo(repo)
        archive=pathlib.Path(tmp)/"packages.tar"
        subprocess.run(["tar","-C",str(repo),"-cf",str(archive),"."],check=True,timeout=90)
        call("file","push",str(archive),p.BOX+"/tmp/bw296-packages.tar","--project",p.PROJECT,timeout=180)
    guest("mkdir","-p","/tmp/bw296-repo")
    guest("tar","-xf","/tmp/bw296-packages.tar","-C","/tmp/bw296-repo")
    guest("chmod","755","/tmp/bw296-repo")
    source="deb [trusted=yes] file:/tmp/bw296-repo ./"
    guest("sh","-ec",'printf "%s\\n" "$1" > /tmp/bw296.list',"sh",source)
    apt=["apt-get","-o","Dir::Etc::sourcelist=/tmp/bw296.list","-o","Dir::Etc::sourceparts=-","-o","Acquire::Languages=none"]
    guest(*apt,"update",timeout=120)
    guest("env","DEBIAN_FRONTEND=noninteractive",*apt,"install","-y","--no-install-recommends","incus-base","incus-client",timeout=300)
    # Documented BW inherited-enforce nesting configuration; only this fresh
    # inner daemon opts out of generating its own AppArmor profiles.
    parent_label=guest("cat","/proc/self/attr/current").stdout.strip()
    assert parent_label.endswith("(enforce)"), parent_label
    guest("mkdir","-p","/etc/systemd/system/incus.service.d")
    guest("sh","-ec",'printf "%s\\n" "[Service]" "Environment=INCUS_SECURITY_APPARMOR=false" > /etc/systemd/system/incus.service.d/90-pr296-inherited-enforce.conf')
    guest("systemctl","daemon-reload")
    guest("systemctl","restart","incus.service",timeout=90)
    inner("admin","waitready","--timeout=30")
    assert guest("cat","/proc/self/attr/current").stdout.strip()==parent_label
    env=guest("systemctl","show","incus.service","--property=Environment","--value").stdout.strip()
    assert "INCUS_SECURITY_APPARMOR=false" in env
    emit(nested_daemon_environment=env, ancestor_enforce=parent_label)
    emit(inner_version=inner("version").stdout.strip(),inner_host_apparmor=guest("cat","/proc/self/attr/current").stdout.strip())
    preseed="""config: {}
networks: []
storage_pools:
- name: default
  driver: dir
profiles:
- name: default
  config: {}
  devices:
    root:
      type: disk
      path: /
      pool: default
cluster: null
"""
    inner("admin","init","--preseed",input_text=preseed,timeout=90)
    # The dedicated fresh inner Project authorizes the existing exact BW
    # unchanged-profile option; never change an installed Project policy.
    inner("project","create",INNER_PROJECT,"-c","restricted=true","-c","restricted.devices.proxy=allow","-c","restricted.containers.lowlevel=allow")
    inner("profile","device","add","default","root","disk","pool=default","path=/","--project",INNER_PROJECT)
    files=[]
    for f in image_files:
        dest="/tmp/"+f.name
        call("file","push",str(f),p.BOX+dest,"--project",p.PROJECT,timeout=180)
        files.append(dest)
    inner("image","import",*files,"--project",INNER_PROJECT,timeout=180)
    inner("launch",p.IMAGE,INNER_BOX,"-c","raw.lxc=lxc.apparmor.profile = unchanged","--project",INNER_PROJECT,timeout=180)
    inner("exec",INNER_BOX,"--project",INNER_PROJECT,"--","python3","-V")
    child_label=inner("exec",INNER_BOX,"--project",INNER_PROJECT,"--","cat","/proc/self/attr/current").stdout.strip()
    assert child_label==parent_label, (child_label,parent_label)
    emit(inner_guest_apparmor=child_label,inner_guest_uid_map=inner("exec",INNER_BOX,"--project",INNER_PROJECT,"--","cat","/proc/self/uid_map").stdout.strip())
    mid="/run/bw296-middle.sock"
    target="/run/bw296-inner-server.sock"
    path=root/"two-hop.sock"
    trace_server=r'''
import array, os, socket, sys
s=socket.socket(socket.AF_UNIX)
addr=sys.argv[1]
s.bind("\0"+addr[1:] if addr.startswith("@") else addr)
if not addr.startswith("@"):
    os.chmod(addr,0o666)
s.listen(8)
print("READY",flush=True)
while True:
    c,_=s.accept()
    with c:
        try:
            data,anc,flags,_=c.recvmsg(1024,socket.CMSG_SPACE(4))
            fds=array.array("i")
            for level,typ,value in anc:
                if level==socket.SOL_SOCKET and typ==socket.SCM_RIGHTS:
                    fds.frombytes(value[:4])
            print("SERVER",repr(data),len(fds),flags,file=sys.stderr,flush=True)
            if data==b"plain":
                c.sendall(b"echo:plain")
            elif len(fds)==1:
                assert os.pread(fds[0],20,0)==b"client-fd"
                os.close(fds[0])
                fd=os.memfd_create("server-fd")
                try:
                    os.write(fd,b"server-fd")
                    c.sendmsg([b"fd-ok"],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array("i",[fd]))])
                finally:
                    os.close(fd)
            else:
                c.sendall(b"missing-fd")
        except Exception as e:
            print("SERVER ERROR",repr(e),file=sys.stderr,flush=True)
'''
    client=r'''
import array,os,socket,sys
path=sys.argv[1]
if path.startswith("@"):
    path="\0"+path[1:]
with socket.socket(socket.AF_UNIX) as c:
    c.settimeout(5)
    c.connect(path)
    c.sendall(b"plain")
    reply=c.recv(100)
    print("plain",repr(reply),flush=True)
    assert reply==b"echo:plain"
with socket.socket(socket.AF_UNIX) as c:
    c.settimeout(5)
    c.connect(path)
    fd=os.memfd_create("client")
    try:
        os.write(fd,b"client-fd")
        c.sendmsg([b"fd"],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array("i",[fd]))])
        msg,anc,flags,_=c.recvmsg(1024,socket.CMSG_SPACE(4))
        fds=array.array("i")
        for level,typ,value in anc:
            if level==socket.SOL_SOCKET and typ==socket.SCM_RIGHTS:
                fds.frombytes(value[:4])
        print("fd",repr(msg),len(fds),flags,flush=True)
        assert len(fds)==1
        try:
            assert msg==b"fd-ok" and os.pread(fds[0],20,0)==b"server-fd"
        finally:
            os.close(fds[0])
    finally:
        os.close(fd)
'''
    outer_target="/run/bw296-outer-server.sock"
    outer_path=root/"outer-only.sock"
    abstract_target="@bw296-inner-abstract"
    abstract_mid="/run/bw296-middle-abstract.sock"
    abstract_path=root/"abstract-chain.sock"

    def deepest(*args, **kw):
        return inner("exec",INNER_BOX,"--project",INNER_PROJECT,"--",*args,**kw)

    # Detached systemd services avoid the lifetime of nested exec streams.
    for unit, addr in (("bw296-path",target),("bw296-abstract",abstract_target)):
        deepest("systemd-run","--unit="+unit,"--property=Type=exec","/usr/bin/python3","-u","-c",trace_server,addr)
    guest("systemd-run","--unit=bw296-outer","--property=Type=exec","/usr/bin/python3","-u","-c",trace_server,outer_target)
    time.sleep(2)
    emit(deepest_readback=deepest("sh","-c","stat /run/bw296-inner-server.sock; ss -xl | grep bw296; readlink /proc/self/ns/mnt; readlink /proc/1/ns/mnt",check=False).stdout)
    chain_pass=False
    abstract_pass=False
    try:
        for label,addr in (("deepest-direct-path",target),("deepest-direct-abstract",abstract_target)):
            q=deepest("python3","-c",client,addr,check=False)
            emit(fd_case=label,rc=q.returncode,stdout=q.stdout,stderr=q.stderr)
        inner("config","device","add",INNER_BOX,"inner-proxy","proxy","bind=host","listen=unix:"+mid,"connect=unix:"+target,"mode=0666","--project",INNER_PROJECT)
        inner("config","device","add",INNER_BOX,"inner-abstract","proxy","bind=host","listen=unix:"+abstract_mid,"connect=unix:"+abstract_target,"mode=0666","--project",INNER_PROJECT)
        dev("add","outer-only","proxy","bind=host","listen=unix:"+str(outer_path),"connect=unix:"+outer_target,"mode=0660")
        dev("add","outer-proxy","proxy","bind=host","listen=unix:"+str(path),"connect=unix:"+mid,"mode=0660")
        dev("add","outer-abstract","proxy","bind=host","listen=unix:"+str(abstract_path),"connect=unix:"+abstract_mid,"mode=0660")
        for label,run in (
            ("inner-only",lambda:guest("python3","-c",client,mid,check=False)),
            ("inner-only-abstract",lambda:guest("python3","-c",client,abstract_mid,check=False)),
            ("outer-only",lambda:subprocess.run(["python3","-c",client,str(outer_path)],capture_output=True,text=True,timeout=20)),
            ("two-hop",lambda:subprocess.run(["python3","-c",client,str(path)],capture_output=True,text=True,timeout=20)),
            ("two-hop-abstract",lambda:subprocess.run(["python3","-c",client,str(abstract_path)],capture_output=True,text=True,timeout=20)),
        ):
            q=run()
            emit(fd_case=label,rc=q.returncode,stdout=q.stdout,stderr=q.stderr)
            if label=="two-hop":
                chain_pass=q.returncode==0
            elif label=="two-hop-abstract":
                abstract_pass=q.returncode==0
        emit(two_hop_fd="PASS" if chain_pass else "FAIL",two_hop_abstract_fd="PASS" if abstract_pass else "FAIL")
    finally:
        time.sleep(0.5)
        log_cmd='find /var/log/incus /var/lib/incus/logs -type f -name "proxy.*.log" -path "*pr296*" -print -exec tail -n 25 {} \\; 2>/dev/null || true'
        logs=subprocess.run(["sh","-c",log_cmd],capture_output=True,text=True,timeout=10)
        nested_logs=guest("sh","-c",log_cmd,check=False)
        emit(outer_proxy_logs=logs.stdout,inner_proxy_logs=nested_logs.stdout)
        for unit in ("bw296-path","bw296-abstract"):
            emit(server=unit,journal=deepest("journalctl","-u",unit,"--no-pager","-n","25",check=False).stdout)
        for name in ("outer-proxy","outer-only","outer-abstract"):
            dev("remove",name,check=False)
        time.sleep(0.5)
        for node in (path,outer_path,abstract_path):
            clean_stale(node)
        for name in ("inner-proxy","inner-abstract"):
            inner("config","device","remove",INNER_BOX,name,"--project",INNER_PROJECT,check=False)
    assert chain_pass, "two-hop pathname FD failed; inspect captured diagnostics"

def main():
    assert socket.gethostname()==p.EXPECTED_HOST
    before=inventory()
    assert p.PROJECT not in before[0]
    if OLD.exists():
        assert OLD.is_dir() and set(x.name for x in OLD.iterdir())==OLD_NAMES
        old={x.name:{"socket":stat.S_ISSOCK(x.lstat().st_mode),"live":live(x)} for x in OLD.iterdir()}
        emit(previous_stale=old)
        for x in OLD.iterdir():
            clean_stale(x)
        OLD.rmdir()
    else:
        emit(previous_stale="already cleaned by original follow-up")
    with tempfile.TemporaryDirectory(prefix="bw296-followup-",dir="/run") as tmp:
        root=pathlib.Path(tmp)
        created=False
        try:
            call("project","create",p.PROJECT,"-c","restricted=true","-c","restricted.devices.proxy=allow","-c","restricted.containers.nesting=allow")
            created=True
            call("profile","device","add","default","root","disk","pool=default","path=/","--project",p.PROJECT)
            with tempfile.TemporaryDirectory(prefix="bw296-image-") as imgdir:
                call("image","export",p.IMAGE,imgdir,"--project",p.IMAGE_PROJECT)
                files=sorted(pathlib.Path(imgdir).iterdir(),key=lambda x:(not x.name.startswith("meta-"),x.name))
                call("image","import",*(str(x) for x in files),"--project",p.PROJECT)
                call("launch",p.IMAGE,p.BOX,"-c","security.nesting=true","--project",p.PROJECT)
                emit(outer_fixture_apparmor=guest("cat","/proc/self/attr/current").stdout.strip())
                test_security(root)
                try:
                    test_nested(root,files)
                except Exception as e:
                    emit(two_hop_fd="NOT_PROVEN",error=str(e))
                    raise
        finally:
            if created:
                call("delete",p.BOX,"--force","--project",p.PROJECT,check=False)
                for img in json.loads(call("image","list","--project",p.PROJECT,"--format=json").stdout):
                    call("image","delete",img["fingerprint"],"--project",p.PROJECT)
                call("project","delete",p.PROJECT)
            emit(foreign_inventory_unchanged=inventory()==before)
if __name__=="__main__":
    main()
