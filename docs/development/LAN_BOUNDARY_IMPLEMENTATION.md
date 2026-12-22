# LAN access on the v1 network boundary

[Cursor handoff, installed matrix and sign-off](LAN_BOUNDARY_ACCEPTANCE.md)
records the installed results and owner-approved deferrals. A7 continuous cold-boot traffic remains required before stable. Public IPv6 is a follow-up when upstream connectivity is available. Earlier checkboxes describe
the original implementation plan. Use the handoff matrix for current status. Use a disposable
outer lab. Run scripts/lan_boundary_namespace.py first, then the matching
candidate installer and the gates below. Record the exact draft head. Report
a blocked row when prerequisites differ. Do not edit host firewall defaults
or assign interface groups by hand to obtain a pass.

Current review limits include explicit single-exit selection, static protected
routes, and a local link inventory on verification. Record inherited global
identity and collision reads separately. Check interrupted stage recovery,
the boot receipt under /run, group cleanup after retirement and unchanged
Forward paths before considering release. Keep delivery on [#333](https://github.com/vanishs/boxweave/pull/333).
The [#304](https://github.com/vanishs/boxweave/pull/304) stack is historical
evidence only.

## Recovery and teardown regression matrix

Run each interruption on a disposable fresh install. Keep the original
review digest, stage intent, native IDs and kernel handles for comparison.

- Interrupt immediately after the initial bridge guard receipt. The next
  approved effect must establish the LAN boot fence before quarantine
  setup. A missing table with a surviving receipt, a foreign table or
  inconsistent handle must block recovery. Never delete a table by name
  to force the fixture forward.
- Interrupt after a quarantine ACL or Project write. Verify the next
  effect against the same fence. Replacing the fence between review and
  apply must invalidate the approval. Only activate routed traffic after
  the verified quarantine receipt.
- Cancel before the activation batch, fail the write, and lose the
  post-write observation separately. Check zero writes on cancellation
  and exactly one on either uncertain outcome. Preserve the original.
- Change the reviewed exit or protected prefixes between offline archive
  review and apply. Require refusal before any further teardown. A
  malformed, symlinked or hard-linked boot receipt must never authorize
  clearing interface groups.
- For nested staging, compare FORWARD counters and the SYN/SYN-ACK path
  with the original guest curl timings. Do not open Host INPUT, flush
  firewall chains or treat the runner's own HTTP probe as guest evidence.

## Third source pass and installed regression checks

At activation, active service restart and pre-dispatch, the owned observation
now compares two scoped Incus instance lists around the bridge and Project
checks. Compare UUID, status, effective eth0, volatile port and MAC, and
verify live bridge membership twice. Network ETags and UsedBy alone cannot
identify a same-name replacement. This is a bounded observation, not a lock
against changes after the last read. Do not add global Project enumeration.

- In a disposable lab, change a stopped instance's effective NIC between
  reads, then repeat with a same-name replacement. Require refusal before
  dispatch, no new native operation and no implicit cleanup of UNKNOWN.
  Reordering an unchanged list must pass. Measure the extra scoped reads
  at 2 and 8 Boxes against the same baseline.
- Restart with an intact active table and an unexpected bridge port.
  Require refusal. On cold activation a changed fence handle must abort
  before replacement. Verify the original fence independently.
- Check a /23 with a usable address ending in .255 and reject the actual
  directed broadcast for gateway, NIC and Peer. Keep IPv6's final address
  usable. Reject tagged or untagged VLAN overrides on the scoped NIC.
- For the S2.5 staging failure, retain the original Exec ID. Compare
  S25_STAGE_CONNECT, FIRST_BYTE, HTTP and BYTES with the namespace server
  request count. A successful Host HEAD or IPv6 witness does not prove
  IPv4 guest connectivity. Require the original nested bootstrap and
  lifecycle assertions on the candidate before signing off.

## Second source pass and independent checks

The implementation follows the scoped observations in [#332](https://github.com/vanishs/boxweave/pull/332) and the packet controls in [#329](https://github.com/vanishs/boxweave/pull/329). Use [#330](https://github.com/vanishs/boxweave/pull/330) for guard ordering and [#331](https://github.com/vanishs/boxweave/pull/331) for timing comparisons. None of their results certify this branch.

| Check | Required evidence on this head |
| --- | --- |
| Pre-dispatch | Inject an unowned bridge port before Create. Expect LAN_CREATE_PREFLIGHT_UNVERIFIED with the original Root log showing the port mismatch and zero quarantine or image publication. Repeat during the handoff. Preserve uncertainty after any possible dispatch. |
| Power | Start, restart and enabling internet require original-bound Root observation. Verify a stopped Box remains stopped on refusal. Stop and disabling internet must remain usable for containment. Confirm no extra authority is accepted by the local socket. |
| Gateway | With internet enabled, verify IPv4 echo, IPv6 gateway echo including the link-local default router, DNS, DHCP and ordinary LAN HTTPS. With internet off verify echo and ordinary egress stop. Keep required native bootstrap. Verify arbitrary gateway TCP and UDP services remain unreachable from the Box. |
| Forward | Verify HTTP via both Host loopback and the Host's own bridge address, then prove the same wildcard listener denies a Box request. Test dual stack. A prefix alone does not identify a Box packet arriving on loopback. |
| Nested | Run the S25 foreign fixture. Require the exact owned-prefix and protocol reject sets minus the two gateway addresses, stable table and rule identities, live final exit-drop counter increases, working positive controls and failed guest delivery in both directions. Rerun after NIC churn. |
| Boot | Check the early fence's name and prefix anchors before Incus starts. Confirm the activation witness binds the exact same table handle, ordered rules and raw interface indexes. Lose or replace the boot receipt and verify refusal. |

The local link group scan and inherited collision checks still cost work. Do not claim zero global reads without instrumentation. Only the reviewed offline maintenance path below may convert an existing installation.

## Decision and scope

Start at `7d149da4fa0febce4f6715edd3d436a337b119f1`. The [comparison with v1.7.1](https://github.com/vanishs/boxweave/compare/v1.7.1...7d149da4fa0febce4f6715edd3d436a337b119f1) changes only CURRENT_STABLE_RELEASE.md and V1_PUBLISHED_RELEASE. The revised scope includes an explicit, offline network transition between the exact v1.7.1 release source and a newer LAN build. Keep one runtime network model. Only the maintenance coordinator may compare both ACL formats. No alternate LAN mode, manual interface editing or separate post-install activation. Same-contract upgrade and explicit downgrade require both binaries to declare `scoped-lan-v1` and preserve the LAN review digest. Leave old installations intact on refusal. Keep same-baseline maintenance and a versioned boundary for future releases. Do not edit published release metadata.

Use one reviewed owner bridge and explicit approved egress interfaces. Preserve the current internet flag. With it enabled, allow ordinary routed unicast LAN and WAN, including private HTTPS. With it disabled, deny both. In both cases keep authorized Peer, network bootstrap and explicit Forward contracts. Never grant arbitrary network authority to MCP. No discovery or multicast expansion.

| Traffic | Enforcement and expected behavior |
| --- | --- |
| Same bridge | Keep dual-stack identity, anti-spoof, per-incarnation NIC ACL and existing directional bridge Peer Guard. Neither IP range nor conntrack alone authorizes a peer. |
| Local Host | Scoped INPUT denies ordinary services including new Host IPs and proxy listeners. Preserve only gateway echo diagnostics subject to the internet switch, required DNS, DHCP and IPv6 control traffic with exact interface, address and protocol conditions. |
| Routed out | Per-NIC internet permission plus Host FORWARD. Match the actual owned boundary, source family/prefix and approved output. Deny unreviewed exits, protected destinations, metadata, misrouted own addresses and unauthorized translation/hairpin. Do not generalize LAN access to every reserved range. |
| Routed in | Restrict replies to verified paths and appropriate connection direction, including necessary ICMP errors and PMTU. No unsolicited access. Preserve unrelated host traffic. |
| Explicit Forward | Existing instance-owned non-NAT proxy, including Unix endpoints. No general DNAT exception. Test a published service from an authorized client and from an unauthorized Box. |

A physical uplink can carry both an ordinary device and a protected routed workload. Output interface alone cannot classify them. Keep explicit protected ranges where they share a path. For local workloads on other bridges, prove the independent egress restriction before removing duplicated prefix checks. Review overlapping prefixes, policy routing, tunnels and remote protected routes at installation. Reject ambiguous paths with actionable remediation. A static list cannot discover new remote workloads. If the supported protection contract cannot be met after route changes, retain the safeguard and report the exact unsupported case before any relaxation. Never silently narrow existing coverage.

## Source findings that constrain the implementation

- [Scoped policy](../../internal/install/network_peer_scoped_policy.go) builds from active and revoked bindings. [Peer Guard](../../internal/install/network_peer_scoped_guard.go) uses the bridge forward hook at priority -250 and the owning bridge name. Preserve grant-last, revoke-first, directional cleanup, UUID and address hold semantics. A routed inet hook cannot substitute for this layer.
- The [SDK pin](../../go.mod) is Incus v7.7.0. [Networks](https://github.com/lxc/incus/blob/v7.7.0/client/incus_networks.go) and [ACLs](https://github.com/lxc/incus/blob/v7.7.0/client/incus_network_acls.go) expose scoped reads and ETags. Re-read before writes and verify the effective result. The installed daemon version and firewall backend must be recorded separately.
- Distinguish network ACLs from NIC ACLs. The [bridged NIC implementation](https://github.com/lxc/incus/blob/v7.7.0/internal/server/device/nic_bridged.go#L1732-L1756) supplies device ACLs to InstanceSetupBridgeFilter. The [nftables driver](https://github.com/lxc/incus/blob/v7.7.0/internal/server/firewall/drivers/drivers_nftables.go#L426-L450) generates bridge chains and [converts some reject rules to drops](https://github.com/lxc/incus/blob/v7.7.0/internal/server/firewall/drivers/drivers_nftables.go#L772-L806). Do not infer enforcement from a timeout, an ACL string or table presence.
- [Create](../../internal/install/network_peer_scoped_create.go) verifies a quarantined instance before final policy. [The existing units](../../internal/install/network_peer_scoped_install.go) order the guard before Incus and lifecycle after Incus. A pre-Incus path cannot require an Incus query or assume a live bridge. [Forward](../design/NETWORK.md#native-forwarding) is a proxy. Verify INPUT separately from translated FORWARD traffic.
- [A churn](https://github.com/vanishs/boxweave/pull/304#issuecomment-7813154314) reported unrelated drift causing Create UNKNOWN. [C2](https://github.com/vanishs/boxweave/pull/304#issuecomment-7812609108) improved availability with retained snapshots. [R3 at e34de630](https://github.com/vanishs/boxweave/tree/e34de6307c88ca712ac5e5a18fbc9ff683e51449) reports scoped Ready measurements on an earlier binary, not full packet equivalence. The [#332](https://github.com/vanishs/boxweave/pull/332) foreign-port run 1e21f6a1 left a stopped quarantined instance after a Root refusal. Treat this as a regression fixture. Do not reuse a PASS across changed binaries without proof of equivalence.

## Four implementation steps

### P1 — policy compiler and kernel boundary

- [ ] Trace the v1 blocked-range builder from nativeScopedACLWithDeniedPeers. Split infrastructure exceptions, own and protected destinations, protocol-local denies and ordinary LAN. Preserve quarantine and exact directional Peer exceptions. Generate IPv4 and IPv6 policy from a typed reviewed boundary. Keep it unreachable from production until P2 and P3 enforce the guard.
- [ ] Adapt only the independently tested rule generation, scoped readback and restrictive transition concepts from [#330](https://github.com/vanishs/boxweave/pull/330). Never flush a shared ruleset. Validate ownership and full effective chains, sets, priorities and interfaces. Unknown same-name table means refusal with zero writes. Use atomic scoped replacement, restrictive first on initial install, then verify before relaxing ACLs. Do not steal unrelated interface groups.
- [ ] Gate with compiler fixtures and namespace traffic tests for all table rows above, including an ordinary HTTPS device and a protected target behind one exit. Test target route changes with the controller stopped. Reject an empty or wrong-scope guard even if the table name matches. Keep any unproven reduction disabled.

### P2 — scoped lifecycle, Peer and runtime integration

- [ ] Thread the verified policy through create, delete, offline audit and lifecycle recovery. Audit NativePeerScopedACLFromPolicySnapshot and NativePeerScopedRootTransitionFromEvidence callers in network_peer_scoped_{apply,execute,recover,root_sdk_collector,root_transition}.go. Use one consistent capture per planning phase. Repeat independent checks before consequential writes.
- [ ] Adapt the owned observer from #332. Resolve project network namespace, managed bridge, exact dual-stack bindings and live kernel ports against active volatile host names. Check for extra ports, stopped-instance leftovers, same-name replacement and legitimate veth churn. No LAN-wide Project/network/instance enumeration on routine paths. Measure any inherited scans separately. Never hide scans behind polling.
- [ ] Preflight local drift before creating native quarantine where possible and recheck at Root handoff. Correlate original ID, Root journal, Incus identity and actual poststate. Preserve UNKNOWN when dispatch or effects are uncertain. Do not replay or auto-discard. Test drift before and between writes, concurrent creates and stop/start. Prove actual traffic isolation even where power operations omit Ready.
- [ ] Gate with operation and recovery tests, Peer N=2/8, concurrent transitions, unrelated network churn, existing flows after revoke and unchanged Forward behavior. Record counters per service and operation, including failed attempts.

### P3 — installation, boot, retirement and maintenance

- [ ] Integrate reviewed uplink selection into install.sh and scripts/install_core.py. Show the exact boundary before approval. Ambiguity or missing unattended input must fail before unsafe changes. Install via existing privileged paths. Confirm actual policy, kernel state, autostart safety and first Box readiness before declaring success.
- [ ] Target one versioned root-owned boundary record with identity, network scope, reviewed exits and necessary protected ranges. Derive rules deterministically. Retain required transaction journals separately. Test corrupt, absent and interrupted state. No full-host snapshot or second controller by default. Every extra retained field or file needs a stated recovery invariant.
- [ ] Reuse the scoped guard unit. Before Incus autostart, enforce a restrictive boundary that can cover the future bridge by name and owned prefixes without dialing Incus. Revalidate identities after bridge creation before relaxation. If that cannot be proved safe, block startup rather than defer unprotected. Test cold boot, renamed/replaced interfaces, changed indexes, late bridge, guard failure and controller outage from an outer lab.
- [ ] Extend internal/hostlayout/paths.go, offline verification, scripts/uninstall_core.py scoped_plan, scoped_state_files and resume/receipt checks. Quiesce owned subjects before guard retirement. Bind deletion to verified ownership, retain protection on incomplete teardown, preserve unrelated resources and prove clean reinstall. Reject unsupported historical installations without modifying them. Preserve compatible same-baseline repair and future version checks. Require the v1.7.1 round trip in A9 before sign-off.
- [ ] Gate with clean guided and unattended installs, ambiguous exit refusal, power loss at each durable boundary, normal restart, interrupted uninstall/resume, foreign-rule preservation and reinstall. No production dependency on lab flags or manual ip commands.

### P4 — integration, documentation, CI and independent handoff

- [ ] Update Doctor, CLI, MCP descriptions, installation and security documentation, relevant agent skills and CI. Keep existing MCP authority and wire contracts. Describe LAN exposure when internet is enabled. Report drift without exposing credentials or mutating state. Remove prototype switches and unused compatibility branches.
- [ ] Run source checks per [quality gates](../process/QUALITY_GATES.md), including build, focused unit and negative tests, full applicable Go/Python checks, shell and documentation checks. Record actual execution and skips. Keep the draft open for Cursor's independent installed acceptance.
- [ ] Deliver versioned lab scripts and a matrix covering P1–P3 on the exact final candidate and nested L1/L2. Include real LAN HTTPS, WAN, Host services, foreign private and public workloads, Stop/Start, IPv6, DNS/DHCP, Peer, Forward, reboot, abnormal recovery and retirement. Record the final functional evidence for A1–A11. The owner deferred A12 performance comparisons, timing work and SDK call counts to a separate follow-up after #333.

## Evidence and stop conditions

For each row record source SHA, binary digest, Incus/kernel versions, lab identity, operation IDs, expected and observed state, positive responder, rule/counter evidence, timestamps and cleanup. Label PASS, FAIL, OPEN or BLOCKED. Missing samples, unrelated errors, UNKNOWN, missing fields and duplicate phases cannot prove denial or zero calls. Distinguish a path that never invokes Ready from a measured zero. Test before, during and after transitions. Explain protection between samples. One unauthorized delivery blocks the affected change.

No new daemon, external dependency or general topology database is planned. If a smaller boundary fails, retain the minimum proven restriction and a regression test. Continue independent work. Escalate actual security-contract changes. No merge, publication or changes to existing user installations as part of P0.
