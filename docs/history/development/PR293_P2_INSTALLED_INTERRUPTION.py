"""One representative process interruption in the disposable P2 exact-source lab."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time
from mcp_testkit import LoopbackMCP, token_from_receipt

ROOT = Path("/tmp/pr293-v160")
FENCE = Path("/var/lib/boxweave-forward-upgrade-v1.json")
STAGED = Path("/var/lib/boxweave-forward-candidate-v1")
INSTALLED = Path("/usr/local/bin/boxweave")
CANDIDATE = ROOT / "candidate-449256c"
WRAPPER = ROOT / "install-v2.sh"
SOURCE = "b000e39dd1e06520576c2ab0b78784fdccc4629c09bb4d7b7fa289b9a1e2a8c8"
TARGET = "1c0d2a6655b9490c31d771fe6f16c22c9c112e0f9db63fecdf9a326cb9d4fb49"
PROJECT = "user-" + subprocess.check_output(["id", "-u", "boxweave"], text=True).strip()
NAME = "pr293-interrupted-owned"
TOKEN = ROOT / "interrupt-actor.receipt"
OLD = [Path(p) for p in ("/var/lib/boxweave", "/home/boxweave", "/var/lib/boxweave-delivery", "/var/lib/boxweave-scoped-peer-v2", "/var/lib/boxweave/ledger.sqlite")]
NEW = [Path(p) for p in ("/var/lib/boxweave/state", "/var/lib/boxweave/home", "/var/lib/boxweave/delivery", "/var/lib/boxweave/scoped", "/var/lib/boxweave/state/ledger.sqlite")]

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def identity(p):
    s = p.stat()
    return [s.st_dev, s.st_ino, s.st_uid, s.st_gid]

def command(args, timeout=180):
    return subprocess.check_output([str(a) for a in args], text=True, timeout=timeout)

def native(kind):
    path = "/1.0/projects/" + PROJECT if kind == "project" else "/1.0/instances/" + NAME + ("/state" if kind == "state" else "") + "?project=" + PROJECT
    return json.loads(command(["incus", "query", path]))

def op(c, name, args, key):
    original = c.call(name, dict(args, idempotency_key="pr293-interruption-" + key)).structured
    result = c.poll_operation(original["operation_id"], seconds=180)
    assert result["state"] == "SUCCEEDED", (name, result["state"])
    print(name, result["operation_id"], flush=True)
    return result

def output(c, result, expected):
    o = c.call("operation_output_get", {"operation_id":result["operation_id"], "stream":"stdout","format":"base64"}).structured
    assert o["exit_code"] == 0 and o["command_success"] and base64.b64decode(o["content_base64"]) == expected

def line(text, key):
    m = re.findall(r"^" + re.escape(key) + "=([0-9a-f]{64})$", text, re.M)
    assert len(m) == 1, key
    return m[0]

def main():
    assert os.geteuid() == 0 and Path.cwd() == ROOT
    assert digest(INSTALLED) == SOURCE and digest(CANDIDATE) == TARGET
    assert not FENCE.exists() and not STAGED.exists()
    assert not TOKEN.exists() and not (ROOT / "interruption.json").exists()
    with TOKEN.open("x") as f:
        TOKEN.chmod(0o600)
        subprocess.run(["runuser","-u","boxweave","--",str(INSTALLED),"token-create","-project",PROJECT,"-ttl","45m"],stdout=f,check=True)
    with LoopbackMCP(token=token_from_receipt(TOKEN),allow_mutations=True,timeout=60) as c:
        assert c.host_status()["ready"]
        create = op(c,"box_create",{"name":NAME,"cpu":1,"memory_mib":256,"disk_gib":2,"internet":False,"start":True},"create")
        box = create["box_uuid"]
        op(c,"box_wait_ready",{"box_id":box},"ready")
        seed = op(c,"box_exec",{"box_id":box,"argv":["sh","-c","printf p2-resume-proof > /tmp/p2-resume-proof; cat /tmp/p2-resume-proof"]},"seed")
        output(c,seed,b"p2-resume-proof")
    before = {"ids":[identity(p) for p in OLD],"project":native("project")["config"],"instance":native("instance"),"state":native("state"),"box_id":box,"create":create,"seed":seed}
    (ROOT / "interruption-before.json").write_text(json.dumps(before))
    assert before["state"]["status"] == "Running"
    preview = command(["sh",WRAPPER,"--upgrade","--plan","--project",PROJECT,"--local-binary",CANDIDATE,"--sha256",TARGET])
    (ROOT / "interrupt-plan.log").write_text(preview)
    review = line(preview,"upgrade_review_sha256")
    host = line(preview,"host_machine_id_sha256")
    argv = [CANDIDATE,"upgrade-apply","-project",PROJECT,"-source-binary",CANDIDATE,"-expect-sha256",TARGET,"-upgrade-review-sha256",review,"-approve-local"]
    with (ROOT / "interrupt-apply.log").open("x") as log:
        proc = subprocess.Popen([str(a) for a in argv],stdout=log,stderr=subprocess.STDOUT)
        stopped = False
        cut = None
        try:
            end = time.monotonic() + 90
            while time.monotonic() < end and proc.poll() is None:
                try:
                    r = json.loads(FENCE.read_bytes())
                except FileNotFoundError:
                    time.sleep(.001)
                    continue
                if r.get("phase") == "MIGRATING" and r.get("layout_move",{}).get("step",0) >= 1:
                    os.kill(proc.pid,signal.SIGSTOP)
                    pid,status = os.waitpid(proc.pid,os.WUNTRACED)
                    assert pid == proc.pid and os.WIFSTOPPED(status)
                    stopped = True
                    cut = json.loads(FENCE.read_bytes())
                    assert cut["phase"] == "MIGRATING" and 1 <= cut["layout_move"]["step"] <= 7, cut["phase"]
                    assert cut["review"]["review_sha256"] == review
                    assert digest(STAGED) == TARGET
                    os.kill(proc.pid,signal.SIGKILL)
                    assert proc.wait(timeout=10) == -signal.SIGKILL
                    stopped = False
                    break
                time.sleep(.001)
            assert cut is not None, "No actual MIGRATING cut observed; do not claim interruption proof"
        finally:
            if stopped and proc.poll() is None:
                os.kill(proc.pid,signal.SIGKILL)
                proc.wait(timeout=10)
    (ROOT / "interruption.json").write_text(json.dumps(cut))
    print("REAL_COORDINATOR_SIGKILL",cut["phase"],cut["layout_move"]["step"],review,flush=True)
    assert json.loads(FENCE.read_bytes()) == cut and digest(STAGED) == TARGET
    assert native("state")["pid"] == before["state"]["pid"]
    status = command(["sh",WRAPPER,"--upgrade-status","--project",PROJECT])
    (ROOT / "interrupt-status.log").write_text(status)
    assert any(json.loads(l).get("layout_move")==cut["layout_move"] for l in status.splitlines() if l.startswith("{"))
    wrong = "f"*64 if review != "f"*64 else "e"*64
    base = ["sh",str(WRAPPER),"--upgrade-resume","--project",PROJECT,"--confirm-host-sha256",host,"--upgrade-review-sha256"]
    bad = subprocess.run(base+[wrong],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
    (ROOT / "interrupt-wrong-review.log").write_text(bad.stdout)
    assert bad.returncode != 0 and "UPGRADE_EXACT_ORIGINAL_REVIEW_REQUIRED" in bad.stdout
    assert json.loads(FENCE.read_bytes()) == cut and digest(STAGED) == TARGET
    print("WRONG_REVIEW_REFUSED_ORIGINAL_UNCHANGED",flush=True)
    resume = command(base+[review],timeout=240)
    (ROOT / "interrupt-resume.log").write_text(resume)
    assert "UPGRADE_COMPLETE" in resume
    receipt = [json.loads(l) for l in resume.splitlines() if l.startswith("{") and '"phase"' in l]
    assert any(r.get("phase")=="COMPLETE" and r.get("layout_move",{}).get("step")==7 and r["review"]["review_sha256"]==review for r in receipt)
    assert digest(INSTALLED) == TARGET and not FENCE.exists() and not STAGED.exists()
    assert [identity(p) for p in NEW] == before["ids"]
    assert command(["sqlite3",NEW[-1],"PRAGMA integrity_check;"]).strip() == "ok"
    assert native("project")["config"] == before["project"]
    instance = native("instance")
    assert all(instance[k] == before["instance"][k] for k in ("config","devices","profiles"))
    state = native("state")
    assert state["status"] == "Running" and state["pid"] == before["state"]["pid"]
    with LoopbackMCP(token=token_from_receipt(TOKEN),allow_mutations=True,timeout=60) as c:
        assert c.host_status()["ready"] and c.host_status()["schema_version"] == 9
        for k in ("create","seed"):
            old = before[k]
            current = c.poll_operation(old["operation_id"],seconds=20)
            assert current["state"] == old["state"] and current["operation_id"] == old["operation_id"]
        read = op(c,"box_exec",{"box_id":box,"argv":["cat","/tmp/p2-resume-proof"]},"read-after-resume")
        output(c,read,b"p2-resume-proof")
    print("P2_INSTALLED_INTERRUPTION_RESUME_PASS",box,"step",cut["layout_move"]["step"],"same_pid",state["pid"],flush=True)

if __name__ == "__main__":
    main()
