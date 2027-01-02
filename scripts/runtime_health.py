"""Local, read-only runtime snapshot. Run in the controller's Incus context."""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path


def read(path):
    try:
        return path.read_text().strip() or None
    except OSError:
        return None


def host(root=Path("/")):
    proc = root / "proc"
    sys = root / "sys/class"
    cpu = (read(proc / "stat") or "").splitlines()
    ticks = list(map(int, cpu[0].split()[1:9])) if cpu else []
    mem = {}
    for line in (read(proc / "meminfo") or "").splitlines():
        key, _, value = line.partition(":")
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            mem[key] = int(value.split()[0]) * 1024
    watchdogs = {}
    for path in (sys / "watchdog").glob("watchdog[0-9]*"):
        watchdogs[path.name] = {k: read(path / k) for k in
                                ("identity", "state", "timeout", "nowayout", "bootstatus")}
    return {
        "ticks": ticks,
        "logical_cpus": sum(bool(re.match(r"cpu[0-9]+ ", line)) for line in cpu),
        "load": (read(proc / "loadavg") or "").split()[:3],
        "memory_bytes": mem,
        "pressure": {k: read(proc / "pressure" / k) for k in ("cpu", "memory", "io")},
        "thermal_millidegrees": {p.name: read(p / "temp") for p in
                                 (sys / "thermal").glob("thermal_zone*")},
        "watchdogs": watchdogs,
    }


def query(path):
    raw = subprocess.check_output(["incus", "query", path], timeout=8)
    return json.loads(raw)


def sample(name):
    result = host()
    if name:
        state = query("/1.0/instances/" + name + "/state")
        net = state.get("network") or {}
        result["box"] = {
            "status": state["status"],
            "pid": state.get("pid"),
            "cpu_ns": (state.get("cpu") or {}).get("usage"),
            "memory_bytes": (state.get("memory") or {}).get("usage"),
            "interfaces": {k: {"state": v.get("state"), "counters": v.get("counters") or {}}
                           for k, v in net.items()},
        }
    result["time"] = time.monotonic()
    return result


def rate(a, b, elapsed):
    if a is None or b is None or a < 0 or b < a or elapsed <= 0:
        return None
    return round((b - a) / elapsed, 3)


def summarize(first, last):
    elapsed = last.pop("time") - first["time"]
    a, b = first["ticks"], last.pop("ticks")
    delta = [y - x for x, y in zip(a, b)]
    last["cpu_busy_percent"] = None
    if len(delta) == 8 and min(delta) >= 0 and sum(delta):
        last["cpu_busy_percent"] = round(100 * (1 - sum(delta[3:5]) / sum(delta)), 2)
    last["interval_seconds"] = elapsed
    if "box" in last:
        old, new = first["box"], last["box"]
        if new["pid"] and new["pid"] == old["pid"] and new["status"] == "Running":
            new["cpu_cores"] = rate(old["cpu_ns"], new["cpu_ns"], elapsed * 1e9)
            for name, nic in new["interfaces"].items():
                prev = old["interfaces"].get(name, {}).get("counters", {})
                nic["per_second"] = {k: rate(prev.get(k), v, elapsed)
                                     for k, v in nic["counters"].items()}
    return last


def watchdog_plan(index, root=Path("/")):
    """Render only. Neither open a device nor edit manager configuration."""
    if index not in range(8):
        raise ValueError("watchdog index must be 0..7")
    base = root / "sys/class/watchdog"
    selected = base / f"watchdog{index}"
    identity = read(selected / "identity")
    if not identity or "soft" in identity.lower() or not (selected / "device").exists():
        raise ValueError("no verified device backing, or software watchdog")
    if read(selected / "nowayout") != "0":
        raise ValueError("nowayout enabled or unknown")
    for device in base.glob("watchdog[0-9]*"):
        if read(device / "state") != "inactive":
            raise ValueError("another watchdog active or state unknown")
    return ("[Manager]\\n"
            f"WatchdogDevice=/dev/watchdog{index}\\n"
            "RuntimeWatchdogSec=60s\\n"
            "RebootWatchdogSec=10min\\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--box")
    group.add_argument("--watchdog-plan", type=int, metavar="INDEX",
                       help="print a systemd manager drop-in for local review only")
    args = parser.parse_args()
    if args.watchdog_plan is not None:
        try:
            print(watchdog_plan(args.watchdog_plan), end="")
        except ValueError as exc:
            parser.error(str(exc))
        raise SystemExit(0)
    if args.box and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,62}", args.box):
        parser.error("expected a local instance name")
    first = sample(args.box)
    time.sleep(1)
    result = summarize(first, sample(args.box))
    if args.box:
        result["instance_auto_restart_supported"] = (
            "instance_auto_restart" in query("/1.0").get("api_extensions", []))
        config = query("/1.0/instances/" + args.box)["expanded_config"]
        result["box"]["boot"] = {k: config.get(k) for k in
                                 ("boot.autostart", "boot.autorestart")}
    print(json.dumps(result, indent=2))
