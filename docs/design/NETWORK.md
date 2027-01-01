# Native networking and directional Peer

BoxWeave manages exact owned Boxes in a restricted Incus Project. Private peer access is denied by default; internet access is independently controlled, including while a confirmed directional Peer grant is active. No arbitrary IP/CIDR/port ACL or host firewall editor. See [security](SECURITY.md), [MCP contracts](MCP_TOOL_CONTRACTS.md) and [installation modes](../getting-started/MANUAL_INSTALL.md).

## Published LAN boundary

Internet-enabled Boxes may initiate unicast traffic to ordinary private LAN
services as well as the WAN over the reviewed exit. Disabling internet disables
both. Peer grants remain directional. Bootstrap and authorized Forward use
separate controls. Host input and routed traffic use a separate inet table.
The pre-Incus fence denies traffic until the lifecycle service verifies the
live bridge, exit and kernel policy. Doctor reports LAN_BOUNDARY_UNVERIFIED on
missing evidence. Preserve the journal and inspect the interface names, markers,
addresses, and nft rules before recovery. Never flush the Host ruleset.

This candidate reserves interface groups 31415 and 31416 for the owner and
one uplink respectively. It requires bridge netfilter passthrough off and
both markers initially unassigned. A changed hardware address or a competing
marker blocks activation. For unresolved cases and the installed acceptance
matrix see the [implementation plan](../development/LAN_BOUNDARY_IMPLEMENTATION.md).

## Revoking established Internet flows

Changing the Incus NIC default action can leave established TCP and UDP
traffic active. The installed update path first observes native completion,
the requested NIC state and static binding. The lifecycle helper accepts
only the operation ID. It independently verifies an owned VERIFYING
box_update with explicit Internet false, native receipt, pinned addresses,
incarnation and local and expanded reject actions.

The helper enumerates both IP families by original source. It excludes
the guest bridge (including Peer and gateway) and non-unicast targets.
Before any deletion it checks managed network overlap, foreign NICs,
owner inventory and host routes. It rechecks the original and NIC before
each exact family/source/destination deletion. All protocols and ports
for that external destination are in scope. There is no reverse purge,
source-wide delete, global flush or caller-selected address. The helper
requires complete readback of both families and a final identity check.
An ambiguous inventory, more than 512 external destinations, failed effect
or residual tuple prevents success. Do not replay an uncertain original.
Recovery cannot infer the separate drain from a matching NIC. Preserve the
original for review. A disabled NIC can already be in effect in this case.

This is a point-in-time check. A conntrack readback cannot establish actual
packet delivery, drain application buffers or prove exclusive control over
other host administrators. Require the installed live-transfer controls.

## Pinned NIC during activation

For ordinary start and restart, the controller keeps an operation-local
copy of the verified Box UUID, host port, volatile MAC and the local and
expanded eth0 definitions. Both native reads before power dispatch must
still match it. An added NIC, address, ACL, VLAN or route change refuses
activation even when the resulting NIC would still pass the generic
private-network check. Stop retains its existing checks. This comparison
does not provide an atomic Incus transaction. Keep post-dispatch
verification and UNKNOWN protection for uncertain effects.

## Retained Forward during power changes

For a pinned Box the candidate can keep confirmed loopback network
Forwards across ordinary stop/start. Admission verifies each original
successful creation and listener claim. It binds a digest of the ordered
set to the power operation. Both native reads require exactly the local
and expanded proxy devices. Completion and UNKNOWN recovery independently
recheck the set and original pins. Device drift keeps recovery blocked.
An empty ledger requires zero local and expanded proxy devices on start
and restart. An unclaimed proxy blocks activation and recovery of an
uncertain activation. Stop without claims remains available for containment.
No power action creates, revokes, or republishes a Forward through the API.

The Host listener disappears while the Box is stopped. The ledger still
reserves its endpoint against other BoxWeave claims. An unrelated Host
process could bind the port during that time. Check application identity
after restart. External binds, Unix sockets, unverified originals and mixed
sets containing those cases require separate dependency review. Restart,
update, rebuild and snapshot restore retain their existing restrictions.

## Scoped Peer v2 (sole current v1 architecture)

Scoped Peer v2 uses a dedicated UUID-derived ACL per Box incarnation. There is no supported shared-ACL mode or fallback. The initial quarantine policy is a temporary fail-closed preparation boundary, not shared-ACL Peer execution. Legacy or mixed installations are refused; retained security requirements are verified against Scoped behavior.

- Create uses stopped quarantine, exact UUID/incarnation and an independent UUID-derived ACL and static dual-stack binding before start. New Boxes default to boot.autostart=true; explicit false is preserved.
- A grant/revoke names two owned UUIDs and one direction. Controller stages the original and claims; bounded Root helpers independently verify ledger, ACL/ETag, addresses and kernel inventory. No arbitrary Root command.
- Grant prepares ACLs and directional conntrack cleanup under deny, then allows last. Revoke denies first, cleans that direction/ACLs and publishes verified policy before SQLite settlement. Reverse/unrelated flows and boot settings are preserved under verified conditions; no whole-Project STOP fallback.
- Root guard restores policy before Incus starts; partial originals fail closed. The released forward-v2 policy can boot Incus in a verified no-grant degraded mode only on a proven cold boot with trusted initial scope and exclusive guard table absence. BoxWeave writers remain fenced and original history is unchanged. If no restrictive kernel proof exists, the guard remains a hard startup prerequisite. Inspect originals; do not remove journals or replay UNKNOWN.
- Delete cleans only exact dependencies and verifies native absence/retired lineage; scoped addresses are held against reuse.

See [N5 delivery](../history/development/V1_PR178_N5_DELIVERY_2026-11-23.md), [N4 fault evidence](../history/development/V1_PR178_N4_INSTALLED_FAULT_ACCEPTANCE_2026-11-23.md) and [Doctor/Recover](../process/DOCTOR_RECOVER.md). No migration or downgrade crosses the Schema 10 clean baseline. Supported future reviewed upgrade and downgrade pairs must preserve the verified scoped policy within the compatible lineage; no automatic network rollback. Full retirement requires original preimage and completed MCP cleanup; see [maintenance](../getting-started/MANUAL_INSTALL.md).

## Capacity

1,024 owned Boxes is a logical limit, not physical capacity. Retired identities are bounded at 8,192; held addresses can exhaust sooner. No safe automatic reuse or compaction. At most 32 retained directional grants, including REVOKED; same-incarnation regrant reuses its row. Root history is bounded at 8,192 with reserve for active revokes. Synthetic ledger tests are not 1,024 physical guests or 8,192 real transitions. The current implementation reserves a future retired identity record for each owned or unresolved Create before admitting another Scoped Create. This preserves ordinary Delete headroom; it does not release address holds. Doctor and host_status separately report live slots, IPv4 union upper bound, identity reserve, retained Peer directions and remaining grant-history upper bound with revocation reserve. LOW means at most 20% remaining. Address reuse and authenticated history checkpointing are separate [unapproved reclamation proposals](../history/development/PR188_H4B_RECLAMATION_DESIGN.md). Existing /24 bridges are not silently enlarged; reviewed fresh native bootstrap can provision a /21 under exclusive conditions.

## Historical Legacy mode (not a current runtime)

Earlier installations used a shared ACL and separately reviewed Root/PRS workflow, not the scoped guard. Those installed builds had separate Host-local review requirements; consult their original version-bound evidence. Never apply legacy all-consumer/shared-ACL remedies to scoped installations. Historical IPv4 reuse, IPv6 NDP, anti-spoof, ETag and global Scriptlet experiments are [archived](../history/README.md), not current scoped failures.

## Native forwarding

An exact instance-owned non-NAT Incus proxy publishes an owned Box service to its current Host. Listen and connect are independent TCP, UDP or Unix stream endpoints; UDP listen requires UDP connect, yielding seven supported combinations. Network endpoints default to IPv4 loopback and guest network targets are restricted to that loopback. External Host network binds need explicit acknowledgment and approved service/native policy. Unix listeners use an allocated private Host pathname `/var/lib/boxweave/endpoints/<forward_id>.sock`; arbitrary Host paths and reverse proxies into the Box are not supported. Guest Unix targets may use a canonical absolute path or an explicit `@abstract` name. Native verification is not a general application/FD compatibility guarantee. New installer-created services default to all; existing units/manual serve keep observed policy. No managed DNS, TLS, Caddy, website routing or reverse proxy. The optional external transport for MCP is described in the [connection guide](../getting-started/CONNECT_MCP.md); it is independent of these application forwards. Native device proof is not application listener, LAN or public IPv6 reachability. See [Forward policy](../history/development/V1_FORWARD_ALL_POLICY_2026-11-21.md), [usage](../getting-started/USE_BOXWEAVE.md) and [acceptance](../verification/ACCEPTANCE.md).

### Endpoint combinations at a glance

| Host listen endpoint | Guest TCP | Guest UDP | Guest Unix stream |
| --- | --- | --- | --- |
| TCP | Supported | Supported | Supported |
| UDP | Not supported | Supported | Not supported |
| Managed Unix stream | Supported | Supported | Supported |

These are native supported endpoint pairs on matching published Schema 10 builds, not
a promise that arbitrary applications understand the resulting transport.
A compatible Host process can consume a managed Unix listener without
requesting a user-chosen Host socket path. For a TCP browser preview,
prefer a loopback network listener and verify the actual application.
Use a directional Peer grant, rather than a Host forward, when two
owned Boxes need private communication. See [examples and result
verification](../getting-started/PROJECT_RECIPES.md#2-preview-a-multi-box-application).

## Physical interfaces

[Operator-granted physical devices](../getting-started/DEVICES.md) belong to
the guest network administrator. ACL, Forward, Peer and internet status
cover the managed eth0 path only. An OpenWrt guest can route between its
ports. Treat all its reachable networks as exposed. The operator must
reserve unused interfaces and verify their return after stopping the Box.

Physical NICs use `box_device_apply` with `type=nic`, `nictype=physical`,
the permitted Host parent and a separate guest interface name. Reservations
cover this controller and Project; native administrators and other Projects
are not locked by the controller. Managed networking and passthrough may
coexist, but connection tests must bind to the intended interface. See
[device configuration and verification](../getting-started/DEVICES.md).
