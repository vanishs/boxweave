# Security and ownership — small fixed policy

**Published LAN boundary.** Treat every device on the approved exit as reachable
by an internet-enabled Box unless independently protected. Inventory remote
workloads and tunnels sharing that path before approval and before changing
routes. The static prefix list cannot discover new routed workloads. Keep
unverified topologies out of service. See [network controls](NETWORK.md).

**Invariant:** A BoxWeave MCP caller, with any valid management credential, can inspect or mutate **only** this layer's BoxWeave-owned Incus resources and their approved consequences. It cannot acquire host shell, foreign Incus admin, general host file, parent BoxWeave or arbitrary network/Caddy authority.

**Multi-Agent continuity does not expand authority.** Verified `actor_id`/`token_id` is from server authentication; `work_ref`, `agent_ref`, clientInfo, MCP sessions and future Task handles are never credentials, ownership grants or a reason to read other controllers. For `operation_list`, restrict the permitted controller/layer/owned resources **before** filtering and pagination; preserve bounded Exec output limits. Use separate revocable credentials for trustworthy per-Agent attribution, and never log raw guest args/tokens/prompt chains. [Design](AGENT_OPERATION_CONTINUITY.md) and [TC security cases](../history/verification/CONTINUITY_ACCEPTANCE.md).

The following is the runtime contract for each controller, not a restriction on ordinary authorized administration inside a development Box. Host, native daemon and foreign resources are relative to the selected controller; see [nesting](NESTING.md) and [development autonomy](../../AGENTS.md#development-autonomy).

## Owned native boundary

- Confirm exact Incus instance UUID/incarnation and local SQLite ownership before sensitive calls. Names/IPs are not identities; reuse cannot attach old peer grants or forwards. A restricted Incus Project assists isolation but is not by itself ownership or private packet isolation proof.
- Only BoxWeave-owned Boxes, images, root snapshots/backups, independent volumes, artifacts, native forwards, directional peer grants and relevant operation receipts may be exposed. Existing unrelated Incus instances/projects/networks remain unmanaged. SQLite loss/corruption fails closed and requires host-local independently verified recovery.
- The only outbound Artifact delivery exception is authenticated exact owned SEALED file Artifact delivery into the fixed private installed delivery directory. CLI and MCP share an exclusive publisher, digest/readback, 1 GiB and 128-file budget and cross-process lock. No arbitrary Host read, path, overwrite, automatic execution, or credential expansion.
- Guest-root `box_exec` can read/write/delete guest files even if those file actions are not individually exposed. Guest root is not host root: deny privileged container configuration, arbitrary host mounts, arbitrary Unix socket bind, arbitrary devices, raw Incus API pass-through or arbitrary host shell/file operations.
- Host Shares (Layout v2): newly created Boxes receive an initially empty, generation-specific read-only publication under `/mnt/shares` by default. Only the trusted local Host operator populates the fixed root-private input. BW independently checks the exact generation and publishes the root readonly and supported children readonly by default, always nosuid/nodev, with one-way local propagation; no MCP caller-supplied Host path or public enable API. Published pathname Unix sockets can carry live IPC: read-only is not IPC isolation, and operator publication is an explicit trust decision. The native restricted Project's view-prefix grant is not per-Box delegation against a native Project administrator. Existing Boxes retain their original devices; new generations do not inherit input, even on same-name recreation or portable root import. Withdrawal never erases operator input, and unsupported mount/lineage states are refused. See [Host Shares](../getting-started/HOST_SHARES.md).
- Only the local operator delegates writes by placing entries in the private rw/UUID root. The guest root stays read-only. Reject duplicate names and nested writable mounts. Any actor with guest execution and sufficient mapped permissions can edit or delete shared data. See [operator procedure](../getting-started/HOST_SHARES.md#writable-entries-under-the-same-guest-root).
- Private Bridge NIC ACL rules rely on native address matching because Bridge ACL group selectors are unsupported; make current Box UUID -> NIC -> IPv4/IPv6 bindings and anti-spoof controls an explicit proof obligation. Revoke/withhold grants if addresses change without verified atomic policy convergence. Never claim a Box UUID is itself a native ACL selector.
- Private traffic between managed Boxes is denied by default with actual IPv4/enabled IPv6 enforcement; controlled IPv6 disable or Box creation/start refusal if enforcement is unsupported. Simple `box_peer_set` may explicitly allow/revoke one directional owned Box pair. Never edit arbitrary CIDR/IP/host firewall.
- Native endpoint forwards accept only an owned Box UUID and independent typed Host listen/Box connect endpoints. Unix stream Host listener paths are allocated from the original Forward ID under the private managed namespace; arbitrary Host paths, raw proxy configuration and reverse publication into the Box are refused. `box_delete` must also clean up and verify **only** that Box's managed dependent forwards and peer grants. A partial delete keeps the original incident evidence and refuses unsafe rollback or foreign cleanup. In the P0 instance-owned proxy-device backend, deleting an instance also removes its native device; verify no stale BoxWeave ledger claim or unrelated host listener. Orphan *network-forward objects* are only relevant if that separate backend is explicitly introduced later. Explicit host public bind is an administrative exposure event; default local bind where possible, reject foreign port/device claims and collisions.
- Independent nested installations receive no inherited socket, Token or parent service authority. A Box containing an inner BoxWeave is an ordinary parent-owned Box with standard lifecycle/destructive rules.

GPU exception: the dedicated restricted Project permits native GPU devices, while default profiles and new Boxes remain GPU-free. Only exact observed PCI GPU selection on a stopped owned Box is exposed; devices may be shared. Eligibility requires a uniquely identified card and matching DRM render character-device metadata visible in the controller's own host namespace. A native resource report can reflect an outer host's sysfs GPU inventory even when no GPU is delegated to the inner host. The controller does not open the node, change permissions or prove guest access, driver functionality or workload compatibility. Removing a verified attachment does not require the GPU to remain present. This expands the controller's native authority and the guest kernel attack surface; the Project permission is not a per-card restriction, a render-only grant, or an exclusive quota. No arbitrary devices, privileged containers or admin socket fallback. New Boxes, including Clone and Import, must independently prove no managed or inherited GPU device or marker. Image and backup root data do not authorize GPU assignment; native backup metadata may record the original configuration but the portable-root importer does not apply it. Snapshot restore and rebuild currently require a verified GPU-free stopped Box (detach the GPU first, then explicitly reattach if eligible); drift is refused rather than silently adopted. Stop and owned Delete do not require the GPU to remain available. The GPU Start/Restart preflight governs BoxWeave MCP dispatch, not Incus native host-boot autostart; the latter remains an independent native lifecycle and GPU-configured reboot has not been accepted.

GPU configuration is not GPU isolation. Native physical devices can expose more than render nodes, and sharing gives no hardware memory/compute quota or hostile-tenant separation. Host-local inventory metadata is not a guarantee of nonroot permissions, nested Start or driver/workload functionality. Do not widen unix-char, PCI, privileged-container or admin-socket permissions as a fallback. Physical Intel evidence is scoped; AMD/NVIDIA, nonroot and recursive workload acceptance are separate. See [GPU contract](MCP_TOOL_CONTRACTS.md#shared-gpu-candidate) and [P5 evidence](../development/GPU_SUPPORT_PLAN.md).

## Native SDK and Root authority

The confined nonroot incus-only service uses the per-user socket. Verify exact restricted Project, owned UUID, native capabilities, allowed proxy/nesting settings and actual packet isolation. UseProject alone is not authorization. The [Scoped network contract](NETWORK.md#scoped-peer-v2-sole-current-v1-architecture) defines original-bound guard/lifecycle and native/kernel validation. No arbitrary Root operations are exposed. Historical TLS and daemon-global Scriptlet experiments are retained as [historical evidence](../history/README.md), not authorization to change current daemon-global settings. See [network](NETWORK.md), [Incus integration](INCUS_INTEGRATION.md) and [maintenance](../getting-started/MANUAL_INSTALL.md).

## Minimal access control

- Local bootstrap issues independently revocable authenticated management credentials. OAuth grants retain a stable Actor across refresh; manual credentials each identify their own Actor. There are **no** application permission Scopes, viewer/admin roles, per-Box Token grants or separate per-Tool rights.
- Each approved Actor may read, change, Exec inside and delete **only** this Layer's owned managed resources. Reads and guest-root Exec are sensitive; preserve Layer/Project/UUID isolation, credential expiration, revocation and original-operation visibility boundaries.
- Revocation rejects new requests and provably undispatched queued operations. It does not imply that a dispatched/possibly dispatched operation was stopped, rolled back or resolved. A revoked Token cannot fetch old receipts; a valid authenticated Actor within the same Layer can inspect redacted audit evidence.

## MCP and async safety

- Bind authenticated Streamable HTTP MCP to `127.0.0.1` by default. Inner BoxWeave's localhost MCP is not reachable by addressing its bridge IP from the parent; a guest-local, separately authenticated test client may run as ordinary software under the parent's authorized guest Exec. Operator-managed HTTPS proxy/Cloudflare Tunnel is separate; enforce Token, size/rate and Origin/trusted-proxy checks regardless.
- Every mutation requires caller-provided reusable idempotency key; same actor/key/intent returns original Tracking/Operation IDs and conflicting reuse is denied. Go context is propagated through native adapters, but disconnected caller context does not undo accepted durable work.
- All accepted mutations persist safe intent before effect, cap output and retain UNKNOWN on ambiguous native results. UNKNOWN protection can be retired by authenticated MCP `operation_recover mode=unlock` or host-local CLI unlock. Unlock is ledger-only: the original UNKNOWN outcome and key remain unchanged, and Incus is not modified. Historical contained-local close remains available as a narrower reviewed leaf and is not required to unlock. Historical challenge-based procedures are not a current fallback. Provenance does not grant authority; synthetic injection is restricted to a separately tagged, enrolled disposable lab with an existing active actor, never ordinary MCP or release builds. See [approved procedure](../process/UNKNOWN_MANUAL_RECOVERY.md). Verify post-state; no blind replay of create/delete/Exec/forward changes. `operation_get` includes small redacted diagnostic summary. Detailed controller logs stay in the local protected CLI. Existing MCP operation_recover also provides supported evidence-bound reconciliation, fixed Project repair and eligible UNKNOWN Create abandonment. **No separate diagnostics MCP service**.
- Guest file list/search/read/exclusive create and staged transfer use bounded guest-path and native safety checks; conditional replace/delete remain unsupported. No built-in patch engine or host fallback. Fail UNSUPPORTED when native safe overwrite/delete cannot be verified.
- Automatic dependency reconciliation is host-local and explicitly invoked. Reuse/manage an existing Incus daemon without unapproved shared service disruption, and never adopt arbitrary existing instances. No Caddy dependency or automatic host reboot.

## Negative acceptance

Test foreign Box UUID/host file, raw Incus settings, old IP/name reuse, unsafe guest file symlink/hardlink, unauthenticated/expired/revoked Token Exec/write, revoked queued/active operations, uncontrolled IPv4/IPv6 paths, foreign port listener, public bind authorization, nested parent/sibling privilege, duplicate idempotency and UNKNOWN. Refusals must have independent no-side-effect evidence.

See [scope](../product/SCOPE.md), [MCP tool contracts](MCP_TOOL_CONTRACTS.md), [network](NETWORK.md), [operations](OPERATIONS.md).

## Operator-granted devices

[Device grants](../getting-started/DEVICES.md) explicitly delegate Host
hardware to trusted Box administrators. A Unix device can expose Host data,
kernel drivers or raw storage. Physical interfaces can reach external
networks regardless of managed egress. Never enable grants on an untrusted
tenant. Keep the restricted Project, with exact per-class source grants.

The grant is Project-wide for authorized mutating clients; it is not a
per-Box credential policy. Unix character nodes may be shareable. Raw
block access does not reserve a disk or protect its contents against other
consumers. A physical NIC has a controller-scoped parent reservation but
its traffic is outside the managed eth0 policy. Revocation does not detach
an already running device. Stop, detach and restore the original policy
with the operator before maintenance. Existing driver, kernel and native
permission requirements still apply.
