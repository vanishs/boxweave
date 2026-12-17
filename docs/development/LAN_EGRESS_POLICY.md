# Routed LAN egress: topology policy candidate

**Task dispatch:** [PR304 executable task plan](PR304_TASK_PLAN.md) is the detailed
implementation, dependency, acceptance and handoff checklist for LAN P1–P8.
A task ID alone selects its corresponding section there.

## Problem and scope

On v1.7.1 a Box with `internet=true` cannot reach ordinary LAN equipment
(e.g. an HTTPS door controller at 192.168.9.230). The host can reach that
address but the Box's native ACL rejects 192.168.0.0/16. This is not a
missing NAT setting. The historical policy intentionally denies routed
private/reserved destinations to protect other native Projects. It
confuses address classification with resource identity.

The target contract is default-deny Box-to-Box and cross-Project workload
traffic, explicit directional owned Peer access, ordinary LAN and WAN
egress with `internet=true`, no new network authority for MCP callers,
and independent host protection. With `internet=false`, ordinary
egress remains denied; the existing authorized Peer behavior remains.

## Candidate (not activated)

`internal/lanpolicy` is a pure candidate compiler for a reviewed
topology inventory. It rejects exact owned and foreign workload ranges
(including public-addressed workloads) and host addresses, not all
RFC1918, shared, ULA or benchmark space. It permits only exact verified
same-bridge Peer endpoint carve-outs; the direction still depends on the
existing scoped ACL/Guard. It protects link-local IPv4/metadata and
protocol-local addresses; IPv6 link-local and multicast need separate
on-link enforcement. IPv4 multicast stays denied provisionally, pending
discovery-specific controls. IANA lists 192.0.0.9 and 192.0.0.10 as
globally reachable, so a blanket 192.0.0.0/24 reject is not appropriate.

The pure compiler cannot attest its input. No production caller is wired
to it in this change. No existing ACL, Guard, installer, runtime, or
migration behavior is changed. Do not deploy this draft as a fix or edit
managed ACLs manually.

## Required integration before merge

1. Root-only gather and verify all-Project networks, native NIC identities,
   guest-facing host interfaces, host-local addresses, routes (including
   policy routing, VPN and unmanaged networks) and owned bridge scope.
   Refuse unknown workload topology. Do not infer authority from a CIDR
   or an interface name. Inventory drift must not expose a foreign workload;
   use independent kernel enforcement keyed by actual ingress/egress
   boundaries and a verified host-local policy for ambiguous routes.
   Foreign routed workloads behind external routers require an explicit
   deployment review. Prevent host-forward/hairpin paths from bypassing
   default Peer isolation unless separately authorized.
2. Define a versioned policy identity and durable root transaction to
   install the guard before any relaxation; no silent reinterpretation
   of historical receipts/digests. Extend fresh install, create, peer
   grant/revoke, lifecycle, boot fallback, diagnostics and recovery to
   derive and independently check the same versioned policy. Retain
   IPv4/IPv6 anti-spoofing, exact endpoint identity and quarantine.
3. Implement reviewed existing-install migration, with stop/fence or
   equivalent fail-closed convergence and rollback evidence. Maintain
   old policy verification for existing installations until migrated.
4. Test actual packets, not just generated ACLs: directly connected and
   routed LAN, other private and globally addressed Project networks,
   host services and metadata, IPv4/IPv6 peer grants/revoke and
   internet=false, DHCP/DNS/RA, link-local bypass, broadcast/multicast
   discovery, NAT/hairpin/forward interactions, route/interface changes,
   same-address reuse, stop/start, cold boot, interruption, upgrade and
   recovery. Use isolated L0 nested native lab; no production effects.

Historical code: `internal/install/native_scope_common.go`,
`network_peer_policy.go`, `network_peer_scoped_guard.go`,
`network_peer_global_overlap.go`; policy contract:
`docs/design/NETWORK.md`, `docs/design/SECURITY.md`.

IANA: https://www.iana.org/assignments/iana-ipv4-special-registry/

## P1 native inventory candidate

`internal/install/network_lan_inventory.go` adds the read-only, local-root
Incus half of topology discovery. It resolves the network namespace from
each Project's actual `features.networks` and inventories managed bridge
prefixes plus expanded NIC attachments across all Projects. A dynamic
lease is protected by the entire verified foreign bridge boundary, not
by a transient lease list. Globally addressed foreign bridge prefixes
are included. Incomplete identities, conflicting owner ranges, unsupported
network types, external bridge ports, unmodeled routed prefixes and
unverified NIC attachments refuse the candidate; they do not modify the
foreign Project. The candidate currently models managed bridges only.
These refusals are not a new product runtime allowlist.

The native reads are not atomic and do not attest Linux routes or
interface identities. The next P1 change must reconcile them against
the kernel, including all routing tables, rules, multipath/nexthops,
bridge port membership and host-local addresses, without assuming that
an interface name or RFC1918 subnet identifies a workload.

### Independent enforcement requirements

- The routed guard must be scoped to this controller's actual ingress
  boundary, with default deny for unclassified egress interfaces and
  routes. Never authorize an uplink simply because it is not a known
  Incus bridge. A new/unreviewed bridge must not become an implied LAN
  uplink. Validate live boundary identity and topology changes; an
  interface name or a one-time inventory digest is not a lifetime pin.
- The guard must see effective post-DNAT destinations before permitting
  routed traffic; same-bridge L2/Peer protection remains independent.
  Conntrack state alone is not authorization to forward to a foreign
  workload or revive revoked Peer access. Stress hairpin, proxy and NAT
  paths separately, preserving legitimate authorized inbound Forwards.
- Host-local INPUT needs independent protection, including addresses on
  other interfaces and IPv6 link-local. Permit only reviewed
  infrastructure service tuples (DHCP/DNS/ND/RA as applicable), not an
  arbitrary gateway-address carve-out. Validate mandatory protocols
  separately from ordinary application traffic.
- Physical LAN/VPN routes that can reach external workload networks are
  not inherently trusted. A local Incus query cannot identify arbitrary
  workloads behind another router; deployment-specific boundary review
  and supported fail-closed handling are required.
- Keep the legacy ACL unchanged until the independent routed guard,
  host protection and migration are implemented and verified. Neither
  candidate inventory nor pure compiler tests establish live readiness.

### P1 kernel observation candidate

`internal/install/network_lan_host_inventory.go` adds bounded read-only
local-root Linux observation of link indices, names, master/peer
relationships, interface addresses (including IPv6 link-local), both
families' all-table routes and policy rules, and nexthop objects. Route,
rule and nexthop JSON attributes are retained rather than reconstructing
a lossy main-table-only view. Inconsistent direct link references and
malformed/missing dumps are refused. An inner Host may have a veth uplink
whose peer is outside its namespace; this is not inherently foreign
workload traffic. These observations alone neither classify uplinks nor
prove stable kernel identity or enforce any boundary. Multipath,
policy routing selectors, nested nexthops, route encapsulation and
changes between observations still require semantic admission and
independent enforcement. The read-only smoke test uses
`BOXWEAVE_TEST_LAN_HOST_READ=1` on an explicitly selected owned Linux lab.
It is not an installed packet or migration acceptance test.

### P1 reconciled boundaries and route guard candidate

The reconciliation candidate binds each managed Linux bridge to its
exact native gateway/prefix and each active Incus NIC's volatile
host-side veth to a kernel port on that bridge. Missing or extra
bridge ports, ambiguous lifecycle, overlapping prefixes, host address
drift and unverified link kinds are refused. A stopped NIC's stale
volatile name is not treated as an active port. No non-workload
interface is automatically an uplink; the root deployment review
input must independently identify a physical or relative nested
uplink. The review input is not exposed to MCP and is not persisted yet.

All-table route review classifies each observed path, including inline
multipath and lookup policy rules, as workload, reviewed uplink,
protocol-local, non-forwarding or fenced. It does not predict the
kernel's per-packet routing decision. Unmodeled named nexthop objects,
encapsulation, unsupported selectors/actions and conflicting gateway
or workload paths refuse the candidate. VPN/tunnel/VRF and external
routed-workload semantics still require review before activation.

The pure inet nftables guard compiler produces controller-scoped
FORWARD and INPUT chains. Both bridge name and index dispatch to
strict identity checks. Routed owner traffic is denied before the
reviewed uplink/conntrack direction permits; DNAT and workload/host
destinations are fenced, and other output paths default drop.
Unsolicited routed ingress is denied; reply and narrowly typed related
ICMP are separate from authorization of a new flow. Host INPUT only
permits candidate DHCP/DNS/ND tuples, not every gateway service.
This does not alter existing L2 Peer, native anti-spoof or Internet
switch controls. Positive DNS/DHCP/RA, L2 bridge-netfilter interaction,
Forward/proxy behavior, discovery, same- and cross-Project packet
acceptance and runtime compatibility are still required.

A name/index pair alone is not a lifetime identity: whole-interface
replacement, out-of-band topology changes, boot and transaction races
still need a separately installed, verified restrictive fence and
durable versioned convergence. The candidate has no Root writer,
independent kernel JSON verifier, persisted uplink review or runtime
activation. Do not use it to relax the existing ACL yet.

### P2.1 versioned ACL compiler (not activated)

`internal/install/network_lan_policy_identity.go` and
`network_lan_acl_compiler.go` define explicit policy identities
`legacy-blocked-ranges-v1` and `topology-lan-v1`. Compilation admits only
matching evidence: legacy refuses topology inventory/review digests;
topology requires both and a canonical contract digest. The topology
path derives reject destinations from `lanpolicy.Compile`, keeps the
same directional Peer allow/drop shaping, records the internet flag in
the contract without rewriting per-NIC default egress, and preserves
catch-all quarantine independently of identity. Historical
`nativePrepareACL`, `nativeACLPrivateEgressSafe`, blocked-range
constants and receipt digests remain the legacy verifiers. Live
create/Peer/lifecycle callers select identity only through lifecycle
admission backed by the durable installed policy and verified LAN
route guard (see P2.3–P2.5).

### P2.2 root LAN route guard writer (not activated)

`network_lan_route_guard_fence.go`, `network_lan_route_guard_journal.go`
and `network_lan_route_guard_writer.go` add a root-only, journaled,
fence-first install/replace seam for the P1 candidate table. Intent is
fsynced before any nft batch; a failed guard replace leaves the
restrictive fence; foreign tables, drifted digests, legacy identity and
original replay are refused. Independent readback continues to use
`nativeLANRouteGuardKernelReadback`. The writer is not connected to
MCP, fresh install, boot or ACL relaxation.

### P2.3 installed policy, boot reconstruction, and activation seam

`network_lan_boot_policy.go` and `network_lan_boot_reconstruct.go` persist a
topology installed-policy record that pins reviewed uplinks by exact
name/index/group/address. `NativeScopedGuardBoot` calls
`scopedLANGuardBootAfterPeer` after Peer guard restore: absent policy keeps
legacy behavior; present policy re-snapshots live inventory, resolves the
stored uplink pins, recompiles fence/guard, requires digest match, then
fence-first restores via the P2.2 writer. Drift, foreign `bw_lan_*` tables,
or reconstruction failure refuse boot (fail closed). The existing
`boxweave-scoped-guard.service` oneshot remains the systemd prerequisite;
no separate LAN unit is introduced.

`nativeLANTopologyActivate` is the root-only fresh-install writer: journaled
fence-first install, independent kernel readback, then exclusive store of
`installed-policy-v1.json`. It does not rewrite Box ACLs and is not exposed
to MCP. Production `scopedFreshPrepare` still leaves topology policy absent
until a root-reviewed uplink set is bound into the fresh-review identity
(without auto-selecting interfaces). Nested/lab callers supply that review
explicitly.

### P2.4–P2.5 lifecycle and Peer admission

`network_lan_lifecycle_admit.go` selects egress identity for create/lifecycle:
absent installed policy keeps `legacy-blocked-ranges-v1`; present policy
without an independent verified route guard fails closed; both present
admits `topology-lan-v1` for the versioned compiler. Legacy lifecycle
compile remains byte-compatible with `nativeScopedACLWithDeniedPeers`.
Scoped Create/Delete/offline/recovery and Peer apply/execute/recover
compile owned ACLs through lifecycle admission
(`nativePeerScopedACLForLifecycle` /
`nativePeerScopedRootTransitionForLifecycle`). The pure
`NativePeerScopedRootTransitionFromEvidence` helper remains the historical
unit-test compiler and does not perform live admission.

### P2.6 diagnostics and caller audit

`ObserveDiagnosticLANEgress` / Doctor `root_policy.lan_egress` reports the
durable installed-policy identity read-only: absent → legacy identity,
present topology → OBSERVED, tamper → UNSAFE. Verifier selection uses
`nativeLANEgressSelectVerifier` from stored identity only—never from ACL
description text. Remaining intentional historical callers:
`nativePrepareACL` / `nativeACLPrivateEgressSafe` (legacy constants and
quarantine prepare), pure `NativePeerScopedACLFromPolicySnapshot` /
`NativePeerScopedRootTransitionFromEvidence` (unit-test compilers), and
fresh-admission path refusal of LAN journal paths. No Doctor repair mutates
LAN policy in this change; existing-install migration is P4.

### P4 migration (legacy → topology and reverse)

`network_lan_migrate.go` provides root-reviewed plan/apply for existing
installs that still run `legacy-blocked-ranges-v1` (including published
v1.7.1). Forward migrate verifies inventory/uplink/fence/guard digests and
per-Box ACL before/after digests, refuses active NICs and stale plans, and
detects partial state (guard table without installed policy). Apply order
is fence→guard, rewrite owned ACLs to topology (preserving Peer bindings),
then durable policy store and independent guard readback. Empty Box
inventory is activate-equivalent after plan digest verification. No SQLite
schema change: LAN identity remains the journaled installed-policy file.

Supported reverse mode is `restore-legacy-acls`: restore legacy ACL shape
while the topology guard remains, delete the LAN guard table, then remove
the installed policy only when digests match. Unsupported reverse modes
and digest/preimage drift refuse without mutation. Installed upgrade and
reverse packet acceptance remain P4.2/P4.3.

The reusable `scripts/lan_route_guard_namespace.py` fixture uses a
dedicated owned Linux lab only. It runs positive controls, compiles
the actual guard against observed Linux namespace links/routes plus
synthetic Incus identities, validates nft syntax and then checks
IPv4/IPv6 TCP allow/drop outcomes and native counters, including a
DNAT hairpin. It never configures the outer Host or an existing
namespace. Build the exact input with
`go test -c -o /tmp/pr304-lan-guard.test ./internal/install`, then verify
the binary and script digest in the lab before running
`python3 scripts/lan_route_guard_namespace.py --dedicated-lab --test-binary /tmp/pr304-lan-guard.test`.
Synthetic packet evidence is independent of installed Incus,
BoxWeave lifecycle and upgrade acceptance.
