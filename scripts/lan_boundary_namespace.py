#!/usr/bin/env python3
"""Synthetic routed guard packet proof, ONLY in a dedicated owned Linux lab.

No host routes, firewall or existing namespaces are modified. All topology
and nft changes are scoped to newly created named namespaces. The compiled
Go test binary must be built from the exact source under test and verified
before invocation. The Incus half is a synthetic fixture, not installed
BoxWeave acceptance.
"""
import argparse
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile

SERVER = r"""
import socket,sys,threading,ssl
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(sys.argv[1],sys.argv[2])
def serve(sock):
 while True:
  conn,_=sock.accept()
  try:
   with ctx.wrap_socket(conn,server_side=True) as session:
    session.settimeout(3)
    if session.recv(1024).startswith(b"GET /probe "):
     session.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 6\r\n\r\nBW-LAN")
  except OSError:
   conn.close()
socks=[]
for fam,addr in [(socket.AF_INET,'0.0.0.0'),(socket.AF_INET6,'::')]:
 s=socket.socket(fam,socket.SOCK_STREAM)
 s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
 if fam==socket.AF_INET6:s.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1)
 s.bind((addr,8443));s.listen();socks.append(s)
 threading.Thread(target=serve,args=(s,),daemon=True).start()
print('READY',flush=True)
threading.Event().wait()
"""
CLIENT = r"""
import socket,sys,ssl,http.client
ctx=ssl.create_default_context(cafile=sys.argv[2])
try:
 raw=socket.create_connection((sys.argv[1],8443),timeout=1.5)
except TimeoutError:sys.exit(3)
except OSError as e:
 print(str(e),file=sys.stderr);sys.exit(4)
try:
 with ctx.wrap_socket(raw,server_hostname="fixture.test") as s:
  s.sendall(b"GET /probe HTTP/1.0\r\nHost: fixture.test\r\n\r\n")
  response=http.client.HTTPResponse(s)
  response.begin()
  if response.status!=200 or response.read()!=b"BW-LAN":sys.exit(2)
except OSError as e:
 print(str(e),file=sys.stderr);sys.exit(4)
"""

def run(*args, **kw):
    return subprocess.run(args, check=True, text=True, timeout=20, **kw)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-binary", required=True, type=Path)
    parser.add_argument("--dedicated-lab", action="store_true", required=True)
    args=parser.parse_args()
    binary=args.test_binary.resolve(strict=True)
    if os.geteuid()!=0 or not binary.is_file():
        raise RuntimeError("requires local root and an exact test binary")
    base=f"bwlan-{os.getpid()}"
    router,owner,foreign,lan,external=[base+"-"+x for x in ("r","o","f","l","e")]
    tls=tempfile.TemporaryDirectory(prefix="bwlan-https-")
    cert=str(Path(tls.name)/"cert.pem")
    key=str(Path(tls.name)/"key.pem")
    run("openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
        "-subj","/CN=fixture.test","-addext","subjectAltName=DNS:fixture.test",
        "-keyout",key,"-out",cert,capture_output=True)
    created=[]
    processes=[]
    def ns(name,*argv,**kw):
        return run("ip","netns","exec",name,*argv,**kw)
    def ip(name,*argv):
        return run("ip","-n",name,*argv)
    def link(name,dev,*argv):
        ip(name,"link","set",dev,*argv)
    def addr(name,dev,*addresses):
        for address in addresses:
            ip(name,"addr","add",address,"dev",dev)
    def pair(port,peer,bridge=None):
        ip(router,"link","add",port,"type","veth","peer","name","eth0","netns",peer)
        if bridge:link(router,port,"master",bridge)
        link(router,port,"up");link(peer,"eth0","up")
    def server(name):
        p=subprocess.Popen(("ip","netns","exec",name,sys.executable,"-u","-c",SERVER,cert,key),
                           stdout=subprocess.PIPE,text=True)
        processes.append(p)
        if not select.select([p.stdout],[],[],5)[0] or p.stdout.readline().strip()!="READY":
            raise RuntimeError(f"server not ready: {name}")
    def probe(source,dest,allow):
        result=subprocess.run(("ip","netns","exec",source,sys.executable,"-c",CLIENT,dest,cert),
                              capture_output=True,text=True,timeout=5)
        # The server and path were proved before enforcement; compare
        # an actual timeout (drop), not arbitrary command failure.
        expected=0 if allow else 3
        if result.returncode!=expected:
            raise RuntimeError(f"probe {source} -> {dest}: expected {expected} got {result.returncode}: {result.stderr}")
        print(f"{'ALLOW' if allow else 'DROP'} {source.rsplit('-',1)[1]} -> {dest}",flush=True)
    try:
        for name in (router,owner,foreign,lan,external):
            run("ip","netns","add",name)
            created.append(name)
            link(name,"lo","up")
        ns(router,"sysctl","-qw","net.ipv4.ip_forward=1")
        ns(router,"sysctl","-qw","net.ipv6.conf.all.forwarding=1")
        for bridge,addresses in (("incusbr-1001",("10.83.0.1/24","fd83::1/64")),
                                 ("foreign",("11.22.33.1/24","2001:4860:1::1/64"))):
            ip(router,"link","add",bridge,"type","bridge")
            link(router,bridge,"up")
            addr(router,bridge,*addresses)
        pair("vethowner",owner,"incusbr-1001")
        pair("vethforeign",foreign,"foreign")
        pair("eth0",lan)
        original=json.loads(run("ip","-n",router,"-j","link","show","dev","incusbr-1001",capture_output=True).stdout)[0]["ifindex"]
        link(router,"incusbr-1001","group","31415")
        link(router,"eth0","group","31416")
        pair("ext0",external)
        addr(router,"ext0","198.18.44.1/24","fd90::1/64")
        addr(external,"eth0","198.18.44.230/24","fd90::230/64")
        addr(router,"eth0","192.168.9.2/24","fd99::2/64")
        addr(owner,"eth0","10.83.0.2/24","fd83::2/64")
        addr(foreign,"eth0","11.22.33.7/24","2001:4860:1::7/64")
        addr(lan,"eth0","192.168.9.230/24","fd99::230/64")
        addr(lan,"eth0","192.168.9.232/24","fd99::231/64")
        for name,v4,v6 in ((owner,"10.83.0.1","fd83::1"),(foreign,"11.22.33.1","2001:4860:1::1"),(lan,"192.168.9.2","fd99::2"),(external,"198.18.44.1","fd90::1")):
            ip(name,"route","add","default","via",v4)
            ip(name,"-6","route","add","default","via",v6)
        # Wait for IPv6 DAD to finish in the fresh namespaces.
        import time
        time.sleep(2)
        for name in (router,owner,foreign,lan,external):server(name)
        nat="""table ip bw_fixture_nat {\n chain pre {\n  type nat hook prerouting priority dstnat; policy accept;\n  ip daddr 192.168.9.231 tcp dport 8443 dnat to 11.22.33.7:8443\n }\n}"""
        ns(router,"nft","-f","-",input=nat+"\n")
        cases=[
            (owner,"192.168.9.230",True),(owner,"fd99::230",True),
            (owner,"192.168.9.232",False),(owner,"fd99::231",False),
            (owner,"11.22.33.7",False),(owner,"2001:4860:1::7",False),
            # Host-local wildcard Forward must still work through the bridge
            # addresses. The same endpoints must stay closed from a Box.
            (router,"10.83.0.1",True),(router,"fd83::1",True),
            (owner,"10.83.0.1",False),(owner,"fd83::1",False),
            (owner,"192.168.9.2",False),(owner,"192.168.9.231",False),
            (lan,"10.83.0.2",False),(lan,"fd83::2",False),
            (lan,"11.22.33.7",True),(lan,"192.168.9.2",True),
            (owner,"198.18.44.230",False),(owner,"fd90::230",False),
            (lan,"198.18.44.230",True),(lan,"fd90::230",True),
        ]
        print("Unguarded positive controls",flush=True)
        for source,dest,_ in cases:probe(source,dest,True)
        with tempfile.TemporaryDirectory(prefix="bwlan-plan-") as temp:
            plan=Path(temp)/"guard.nft"
            try:
                ns(router,"env","BOXWEAVE_TEST_LAN_NAMESPACE_PLAN="+str(plan),str(binary),
                   "-test.run=^TestNativeLANRouteGuardExportNamespace$","-test.v")
            except subprocess.CalledProcessError:
                for family in ("-4","-6"):
                    ns(router,"ip","-j",family,"route","show","table","all")
                raise
            ns(router,"nft","-c","-f",str(plan))
            ns(router,"nft","-f",str(plan))
            table=plan.read_text().split()[2]
            ns(router,"env","BOXWEAVE_TEST_LAN_NAMESPACE_PLAN="+str(plan),
               "BOXWEAVE_TEST_LAN_READBACK=1",str(binary),
               "-test.run=^TestNativeLANRouteGuardExportNamespace$","-test.v")
            print("Guarded packet matrix",flush=True)
            for source,dest,allow in cases:probe(source,dest,allow)
            for family,gateway in (("-4","10.83.0.1"),("-6","fd83::1")):
                ns(owner,"ping",family,"-c","1","-W","2",gateway)
            result=ns(router,"nft","-j","list","table","inet",table,capture_output=True)
            counters=[part["counter"]["packets"] for item in json.loads(result.stdout)["nftables"]
                      for part in item.get("rule",{}).get("expr",[]) if "counter" in part]
            if sum(counters)<=0:raise RuntimeError("no native guard drop counter observed")
            print(f"NATIVE_GUARD_PACKET_MATRIX=PASS drops={sum(counters)}",flush=True)
            link(router,"eth0","group","0")
            probe(owner,"192.168.9.230",False)
            probe(owner,"fd99::230",False)
            link(router,"eth0","group","31416")
            probe(owner,"192.168.9.230",True)
            probe(owner,"fd99::230",True)
            # One-field drift then replacement with BOTH a new name and index.
            ip(router,"link","set","incusbr-1001","name","bw-renamed")
            probe(owner,"192.168.9.230",False)
            probe(owner,"fd99::230",False)
            ip(router,"link","set","bw-renamed","name","incusbr-1001")
            probe(owner,"192.168.9.230",True)
            probe(owner,"fd99::230",True)
            ip(router,"link","set","vethowner","nomaster")
            ip(router,"link","del","incusbr-1001")
            ip(router,"link","add","bw-replaced","type","bridge")
            link(router,"bw-replaced","up")
            addr(router,"bw-replaced","10.83.0.1/24","fd83::1/64")
            link(router,"vethowner","master","bw-replaced")
            time.sleep(2)
            probe(owner,"192.168.9.230",False)
            probe(owner,"fd99::230",False)
            probe(lan,"10.83.0.2",False)
            probe(lan,"fd83::2",False)
            probe(lan,"198.18.44.230",True)
            probe(lan,"fd90::230",True)
            # Exact reuse of original name and Linux index must not
            # inherit the root-reviewed nonzero group marker.
            ip(router,"link","set","vethowner","nomaster")
            ip(router,"link","del","bw-replaced")
            ip(router,"link","add","name","incusbr-1001","index",str(original),"type","bridge")
            link(router,"incusbr-1001","up")
            addr(router,"incusbr-1001","10.83.0.1/24","fd83::1/64")
            link(router,"vethowner","master","incusbr-1001")
            time.sleep(2)
            replacement=json.loads(run("ip","-n",router,"-j","-d","link","show","dev","incusbr-1001",capture_output=True).stdout)[0]
            if replacement["ifindex"]!=original or replacement["group"]!="default":
                raise RuntimeError("exact unmarked replacement not observed")
            probe(owner,"192.168.9.230",False)
            probe(owner,"fd99::230",False)
            probe(lan,"10.83.0.2",False)
            probe(lan,"fd83::2",False)
            # Independently prove replacement paths remain functional.
            ns(router,"nft","delete","table","inet",table)
            probe(owner,"192.168.9.230",True)
            probe(owner,"fd99::230",True)
            probe(lan,"10.83.0.2",True)
            probe(lan,"fd83::2",True)
            print("NATIVE_GUARD_PREFIX_DRIFT_MATRIX=PASS",flush=True)
    finally:
        for p in processes:
            p.terminate()
        for p in processes:
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        tls.cleanup()
        for name in reversed(created):
            run("ip","netns","del",name)
if __name__=="__main__":
    main()
