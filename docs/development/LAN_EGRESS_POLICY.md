# Routed LAN egress: topology policy candidate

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
