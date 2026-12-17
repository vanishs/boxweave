# PR304 P1.3 — drift-fence design checkpoint

Status: candidate investigation, not approval to relax ACLs. P1.3 remains
open until protocol and replacement controls pass. P2/P3 must not bypass it.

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
table flush. This ordering remains incomplete until the marker/reuse
and recovery packet tests prove the relevant boundary.

Bridge-netfilter interaction is separately critical: direct authorized
same-bridge Peer frames must not be dropped by the routed inet guard.
Test actual per-bridge and namespace forwarding behavior, including
conntrack establishment/revoke and DHCP/DNS/ND/RA, without modifying the
outer host's global kernel modules or policies. If bridge-netfilter mode
cannot be proved compatible, refuse activation on it. P1.3 still requires
these controls and P2 root writer implementation is not authorized by
this checkpoint.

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
