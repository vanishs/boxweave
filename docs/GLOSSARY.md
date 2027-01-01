# Glossary — BoxWeave v1 terminology

Use this glossary in onboarding, design and acceptance documents. Older dated experiments may use superseded wording.

| Term | Precise meaning |
| --- | --- |
| **Human / operator** | Person who controls the host, Incus, approvals, credentials, networking and public exposure. |
| **Agent / MCP client** | ChatGPT or another coding client that calls typed MCP Tools; usually runs **outside** a Box. |
| **Box** | Exact native UUID-registered, **BoxWeave-owned Linux Incus container**; never synonymous with any host container or VM. |
| **Host / layer (L0, L1, L2, …)** | Host is relative to the controller: the physical L0 machine or a containing Box at any supported depth. Host-local means inside that controller's own host. See [nesting](design/NESTING.md). |
| **Nested BoxWeave / BoxWeave-on-BoxWeave** | An independent BoxWeave controller installed inside an authorized Box. Each layer keeps its own Incus, credentials and MCP endpoint. `security.nesting` does not prove nested Incus or per-depth AppArmor isolation. See [user guide](getting-started/NESTED_BOXWEAVE.md) and [results](verification/NESTED_BOXWEAVE_RESULTS.md). |
| **Controller** | Single Go runtime, local CLI, policy and durable SQLite state for one confined Incus Project. |
| **Incus** | Operator-managed daemon/API implementing guest lifecycle, native network/storage and Exec. |
| **Project** | Incus-scoped namespace; the service user is confined to `user-<UID>` through the non-admin Incus socket, not simply a query selector. |
| **Profile** | Incus instance default configuration; the restricted Project's `default` Profile contains reviewed root disk and NIC. |
| **Pool / storage driver** | Incus storage pool and implementation (`btrfs`, `dir`, `zfs`, `lvm` ...). A mount path does not determine storage driver/quota capability. |
| **Bridge, NIC, ACL** | Native managed private network, attached Box virtual NIC and access-control rules; actual packet isolation needs separate testing. |
| **MCP / tool** | Model Context Protocol, the bounded Agent-to-BoxWeave interface. Not a host-shell or generic REST admin API. |
| **`/mcp`** | Single authenticated Streamable HTTP endpoint; local default `127.0.0.1:18650/mcp`, optionally tunneled with external HTTPS. |
| **Bearer / management Actor** | Independently revocable credential granting full management of this controller's owned Boxes; no admin/viewer roles or application permission scopes. |
| **Scoped Peer v2** | Current v1 network architecture with independent Box ACLs, bounded Root guard/lifecycle helpers and routine directional MCP grant/revoke. Not the legacy RC13 mode. |
| **Doctor / Recover** | Local read-only diagnostic and evidence-bound recovery CLI entries; operation_recover also supports inspect, unlock, optional reconcile, fixed reviewed Project repair and eligible UNKNOWN Create abandonment. Unlock retires protection and leaves the original UNKNOWN. No general remote host administration. |
| **Image / snapshot / backup** | Reusable owned root image, point-in-time owned root snapshot, or portable root-only backup; independent volumes have separate lifecycles. |
| **Volume** | Independent custom filesystem storage with its own lifecycle, snapshots and, in v1.3.0, portable backups and detached file workflows on eligible hosts. |
| **Device passthrough** | Operator-approved hardware node or NIC attached to an owned Box. Separate from GPU selection and filesystem sharing. |
| **Host Shares** | Per-generation operator publication at `/mnt/shares`; read-only root with explicitly writable children on matching builds. |
| **Artifact** | Controller-managed sealed portable data object; file, image, root backup or supported Volume backup. Not an arbitrary Host file or automatic client download. |
| **Embedded OAuth** | Optional browser approval/credential-issuance path in same Go service, not an identity platform or separate MCP endpoint. |
| **Public origin** | Exact external `https://hostname` configured locally for OAuth, **without** `/mcp`, query, or trailing path; full client MCP URL ends in `/mcp`. |
| **Tunnel** | Optional operator-managed transport, e.g. Cloudflare HTTPS or SSH port forwarding. Not part of BoxWeave installation or native guest forward management. See [connection options](getting-started/CONNECT_MCP.md). |
| **Tracking ID** | Generated request correlation identifier, not the durable mutation identity. |
| **Idempotency key** | Client-reusable mutation key; changing it after a timeout may duplicate native effects. |
| **Operation ID / journal** | Original durable asynchronous write receipt, native evidence, status and bounded output; queried after reconnect. |
| **UNKNOWN** | Native mutation's final state cannot yet be proved. Preserve its original identity; do not auto-retry. Unlock can retire that original's protection without changing the UNKNOWN result. |
| **`service_ready`, `mcp_ready`** | Restricted actor/Incus API and MCP/SQLite **service installation** readiness; not proof of Box create ability. |
| **`native.ready`, `doctor ready`** | Stronger native operation admission prerequisites; not Guest image, packet enforcement or quota proof. |
| **`native-prepare`** | Separately reviewed root-local Project/Profile/exclusive-ACL preparation on **empty owned** Project, with digest and journal. |
| **`native-prereq-verify`** | Matching-digest review of eight real Incus configuration checks; separate packet witness required. |
| **RC / stable publication** | RC is a development prerelease; a stable candidate, scoped acceptance, actual verified publication and default-selector promotion are distinct. `V1_PUBLISHED_RELEASE` is promoted only by separate review after verified publication; consult the actual file for current selection. |
| **HOST_POSTFLIGHT / HOST_GO / S5** | Historical target-specific host and release-stage terminology; not executable stable-publish switches. Preserve actual host evidence and safety requirements; current release disposition follows [#170](https://github.com/vanishs/boxweave/pull/170#issuecomment-7373015983). |

Related: [manual install](getting-started/MANUAL_INSTALL.md) · [architecture](design/ARCHITECTURE.md) · [Operations](design/OPERATIONS.md) · [product boundary](decisions/PRODUCT_BOUNDARY.md).
