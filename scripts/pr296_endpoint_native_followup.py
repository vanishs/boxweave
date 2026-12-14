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
    # The dedicated fresh inner Project authorizes the existing exact BW\n    # unchanged-profile option; never change an installed Project policy.\n    inner("project","create",INNER_PROJECT,"-c","restricted=true","-c","restricted.devices.proxy=allow","-c","restricted.containers.lowlevel=allow")
    inner("profile","device","add","default","root","disk","pool=default","path=/","--project",INNER_PROJECT)
    files=[]
    for f in image_files:
        dest="/tmp/"+f.name
        call("file","push",str(f),p.BOX+dest,"--project",p.PROJECT,timeout=180)
        files.append(dest)
    inner("image","import",*files,"--project",INNER_PROJECT,timeout=180)
    inner("launch",p.IMAGE,INNER_BOX,"-c","raw.lxc=lxc.apparmor.profile = unchanged","--project",INNER_PROJECT,timeout=180)
    inner("exec",INNER_BOX,"--project",INNER_PROJECT,"--","python3","-V")
    child_label=inner("exec",INNER_BOX,"--project",INNER_PROJECT,"--","cat","/proc/self/attr/current").stdout.strip()\n    assert child_label==parent_label, (child_label,parent_label)\n    emit(inner_guest_apparmor=child_label,inner_guest_uid_map=inner("exec",INNER_BOX,"--project",INNER_PROJECT,"--","cat","/proc/self/uid_map").stdout.strip())
    mid="/run/bw296-middle.sock"
    target="/tmp/bw296-inner-server.sock"
    path=root/"two-hop.sock"
    cmd=["incus","exec",p.BOX,"--project",p.PROJECT,"--","incus","exec",INNER_BOX,"--project",INNER_PROJECT,"--","python3","-u","-c",p.SERVER,"unix",target,"fd"]
    srv=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        if not select.select([srv.stdout],[],[],20)[0] or srv.stdout.readline().strip()!="READY":
            raise RuntimeError("nested FD server not ready")
        inner("config","device","add",INNER_BOX,"inner-proxy","proxy","bind=host","listen=unix:"+mid,"connect=unix:"+target,"mode=0666","--project",INNER_PROJECT)
        dev("add","outer-proxy","proxy","bind=host","listen=unix:"+str(path),"connect=unix:"+mid,"mode=0660")
        with p.connect("unix",str(path)) as c:
            c.settimeout(8)
            fd=os.memfd_create("two-hop-client")
            try:
                os.write(fd,b"client-fd")
                c.sendmsg([b"fd"],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array("i",[fd]))])
                msg,anc,flags,_=c.recvmsg(1024,socket.CMSG_SPACE(4))
                fds=array.array("i")
                for lev,typ,val in anc:
                    if lev==socket.SOL_SOCKET and typ==socket.SCM_RIGHTS:
                        fds.frombytes(val[:4])
                assert len(fds)==1
                try:
                    assert os.pread(fds[0],20,0)==b"server-fd"
                finally:
                    os.close(fds[0])
            finally:
                os.close(fd)
        emit(two_hop_fd="PASS",inner_peercred=msg.decode())
    finally:
        dev("remove","outer-proxy",check=False)
        time.sleep(0.5)
        clean_stale(path)
        inner("config","device","remove",INNER_BOX,"inner-proxy","--project",INNER_PROJECT,check=False)
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except subprocess.TimeoutExpired:
            srv.kill()
            srv.wait()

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
