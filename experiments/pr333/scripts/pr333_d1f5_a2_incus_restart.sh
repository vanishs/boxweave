#!/bin/sh
# PR #333 A2 isolation after nested Incus daemon restart on d1f5cb76.
# Restarts incus.service only; does not reboot the lab Box or outer host.
set -eu

if [ "${1:-}" != "--exact-installed-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = 95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65
/usr/local/bin/boxweave build-info | grep -q '"commit":"d1f5cb76c3268ced87fc08b10eb4992e11df0924"'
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
names=("pr333-d1f5-a2-a","pr333-d1f5-a2-b")
for name in names:
    state=subprocess.check_output(["incus","info",name,"--project",project], text=True)
    if "Status: RUNNING" not in state and "Status: Running" not in state:
        subprocess.check_call(["incus","start",name,"--project",project])
time.sleep(2)
ips={}
for name in names:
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
for name in names:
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
deny_ab=subprocess.run(["incus","exec",names[0],"--project",project,"--","python3","-c",probe,ips[names[1]]])
deny_ba=subprocess.run(["incus","exec",names[1],"--project",project,"--","python3","-c",probe,ips[names[0]]])
if deny_ab.returncode!=7 or deny_ba.returncode!=7:
    raise SystemExit(f"isolation failed ab={deny_ab.returncode} ba={deny_ba.returncode}")
print("PR333_A2_INCUS_RESTART_ISOLATION=PASS")
PY
