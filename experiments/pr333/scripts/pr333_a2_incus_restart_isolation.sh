#!/bin/sh
# PR #333 A2/A7 isolation after nested Incus daemon restart.
# Restarts incus.service only; does not reboot the lab Box or outer host.
set -eu

if [ "${1:-}" != "--exact-installed-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
nft list tables | grep -q 'bw_lan_'
systemctl is-active boxweave-scoped-guard.service
systemctl restart incus.service
sleep 3
systemctl is-active incus.service boxweave.service boxweave-scoped-guard.service
nft list tables | grep -q 'bw_lan_'
test -e /var/lib/boxweave/scoped/lan-boundary.json

python3 - <<'PY'
import subprocess, time
project="user-1001"
for name in ("pr333-a2-a","pr333-a2-b"):
    state=subprocess.check_output(["incus","info",name,"--project",project], text=True)
    if "Status: RUNNING" not in state and "Status: Running" not in state:
        subprocess.check_call(["incus","start",name,"--project",project])
time.sleep(2)
ips={}
for name in ("pr333-a2-a","pr333-a2-b"):
    raw=subprocess.check_output(["incus","list",name,"--project",project,"--format","csv","-c","4"], text=True)
    ip=""
    for part in raw.replace("("," ").replace(")"," ").split():
        if part.count(".")==3:
            ip=part
    if not ip:
        raise SystemExit(f"missing ipv4 {name}: {raw}")
    ips[name]=ip
print("IPS", ips)
probe=r'''
import http.client,sys
try:
    c=http.client.HTTPConnection(sys.argv[1],18080,timeout=3)
    c.request("GET","/"); r=c.getresponse(); body=r.read()
    sys.exit(0 if r.status==200 and body==b"A2OK" else 8)
except OSError:
    sys.exit(7)
'''
for name in ("pr333-a2-a","pr333-a2-b"):
    local=subprocess.run(["incus","exec",name,"--project",project,"--","python3","-c",probe,"127.0.0.1"])
    if local.returncode!=0:
        start=r'''
from http.server import BaseHTTPRequestHandler, HTTPServer
import subprocess,sys
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"A2OK")
    def log_message(self,*_a):
        return
HTTPServer(("0.0.0.0",18080),H).serve_forever()
'''
        subprocess.check_call(["incus","exec",name,"--project",project,"--","python3","-c",
            "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"+repr(start)+"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"])
        time.sleep(1)
        subprocess.check_call(["incus","exec",name,"--project",project,"--","python3","-c",probe,"127.0.0.1"])
deny_ab=subprocess.run(["incus","exec","pr333-a2-a","--project",project,"--","python3","-c",probe,ips["pr333-a2-b"]])
deny_ba=subprocess.run(["incus","exec","pr333-a2-b","--project",project,"--","python3","-c",probe,ips["pr333-a2-a"]])
if deny_ab.returncode!=7 or deny_ba.returncode!=7:
    raise SystemExit(f"isolation failed ab={deny_ab.returncode} ba={deny_ba.returncode}")
print("PR333_A2_INCUS_RESTART_ISOLATION=PASS")
PY
