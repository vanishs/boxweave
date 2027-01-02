# Runtime diagnostics preview

Run from a checkout on the host with Python 3.10+:

    python3 scripts/runtime_health.py
    python3 scripts/runtime_health.py --box demo
    python3 -m unittest scripts.test_runtime_health

The second form requires an Incus CLI already scoped to the intended local
project. Run as the existing restricted operator. Do not grant new access.
This is a local diagnostic, not an MCP endpoint. A remote default would mix
local host and remote instance samples. In a container the visible proc/sys
views can describe different scopes.

Busy percentage excludes idle and iowait. CPU cores are average CPU seconds
per elapsed second. Rates are approximate across two sequential reads.
Unavailable or reset counters yield null or omitted rates. PID changes
suppress instance rates. Interface state alone cannot establish carrier,
routing or application readiness.

Watchdog inventory reads sysfs only. Empty means none visible, and software
watchdogs can also appear. Never pass a host watchdog to a Box. Keep host
reset policy under local administration with a single owner (e.g. systemd).
No device is opened or armed. Incus extension support, boot.autostart and
boot.autorestart are reported separately. Unset keys appear as null. A
running but unhealthy guest requires a separate liveness policy.

## Guest requirements for this preview

Readiness tests /bin/sh startup and successful exit, not service readiness.
Bounded exec requires /bin/sh plus GNU /usr/bin/timeout or a BusyBox build
with timeout -k. The latter monitors the direct process only and rounds
down to whole seconds. Missing support fails without running the payload.
No fallback is attempted after invocation. Unbounded argv stays direct.
Test on disposable images before rollout, including absent applets, TERM
resistance, quoted arguments, exit 127 and attached versus recorded output.
