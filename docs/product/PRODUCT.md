# Product definition — small by design

BoxWeave is a single-host, agent-first Incus Linux-container controller. One installation manages only the resources it owns. A nesting-capable Box may run its own independent controller where native capabilities permit; the parent does not administer the inner controller.

The core experience is a reliable development loop: create a Box, inspect and work with files, run guest commands, obtain original output and exit status after reconnect, fix and retest. A single MCP client can compose several Boxes, preserve or reuse environments, and manage independent storage. No guest-resident agent or SSH dependency is required.

BoxWeave exposes MCP tools for lifecycle, guest Exec and bounded files, images and aliases, clones, root snapshots and backups, portable import/export artifacts, independent volumes, logs/metrics, directional peer grants, TCP/UDP forwarding, and durable operations and recovery. See [tool catalog](../design/MCP_TOOLS.md) for precise contracts and [status](../STATUS.md) for release identity.

The authenticated Streamable HTTP endpoint is local by default. Embedded OAuth and local Bearer credentials are independently revocable full-management credentials for owned resources, not per-Box roles. External HTTPS and tunnels remain operator-managed. The Go implementation uses official MCP and Incus SDKs, native ownership checks and durable SQLite operation receipts.

The reviewed installer can reuse compatible initialized Incus and preserve unrelated workloads. See [installation and maintenance](../getting-started/MANUAL_INSTALL.md) for supported upgrades and retirement.

Networking stays deliberately small: private peer access is denied by default; directional grants and native port forwarding connect owned workloads. No managed website proxy, DNS, certificates, generic host administration or multi-host orchestration. See [scope](SCOPE.md) and [boundary](../decisions/PRODUCT_BOUNDARY.md).

For users: [quick start](../getting-started/QUICK_START.md) and [usage](../getting-started/USE_BOXWEAVE.md).
