# Permanent core: sustainable Agent development loop

BoxWeave enables a coding Agent to create and manage an owned Linux container, develop and test code, recover outputs, fix problems and rerun acceptance. This applies to independent [BoxWeave-on-BoxWeave](../design/NESTING.md) installations at any supported depth. It does not require a resident Guest Agent, SSH server, general hosted Git service or a separate controller.

## Real minimum workflow

1. **Create** a reviewed Ubuntu LTS Box using `box_create` with configured resource defaults, optional `nesting=true` and default `start=true`. Receipt is async and contains original Tracking ID/operation ID. Do not call the Box ready until native state and guest Exec readiness are observed.
2. **Fetch source** using a guest `git clone` through typed `box_exec`, installing build tools *inside the guest* as needed. Do not add repository upload or Git credential services to BoxWeave. Private repo secrets must not appear in controller logs.
3. **Read/edit basic files** with bounded `box_file_list`, `box_file_search`, `box_file_read`, `box_file_apply(mode=create)` and staged `box_file_transfer`. Conditional replace/delete remain UNSUPPORTED without safe native point-of-use validation. For patches and larger refactors use guest Git/shell commands via `box_exec`; do not maintain a text-patch parser.
4. **Build/test** via guest-root async `box_exec` with typed argv, bounded guest cwd/env/timeout/stdout/stderr; no host shell. Use `operation_get(wait_ms)` for bounded read-only progress/phase/error summaries and `operation_output_get` for capped original output and exit status after reconnect.
5. **Fix/retest:** a nonzero guest test exit is a completed failed test, not a lost transport result. Correct the file and rerun. Use `operation_cancel` for proven queued-undispatched cancellation; active cancellation is capability-dependent and requires verified termination; see [operation contract](../design/MCP_TOOL_CONTRACTS.md#box_exec-and-operation-tools). Preserve the original UNKNOWN; inspect it and unlock if later work must proceed. Never duplicate a possibly dispatched action. Reconcile only when independent evidence later proves the outcome.
6. **Publish for testing when needed:** start a persistent Hello World/API server under the **guest's own normal service manager** (e.g. systemd) via bounded guest Exec; a command that exits does not itself guarantee a lasting service, and BoxWeave does not supervise guest processes. Native `endpoint_forward_create` publishes a typed Host TCP/UDP or managed Unix listener to an owned Box endpoint. Its loopback default is not LAN-accessible; explicitly bind an L0 LAN IP and test from a separate LAN machine (host firewall/routing may block it). If test service A must privately call B, `box_peer_set` temporarily allows directional A->B; revoke when done. There is **no Caddy**, managed domain, proxy or custom network ACL editor.
7. **Verify independently:** preserve source SHA, installed binary/module versions, exact Box UUID, idempotency key, original Tracking/Operation IDs, output/exit and native Box/forward/peer post-state. After a failed `box_delete`, read the original Operation stage, Box state and surviving/removed forward separately; do not blindly retry or erase the evidence. Repeat inside an appropriately nested Box to validate a candidate BoxWeave without altering the outer controller.

## Explicitly not necessary

Bounded file search/transfer, owned images, clones, root snapshots/backups and independent volumes extend the core workflow. See [the tool catalog](../design/MCP_TOOLS.md). A built-in patch engine, unbounded transfer, independent diagnostics service, special IDE, tenant/RBAC, per-Box Tokens, process supervisor, idle auto-wake, website manager, Caddy and general backup orchestration are outside current scope.

## Security and acceptance

Any independently revocable, explicitly approved management credential may Exec as guest root and therefore edit any guest files allowed by Incus confinement; another authorized Actor may also read managed guest files and output (sensitive). There is no viewer role or separate file/read Tool permission tier. Never grant access to the current controller's own host filesystem or foreign Project/Box/port/peer resources through its product MCP interface.

Test the complete create -> clone -> file read/change -> deliberate failing guest test -> inspect original output -> correct -> successful test -> demonstrate owned port forwarding and peer allow/revoke -> independently verify and delete owned test resources. Test native race/unsupported file semantics, unsupported isolation, client disconnect, lost native receipt, token revocation, independent nested behavior and real resource cleanup.

See [MCP catalog](../design/MCP_TOOLS.md), [native tool contracts](../design/MCP_TOOL_CONTRACTS.md), [operations](../design/OPERATIONS.md) and [permanent boundary](../decisions/PRODUCT_BOUNDARY.md).
