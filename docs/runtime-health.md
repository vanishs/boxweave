# Runtime health and recovery

## Choose a recovery boundary

* Use boot.autostart for daemon startup. Use boot.autorestart for unexpected
  guest exit on servers advertising instance_auto_restart. Creation and
  stopped updates accept an explicit boolean. Omission preserves policy.
  Inspect host_status optional extensions and native_options on the Box.
  A shutdown initiated inside the guest may look like an unexpected exit.
  Use box_stop for deliberate maintenance. Do not assume exit detection
  catches a hung service.
* Prefer the guest service manager for process restarts. For a service
  that can fail while its process survives, the optional watchdog below
  requests a Box restart through normal MCP ownership and operation checks.
* A host watchdog protects the machine. Only the host administrator should
  configure it; no guest check can request a host reset.

## Observations

host_status.runtime reads the Linux view visible to the controller, which
can differ from Incus inventory or include an ancestor in a nested lab.
Observe at least twice, 1–300 seconds apart, on one running controller.
CPU busy percentage excludes idle and iowait. Load averages cover 1/5/15
minutes. PSI values are 10-second percentages. Memory and swap use bytes.
pgpgin_kib and pgpgout_kib are kernel paging I/O rates, not physical disk
throughput. Thermal readings cover up to 16 zones, not necessarily CPU
sensors. Socket MHz comes from Incus (zero means unavailable). Watchdogs
cover indices 0–7. DEVICE_BACKED is a sysfs hint, not proof of working reset.
Missing values and empty inventories do not establish absence.

Use box_get with include=["metrics"] or box_list with metrics=true.
rates_per_second includes interval_seconds, average CPU cores and available
per-interface bytes, packets, errors and drops. A service-local history
holds at most 256 keys. Missing start time, first sample, restart, stale
interval and decreasing counters suppress affected rates. Interface names
may be reused between observations. Device data is bounded to the first
64 sorted entries. OBSERVED refers to a matching guest name only. State
is administrative; neither it nor CONFIGURED_ONLY proves hardware health,
physical carrier, routing or application readiness.

## Minimal Linux guests

Readiness executes a fixed shell no-op, retaining the GNU guard when
available. A shell-only success does not promise timed execution.
Bounded exec needs /bin/sh plus GNU /usr/bin/timeout or /bin/busybox with
timeout -k. BusyBox watches the direct process and rounds down to whole
seconds. Unsupported timers fail closed. No retries after invocation.
Unbounded argv remains direct. For stripped images without a timer,
provision coreutils-timeout in the image. A daemonized descendant may
survive. An operation timeout cannot prove rollback.

## Optional local service monitor

Build separately with go build -o boxweave-watchdog ./cmd/boxweave-watchdog.
The controller and project need no new privileges. Use a trusted local
account and an existing approved MCP token in an owner-only regular file.
The client connects only to 127.0.0.1 (default port 18650, override -port).
It executes the supplied guest probe as the default guest user. Use an
administrator-reviewed, side-effect-free executable with no secrets in
arguments or output. Exit 0 means healthy, 1 means confirmed unhealthy.
Reserve every other exit for indeterminate results.

    ./boxweave-watchdog -box "$BOX_UUID" -token-file "$TOKEN_FILE" -- /usr/local/bin/healthcheck

This performs real recorded Exec operations, with a five-second guest
deadline. It does not restart by default. A running Box must have a known
start time at least two minutes ago. Three explicit failures 15 seconds
apart on the same boot permit one restart only when the operator supplies
-restart-on-failure /absolute/private/persistent/directory before --.
The restart uses box_start mode=restart and its original operation_get.
The monitor checks a newer start time and runs one service probe after
15 seconds. Slow services can remain unverified. There is a race between
the last observation and power admission. Disable the timer and wait for
the service to exit before maintenance.

The exclusive UUID.pending file contains the original restart key and
boot time. It survives success, timeout and lost responses. Inspect the
printed original Operation IDs, Box state and service before manually
removing it to rearm. Never erase it to retry an ambiguous mutation.
Use a single persistent directory and scheduler per Box. A failed probe
or unverified result exits nonzero. No polling loop runs inside the daemon.

Optional systemd examples are in examples/watchdog. Install the binary
under /usr/local/bin, install the service and timer under /etc/systemd/system,
and place the private token in /etc/boxweave-watchdog/UUID.token.
Substitute the real Box UUID. Review a single invocation first. Start
boxweave-watchdog@UUID.timer only after checking the probe. For recovery,
create a dedicated unprivileged boxweave-watchdog system user without
Incus membership and review the example as a per-instance service drop-in.
Reload systemd after unit changes. Disable the timer to stop scheduling.

## Local hardware watchdog review

    python3 scripts/runtime_health.py
    python3 scripts/runtime_health.py --watchdog-plan 0

The optional --box NAME CLI diagnostic uses the operator's current Incus
context. Use a local restricted project only. Its counters are sampled
independently. The plan command prints a systemd manager drop-in without
opening a watchdog device or installing configuration. It rejects active,
software, unknown-state and nowayout devices. Check firmware, timeout
limits, watchdog ownership, systemd-analyze cat-config systemd/system.conf,
other HA managers and out-of-band recovery first. Never enable two owners.
Only a local administrator during a maintenance window should install the
reviewed plan as /etc/systemd/system.conf.d/80-local-watchdog.conf and
perform a controlled reboot. Verify actual state and timeout in sysfs.
Rollback by removing that drop-in and performing another controlled
reboot. A reset can lose data. Never test by starving a production host.

## Verification

    go test ./internal/native ./internal/control ./cmd/boxweave-watchdog
    python3 -m unittest scripts.test_runtime_health
    python3 scripts/mcp_catalog_docs.py --check

Use disposable installed controllers for real guest lifecycle, negative
permissions, service restarts and operation reconciliation. Physical
watchdog reset and optical link validation require separate lab hardware.
