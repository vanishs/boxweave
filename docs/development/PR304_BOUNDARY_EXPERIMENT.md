# PR #304 — R3 network boundary experiment

Status — active investigation. Cursor owns implementation and lab evidence. Keep the existing stack as the control. Continue independent work without waiting for acknowledgement. Keep drafts open and do not merge or publish.

| Gate | Status |
| --- | --- |
| R3-0 pin/measure | IN_PROGRESS — A pinned `#331@03170ccc`; B=`cursor/pr304-r3-boundary-660a`; lifecycle matrix **OPEN** (Ka `7830260712` harness tighten) |
| R3-1 owned-boundary Ready | IN_PROGRESS — peer-planning PASS retained; lifecycle-matrix **OPEN** until re-measure; packet-equiv OPEN |
| R3-2 policy reductions | OPEN |
| R3-3 durable state/recovery | OPEN |
| R3-4 packet/delivery | OPEN |
| R3-5 decision | OPEN |

## Scope and decision

Follow the [fresh-install baseline decision](https://github.com/vanishs/boxweave/pull/304#issuecomment-7828941630). This plan takes priority over expanding R2 topology machinery in [the previous plan](PR304_TASK_PLAN.md). Carry forward its applicable security, recovery and delivery gates. Historical upgrades, downgrades and dual runtime policy support are out of scope. Preserve existing installations and refuse unsupported conversion safely.

Can the kernel enforce the same boundaries without consulting the entire host inventory on every Box operation or persisting multiple derived plans? [C2](https://github.com/vanishs/boxweave/pull/304#issuecomment-7812609108) improved availability under churn but retained a snapshot. [The earlier control](https://github.com/vanishs/boxweave/pull/304#issuecomment-7813154314) produced Create UNKNOWN. Neither result proves this candidate safe.

## R3-0 — pin and measure

- Pin #331 code at `03170cccfdfac07422fde4cd6d6b45b4c58b8e10` as control A. Branch candidate B from the documentation commit or its verified descendant in a separate draft linked to #304. Record any later changes separately. Never overwrite another agent's branch. Link this plan from the active task tracker.
- Use matched disposable nested labs, identical Incus/kernel versions and topology, separate builds and clean state. Follow [repository guidance](../../AGENTS.md) for script-first lab work. No outer-host modifications. Record real install behavior separately from explicitly activated control measurements.
- Trace Create, Start, Stop, Delete, Peer grant/revoke through both services. Count actual GetProjects, GetNetworksAllProjects, GetInstancesAllProjects, host address and route dumps per operation. Include retries and child processes. Record cold/warm timing, unrelated project count and Peer N=2/8. Capture existing state files, owners, readers and failure modes.

PASS requires a reproducible control, working positive and negative packet fixtures, and a source-to-measurement map. Record control failures as observed.

## R3-1 — remove routine global reads first

In internal/install/network_lan_lifecycle_scoped.go, replace the full network_lan_inventory.go workload read used for Own with an exact owned project/bridge observation. Verify the actual project network namespace, stable bridge identity, dual-stack prefixes and relevant live port membership. Preserve anti-spoof, exact incarnation, kernel readback, active/revoked bindings and independent checks at mutation boundaries. Keep existing packet rules unchanged for this step.

PASS requires no new global dependencies, unchanged packet behavior and zero LAN-wide enumerations on normal operations. Instrument remaining calls in other subsystems separately. Never hide scans behind caching, background polling or renamed APIs. Unrelated project, address and route churn must not break valid operations. Owned boundary drift must still be detected. If a complete check requires global data, document the specific gap and keep its protection.

## R3-2 — test each policy reduction independently

| Boundary | Required behavior |
| --- | --- |
| Same bridge | Keep v1.7.1 Scoped Peer v2, per-incarnation NIC ACL, dual-stack anti-spoof, directional bridge guard, grant-last/revoke-first and conntrack cleanup. |
| Host INPUT | Deny ordinary host services on old and newly added addresses. Keep narrow DHCP, DNS and IPv6 control traffic. Verify local and translated paths independently. |
| Routed FORWARD | Restrict only owned traffic. Validate actual ingress and reviewed egress, source identity, return direction and approved exceptions. Default deny unknown exits. Preserve internet=false and authorized Forward semantics. |
| Shared exit | Put a reachable ordinary HTTPS device and a protected routed workload behind the same approved interface. Interface selection alone cannot distinguish them. Retain an enforceable prefix or equivalent boundary where needed. |

Start with network_lan_acl_compiler.go and network_lan_route_guard.go. Remove one dependency at a time, first host address enumeration, then foreign-prefix duplication. Explain which live rule protects every interval including while the controller is stopped. A cached digest alone cannot enforce traffic. Keep the minimum proven safeguard if a counterexample succeeds. Do not silently narrow protection, trust a default route, or claim discovery of remote resources. Escalate any required change in supported topology to the owner while continuing independent tests.

PASS requires the matrix below for each adopted removal. Keep the simpler scoped-read improvement even if further reductions fail.

## R3-3 — minimize durable state and verify recovery

Target one authoritative root-owned configuration for scope, reviewed interface identities and any proven required protected ranges. Preserve transaction journals and recovery evidence. For policy, fence, guard, workload and inventory files, list which values are authoritative, which can be regenerated before Incus starts, and why each retained file is necessary. Consolidating identical state into one large file does not count as a reduction.

Prove normal cold boot from outside the lab, including bridge creation after boot, legitimate renumbering, same-name replacement, unknown ports, missing/corrupt state and interrupted writes. Verify both running service binaries and their actual Ready requests. A restart, dependency override or standalone test executable cannot certify boot. An unrelated same-name nft table must survive unchanged with zero writes through the full boot path. Never reclaim by name alone. Verify protection before relaxation, failure continuity and safe uninstall. Preserve unrelated host rules.

PASS requires no unprotected window, deterministic recovery or explicit safe refusal, and a measured reduction in independent state. Retain existing recovery safeguards where reconstruction is unproven.

## R3-4 — packet and delivery gates

Run both variants with the same fixtures. Report each applicable row independently.

1. Fresh candidate install via ordinary documented flow, with uplink review during install. No manual interface edits, test switches, secondary activation or fallback to blocked ranges. Missing or ambiguous uplink must refuse safely. Verify effective policy, Doctor and first Box.
2. Real LAN HTTPS with verified responder and WAN reachable for internet=true, denied for false. Preserve authorized Peer independently. Verify ordinary Host denial separately. Check DNS, DHCP, IPv6 RA/ND and metadata protection.
3. Default same-bridge isolation, directional grant, reverse denial, revoke including established flows, unrelated flows, IPv4/IPv6, spoof controls, discovery/multicast, legitimate Forward and unauthorized DNAT/hairpin.
4. Independent local Project bridge with private and globally addressed workloads, shared-exit case, new bridge and running NIC, host address and route changes, VPN or alternate exit, unknown port, service outage, normal cold boot and nested L1/L2. Verify each layer's own Host and cross-layer isolation.
5. Sample before, during and after changes and after revoke completion. Record targets, timestamps, frequency, maximum gaps and matching rule evidence. Require reachable positive controls and zero unauthorized deliveries. Missing samples, dead workers, failed probes, unreachable controls and missing rows invalidate the run. Inject a detector failure to verify the harness rejects it.

## R3-5 — decision and handoff

Post to #304 after each gate with commit, binary digest, lab and operation IDs, reproducible script, actual counters, timing, results and open gaps. Use PASS, FAIL, OPEN or BLOCKED. Reuse earlier results only when the tested path and conditions match. Never derive PASS from historical notes or process exit alone.

Compare A and B on packet equivalence, operation availability, global reads, durable state, boot dependencies, code removed and remaining failure modes. For each added mechanism require a concrete counterexample or documented invariant, the smallest fix and a regression test. No new controller, daemon, runtime A/B selector or dependency for this experiment. Stop expanding a failing variant, preserve its evidence and continue independent rows. Recommend the smallest proven design. Do not promote unverified changes. Carry the selected design through the remaining applicable R2-P5/P6 checks.

## References

- [Incus network ACLs](https://linuxcontainers.org/incus/docs/main/howto/network_acls/)
- [Linux bridge filtering](https://docs.kernel.org/networking/bridge.html)
- [nftables interface matching](https://netfilter.org/projects/nftables/manpage.html)
