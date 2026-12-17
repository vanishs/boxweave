# Routed LAN egress: topology policy candidate

**Task dispatch:** [PR304 executable task plan](PR304_TASK_PLAN.md) is the detailed
implementation, dependency, acceptance and handoff checklist for LAN P1–P8
and OAuth O0–O4. A task ID alone selects its corresponding section there.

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


## Additional PR scope: static OAuth client compatibility (O0–O4)

Owner-approved alongside the LAN work; independent workstream, not a
replacement for P1–P8. Existing DCR and browser approval remain supported.
Current source advertises only `none` and rejects client secrets.
Cursor's actual failure has not been reproduced; static registration is
a feature, not yet a proven fix. No new third-party dependencies are
planned: reuse go-oauth2, MCP Go SDK, Go crypto and SQLite. Obtain owner
approval before adding a dependency.

- [ ] O0: Capture sanitized Cursor discovery, registration, authorization,
  callback and token behavior on an isolated endpoint. Check redirect URI,
  resource, scope and client authentication method against the current
  contract. Never collect passwords, codes, secrets or tokens in logs.
- [ ] O1: Add host-local service-account CLI for pre-registering public
  clients with exact reviewed redirect URIs, reusing existing client
  inventory and capacity controls; no schema change expected.
- [ ] O2: Add optional generated static client secret, stored only as a
  digest, with explicit per-client authentication method. Review
  client_secret_basic/post interoperability, reject ambiguous or mixed
  credentials, authenticate both code exchange and refresh before any
  state mutation. Preserve PKCE, exact redirect, resource binding, atomic
  code consumption and refresh rotation. Do not treat a desktop app's
  shared secret as proof of user identity or replace browser approval.
  Update discovery metadata and use supported schema migration and
  downgrade policy; existing DCR clients remain public.
- [ ] O3: Integrate local credential inventory, rotation/revocation,
  protected one-time secret delivery and CLI command admission. Specify
  rotation effects and test races; never expose secrets via MCP, logs,
  arguments or inventory. Preserve existing authorization boundaries.
- [ ] O4: Test public/static flows, wrong/missing secret, wrong redirect,
  PKCE, resource, replay, refresh, rotation and migration; verify existing
  ChatGPT/Codex flows and actual Cursor browser approval where available.
  Update connection guide, CLI documentation and affected skills/tests.
  Record exact-head evidence and unresolved client-side limitations.

Both workstreams must satisfy applicable acceptance before PR readiness.
No live controller changes or release publication are authorized by this
planning update.
