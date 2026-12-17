# PR304 P1.3 — drift-fence design checkpoint

Status: P1.3 candidate controls PASS; not approval to relax ACLs.
P2 must implement root marker ownership, durable fence and writer ordering;
P3 must prove installed product behavior.

The P1.2 inet guard already checks both interface name and index, plus the
reviewed address boundaries, conntrack direction and post-DNAT route.
A renamed interface is caught by its old index but fails the strict name
check. If an owner bridge is replaced with *both* a new name and index,
neither original dispatch match sees it. Add prefix-anchored dispatch
for the reviewed owner IPv4/IPv6 addresses on forward and input. This is
a deny-first fallback, not new permission; the strict name/index checks
still apply. Disjoint, pinned owner prefixes and native anti-spoof are
required. A conflict is a reason to fence, not to expand admission.

## Remaining enforcement problem

Name/index/prefix reuse is not an interface incarnation proof. A recreated
reviewed uplink with the same name and index must not inherit egress
authority. A later route/bridge snapshot cannot retroactively protect
packets during the gap. Netlink event monitoring or periodic reconciliation
alone is insufficient. Also, a local route cannot distinguish a remote
workload from ordinary LAN hosts through the same default gateway; do not
claim arbitrary remote workload classification. External unreviewed
interfaces and routes must remain fenced. Unknown remote boundaries
requiring workload isolation need an explicit trusted topology review
or must be refused.

Use a root-managed **nonzero interface group marker** as an additional
kernel-visible lifetime signal (candidate, not installed runtime). A new Linux interface normally
starts in group zero even when name/index are reused. Test actual
`meta iifgroup/oifgroup` availability, numeric readback, reuse of both
name/index, root marker removal, group collision and existing nonzero
operator groups. Do not infer a marker from a name or write to an
unreviewed/foreign interface. Only the root-local transaction can
assign markers on the owner bridge and explicitly reviewed uplinks;
persist original group and exact native interface identity, refuse
existing use/collision unless already bound to the exact reviewed
marker by the same supported root contract. Restoration must be scoped
and independently verified. Shared uplinks and interface managers that
change groups need explicit ownership/compatibility handling or refusal.
The trusted host administrator is outside the tenant threat model;
arbitrary root edits can change both marker and firewall, so planned
root changes must use the deny-first transaction, and group assignment
cannot be a stand-alone proof.

P2 writer ordering (not yet implemented): retain old ACL/quarantine
or install a proven restrictive fence before any marker/guard mutation;
read native topology, Linux link identity, routes and existing ACLs;
verify root review and marker; compile and install exact candidate;
independently read back all chains and raw identity checks; re-read
native and kernel observations, original ledger and approval; only then
allow last ACL relaxation. On any uncertainty leave restrictive fence
and durable original, restore only through reviewed recovery. On planned
topology replacement, re-fence before teardown and verify new marker and
boundary before relaxation. No permissive boot fallback or foreign
table flush. This ordering is a design checkpoint only; root writer recovery remains P2.

Bridge-netfilter interaction is separately critical: direct authorized
same-bridge Peer frames must not be dropped by the routed inet guard.
Test actual per-bridge and namespace forwarding behavior, including
conntrack establishment/revoke and DHCP/DNS/ND/RA, without modifying the
outer host's global kernel modules or policies. If bridge-netfilter mode
cannot be proved compatible, refuse activation on it. The compatible isolated mode is proved below; other modes refuse.
No production ACL relaxation is authorized by this checkpoint.

## Actual feasibility evidence

- Prefix-fence exact source dcea1e89f52396613eeae4f29f5ef90f5a52b36e, tree
  8631e57af5f0fccc10f0c1badc6f5934102d2e42: focused source and build
  9e29112dfea0b63b4c6d2200e794b4a1 exit 0; native namespace packet
  original 6a40b5f07c6d446f8a92e735ef14b58c exit 0 (6 allows, 10 drops,
  all positive controls, 20 drop-counter packets; rename and replacement
  with both new name/index fenced, unrelated paths passed, guard removal
  restored positive path). Synthetic workload inventory, actual kernel.
- Interface group experiment f18061188a86aa43fa5dc79c3cb1f5bb749b5aae,
  script pr304_lan_group_witness.sh, original
  012adf16f81d2ac7e43a85fe18b2bf35 exit 0: disposable veth index 42,
  name witness0 group 31415 passed IPv4/IPv6 echo. Group removal denied
  both, restoring marker allowed both. Recreated **same name and index**
  with group default denied both; exact table deletion restored connectivity.
  JSON exposes numeric iifgroup/oifgroup and netlink diagnostic exposes
  comparison. This proves feasibility in isolated Linux, not a root writer.

- Marked compiler exact 8b5f7e1e328712d5cfa7b66c1ca4e3b0f77274df,
  tree de3a2defa0b7dbd1d3ecadfae013a8e5d3ad6e92, source/build
  original 9907f46892a4488f016034bb753212ae exit 0, actual nft readback
  and add/replace/delete tamper original 7a648b71f5098d17afb915a78c09a520
  exit 0 (guard digest 170beb99b8be421451f70d58a579e45f2f4b15c9381ca472c02af2e1521286f6).
  Namespace packet original fc5acb253d79920e5dd59321b27c245d exit 0:
  6 allows and 10 drops, all positive controls, 20 drop-counter packets;
  uplink marker removal denied and restoration allowed, one-field rename,
  both-new-name/index and exact-original-name/index replacement all denied,
  unrelated flows unchanged and paths restored after scoped rule removal.
  This establishes the marked guard's packet behavior, not root marker ownership.
- Protocol script 014556e58450ababf89dd171cfaf8114ecfae850, exact marked
  binary 8b5f7e1e, actual Incus original 06728e9ec673f6ac3fcf33312734d470
  exit 0. Before guard, both gateway echo/DNS worked; afterward echo
  refused, an originally stopped owned guest obtained 10.83.0.11/24 and
  fd83::11/128 and v4/v6 default routes, DNS at both gateways resolved
  running.incus and same-bridge direct ping worked on both families.
  Original state restored and readback reverified. Bridge per-device
  nf_call_iptables/nf_call_ip6tables were zero, global sysctls absent.
  This was a fixture without actual product ACL/Peer grants.
- Bridge-netfilter gating and combined existing Peer conntrack fixture
  source b42374b49ba91f2e21079de053f8eb526037c642: support only observed
  disabled/absent global and explicit zero per-bridge flags, refuse
  unknown/enabled state. Exact tree d17917f0826324c17869246ad5bc13c0057b6025,
  source/build original 4dee71442e7d91310dde27b6a0bfc7e8 exit 0; binary
  SHA256 ac089620752b46e95d58d5cad2410711f9437aaee31ba21712d9187c2994a00c
  verified on native lab. Combined actual isolated kernel test original
  de895c43fac030bdda8e321ccee3af2a exit 0: directional IPv4/IPv6 TCP/UDP
  original/reply revocation, reverse and unrelated live flows retained;
  PR304_COMBINED_INET_BRIDGE_DIRECTION_REVOKE_PASS. Exact binary protocol
  rerun fdbb522ac5e0a1582e55eac1ef93a271 exit 0: actual Incus fresh guest
  lease, dual-stack DNS/default routes, ND/RA, host ICMP refused, direct L2
  and independent readback PASS. Exact packet rerun
  18eab4957734613840097a84e033d127 exit 0: 6 allows, 10 refusals, all
  positive controls, 20 drop counters; marker removal, rename and both
  replacement cases denied, unrelated paths and post-removal positives.
  P1.3 candidate PASS on observed supported boundary; disabled-global
  branch is covered by source tests, not a second native host mode.
  No product ACL or outer host mutation; no new Go dependency.
