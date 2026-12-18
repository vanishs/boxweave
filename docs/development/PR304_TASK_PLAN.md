# PR 304 — executable task handoff

Status: active implementation plan; not a release or acceptance receipt.
Planning input: `7dc4d1decbb3fa699867cfafecdb43edc756ff9b`.
Scope: [LAN design](LAN_EGRESS_POLICY.md); [PR discussion](https://github.com/vanishs/boxweave/pull/304).
The owner may dispatch one task ID (for example P2 or P2.2) to a new agent
without copying prior conversations. This file is the task contract.

## Dispatch protocol

1. Read this file at the **current PR head**, repository AGENTS.md,
   module AGENTS.md and the requested task's references. Check PR head,
   status, recent comments and predecessor evidence; do not assume this
   planning SHA is still the head. Work on the PR branch
   `fix/lan-egress-topology-policy`, never directly on v1.
2. A parent task (P2, P3, etc.) means finish its listed children in order,
   including focused tests and evidence, within that parent only.
   A child ID means only that child. Read dependencies; do not silently
   skip or implement missing predecessor contracts. If blocked, finish
   independent work within the assigned task and identify the exact missing
   prerequisite. Do not invent new subtasks or broaden this plan without
   owner approval. A necessary defect in the assigned component belongs
   to that task, not a new stage.
3. Preserve other agents' changes. Re-read remote HEAD before publishing,
   use ordinary Git commits/connector writes, reconcile concurrent changes
   without force push. Prefer one coherent commit per requested child or
   parent, not one commit per edit. No simultaneous writers to shared
   files; dispatch sequentially by default. Use existing lab fixtures
   when suitable, not the live owner host. Verify exact lab ID, source
   tree and running candidate; see AGENTS.md script-first rules.
4. Run focused Go tests/gofmt/vet as applicable, text formatting and
   diff checks; use independent native observations for packet assertions.
   Do not rerun full CI after every small edit or wait for unrelated CI
   before all focused work is saved. Final exact-head gates are P8.
   Never weaken assertions to get green. Distinguish FAIL, NOT_RUN,
   BLOCKED and PASS; source and installed-native proof are distinct.
5. Commit work to this PR and post a concise PR comment: task ID, exact
   commit/tree, files and outcomes, commands plus exit status, native
   operation IDs and observations when applicable, remaining gaps and
   next eligible task. Update the relevant checkbox below only when its
   acceptance criteria are met; use a fresh read/merge to preserve
   other completion notes. Code + evidence is required, not just a plan.
   A blocked task must state a concrete unblock action; do not claim
   completion based on a partial implementation. Do not merge or publish
   in any child task. P8 establishes readiness, not release authorization.

## Starting point and order

- Existing LAN candidates: `internal/lanpolicy/policy.go`,
  `internal/install/network_lan_{inventory,host_inventory,reconcile,route_review,route_guard}.go`.
  Prior exact candidate b29a89e5 has source and isolated kernel packet
  evidence (4 allows, 8 drops, positive controls), not installed
  Incus/product proof. P1 is now complete at candidate scope; see its
  exact evidence below. Do not reimplement those candidates.
- LAN track order: P1 -> P2 -> P3 -> P4 -> P5 -> P6 -> P7 -> P8.
- P4 must test the final LAN policy migration candidate after P3.
  Integration fixes discovered during P3–P7 return to the responsible
  component and require rerunning impacted evidence.
- Common sources: [network](../design/NETWORK.md), [security](../design/SECURITY.md),
  [quality gates](../process/QUALITY_GATES.md), [install and compatible lineage](../getting-started/MANUAL_INSTALL.md),
  [acceptance](../verification/ACCEPTANCE.md), [recovery](../process/DOCTOR_RECOVER.md).
  Existing source lab UUID 6089e338-844e-4ae3-82d3-7b265d02f090;
  nested lab UUID 56316312-f5a0-4ad3-aa0c-11ca31239aa9. Recheck availability
  and suitability; reuse without disturbing unrelated retained work.
  No new third-party dependencies planned. Ask owner before adding one.

## P1 — inventory and independent guard candidate closure

Goal: complete the candidate and design its safe activation, without
relaxing runtime ACLs. Use existing `network_lan_*.go`, existing
`network_peer_scoped_root_{sdk,kernel}_collector.go`,
`network_peer_guard_kernel_readback.go`, and the namespace fixture.
Read current function signatures instead of assuming the proposed names.

- [x] **P1.1 — Actual Incus topology witness.** On dedicated nested lab
  create/register controlled owned and foreign Projects, managed dual-stack
  bridges and running/stopped NICs. Run exact candidate inventory/reconcile
  against actual Incus plus Linux, not synthetic workload inventory.
  Record verified identity, prefix, port and address results. Test extra
  ports, conflicting prefixes, missing identity and external/unreviewed
  route refusal; fix observed candidate bugs in its files. PASS: positive
  actual topology and negative independent observations, legacy ACL unchanged.
  Evidence: exact witness source `a4388150add18592640d3c8eda2a19a0472c3199`, tree `65c3155a48a6c49a561a04c4355648de9f914a86`; actual Incus 7.7 nested lab operations `4ef7c4e25217c015eade4fee0ece1d48` and `586b7274068f4d8cb39cf37c84c3a773` exit 0. See PR comment and fixture scripts. No runtime guard/ACL changes.
- [x] **P1.2 — Kernel readback and guard verification.** Add independent
  bounded nft JSON verification for the candidate inet chains following
  the existing Peer readback approach. Verify table identity, hook,
  priority, policy, order, interface/name/index matches, addresses,
  directions and verdicts, normalize counters/handles only. Tests mutate
  a rule, order/hook, missing/extra rule and invalid JSON. Exercise actual
  nft readback in isolated lab and confirm existing bridge guard unaffected.
  PASS: compiled/install/readback agreement and all tamper cases refused.
  Evidence: `5803a6f285002327d29907aac883dff0eb5f6b76`, tree `7f4bf14a0e50bc6b1ca6a5a1f84c18e8a0639a2d`, focused source/build original `d7bdf0a818ae3fc853736803a3522bd4` exit 0, actual isolated nft 1.0.9 readback/tamper original `389a9877fb55b4a07e63ebdd0d530333` exit 0. JSON resolves ifindices to names even under `-n`; handle-bound raw netlink diagnostic verifies the actual number. Unknown ABI/interval forms refuse. The independent bridge test table was unchanged; installed product Peer lifecycle remains P2/P3. No runtime activation.
- [x] **P1.3 — Enforcement boundary and protocol candidate.** Extend
  route review/guard and namespace fixture to cover actual effective routes,
  external workload fencing, interface replacement, bridge-netfilter
  interaction, owned Peer traffic and conntrack, DHCP/DNS/ND/RA and
  host/non-approved NAT paths. Distinguish independently verified uplinks
  from unsupported boundaries; do not allow all unknown interfaces.
  Specify a restrictive fence that survives drift, including name/index
  reuse, and ordering for writer in P2. No runtime activation. PASS:
  real kernel candidate positive/negative controls, documented unsupported
  topology behavior and reviewed fence design; no claim of lifecycle proof.
  Progress and marker ownership design: [PR304 drift fence](PR304_DRIFT_FENCE.md).
  Work order refined by actual findings: P1.3a prefix and external-interface
  fencing; P1.3b numeric group lifetime marker (same name/index reuse,
  collision and readback); P1.3c bridge-netfilter, Peer/conntrack and
  DHCP/DNS/ND/RA protocol/host boundary controls. P1.3a passed in the
  isolated namespace; independent group feasibility passed; P1.3b
  marked compiler source, actual readback and replacement packet controls
  passed; P1.3c combined Peer/conntrack and actual Incus protocol passed.
  Exact code `b42374b49ba91f2e21079de053f8eb526037c642`, tree
  `d17917f0826324c17869246ad5bc13c0057b6025`; source/build original
  `4dee71442e7d91310dde27b6a0bfc7e8`, packet `18eab4957734613840097a84e033d127`,
  actual Incus `fdbb522ac5e0a1582e55eac1ef93a271`, combined Peer
  `de895c43fac030bdda8e321ccee3af2a` all exit 0. See [evidence comment](https://github.com/vanishs/boxweave/pull/304#issuecomment-7794734670).
  P1 complete as candidate; P2.1 eligible. No production relaxation.

## P2 — versioned runtime integration

Prerequisite P1. Source entry points:
`native_scope_common.go`, `network_peer_scoped_policy.go`,
`network_peer_scoped_install.go`, `network_peer_scoped_{create,apply,execute,delete}.go`,
`network_peer_scoped_{boot_policy,degraded_boot,lifecycle_recovery,recover}.go`,
`network_peer_scoped_acl_{cas,preimage}.go`, `network_peer_scoped_effect_journal.go`,
`network_peer_scoped_root_transition.go`, `network_peer_guard_journal*.go`
(all under internal/install). Review exact callers and existing state
proofs first. Preserve old policy as a versioned verifier.

- [x] **P2.1 — Versioned contract and ACL compiler.** Define explicit
  old/new policy identity, root-owned bounded uplink review/inventory
  evidence, canonical digest and fail-closed admission. Map current
  native ACL compile/verify paths; derive new egress rules with separate
  guard, same directional Peer policy, explicit internet flag and
  quarantine. Keep existing historical digest/receipt interpretation.
  Add old/new fixture and deterministic-digest tests; refuse mixed or
  unsupported policy identity. PASS: new compiler and exact legacy
  verification coexist, no production relaxation yet.
  Initial caller audit (exact code b42374b4, source original
  `750785d125c79d9a76fdb10892b125db`, exit 0): the legacy
  `NativePeerScopedACLFromPolicySnapshot` is consumed by create (two
  paths), delete, lifecycle recovery, offline audit and root transition
  (before/after). `nativeACLForVerifiedPeers` depends on the first two
  legacy blocked-range rules; `nativePrepareACL`, `nativeACLPrivateEgressSafe`
  and `nativePrepareStateDigest` in native_scope_common.go must remain
  historical verifiers. Do not overwrite their constants or infer new
  policy identity from an ACL description. Explicitly preserve native
  gateway/protocol handling and per-NIC default egress semantics; the
  separate P1 route guard denies host and routed workload bypasses.
  Implemented versioned compiler in `network_lan_policy_identity.go` and
  `network_lan_acl_compiler.go`: identities `legacy-blocked-ranges-v1` and
  `topology-lan-v1`, inventory/review digests, quarantine catch-all, internet
  flag in contract only. Production create/lifecycle callers unchanged.
  Focused tests `TestPR304P21*` PASS; see PR comment for exact head and
  lab originals. P2.2 eligible. No production ACL relaxation.
- [x] **P2.2 — Root guard writer and fence.** Implement scoped nft
  installation/replacement and independent readback using P1.2, under
  root-only existing transaction/lock model. Record original intent,
  review digest, fence, verified installed state and recovery evidence.
  Install deny/fence before relaxation, preserve unrelated tables,
  reject stale approval or changed boundaries, refuse uncertainty.
  Test lost ACK, pre/post-write failures, duplicate/recovery and drift;
  isolated kernel mutation tests confirm fence persists on failure.
  PASS: no permissive path before verified guard, no foreign writes.
  Implemented fence-first journaled writer:
  `network_lan_route_guard_{fence,journal,writer}.go`, hostlayout
  `V2NativeLANRouteGuard`, fresh-admission path refusal. Not wired to
  MCP/installer/Root Helper. Focused `TestPR304P22*` PASS; see PR comment.
  P2.3 eligible. No production ACL relaxation.
- [x] **P2.3 — Fresh install and boot.** Wire new policy into reviewed
  fresh prepare/install, systemd guard prerequisite and boot restore.
  Preserve native autostart rules and existing cold-boot degraded policy
  only with proven restrictive guard; no new uncontrolled boot fallback.
  Persist policy/review identity appropriately, cover restart, absent/
  tampered tables, configuration drift, failure ordering and uninstall
  ownership. PASS: real fresh lab install, guard independently verified
  before start/ACL relaxation; failure remains fenced.
  Durable `installed-policy-v1.json` with pinned uplinks; live
  reconstruction + fence-first boot restore
  (`network_lan_boot_{policy,reconstruct}.go`); existing scoped-guard
  systemd oneshot prerequisite; root-only `nativeLANTopologyActivate`
  stores policy only after verified fence/guard. Decision: production
  `scopedFreshPrepare` stays legacy-absent until uplink review is bound
  into fresh-review identity (no auto-selected interfaces). Nested
  activate/boot PASS: `TestPR304P23NativeActivateBoot` +
  `scripts/pr304_lan_activate.sh` on lab `56316312-…`, original
  `ad838e082c38ba4a57ef1b7feb0262be` exit 0, tree `2d4c4ed2`, table
  `bw_lan_f49c5eac0b0f01c2`, project `user-0`. Optional remaining:
  fresh-review uplink binding into `scopedFreshPrepare`. No ACL
  relaxation without verified guard.
- [x] **P2.4 — Create and lifecycle.** Integrate policy with UUID-derived
  ACL, stopped quarantine, NIC/lease/anti-spoof and lifecycle admission
  for create/start/stop/restart/delete and applicable clone/import/
  restore consumers. Never attach an active unverified policy or
  accidentally authorize address reuse. Exercise focused lifecycle
  and exact native/ledger checks; verify failed Create/Delete originals
  remain recoverable and unrelated resources untouched.
  `network_lan_lifecycle_admit.go` admits topology only with installed
  policy + verified live guard (else legacy; present+unverified fails
  closed). `nativePeerScopedACLForLifecycle` wired into scoped
  Create/Delete/offline/recovery review. Quarantine/start/stop shape
  checks retain historical anti-spoof and internet switch. Clone/import/
  restore share Create ACL admission. No ACL relaxation without live
  guard witness. Focused `TestPR304P24*` PASS.
- [x] **P2.5 — Peer transitions and recovery.** Integrate exact directional
  grant/revoke, ACL ETag CAS, root transition and conntrack cleanup,
  boot journal updates, root recovery and original-bound UNKNOWN.
  Preserve deny-first revoke/allow-last grant and reverse/unrelated flows.
  Verify native guard plus ACL and journal readback before settlement.
  PASS: positive and negative transition tests including interrupted
  grants/revokes and wrong incarnation; no arbitrary network editor.
  Progress: Delete/offline/Create-recovery/lifecycle-inventory ACL
  preimages use `nativePeerScopedACLForLifecycle`. Live Peer
  apply/execute/recover/collector compile via
  `nativePeerScopedRootTransitionForLifecycle` (absent topology keeps
  historical ACL bytes; present without verified LAN guard fails closed).
  Pure `NativePeerScopedRootTransitionFromEvidence` remains the unit-test
  historical compiler. Peer nft/conntrack sequences unchanged.
  Focused `TestPR304P25*` PASS.
- [x] **P2.6 — Diagnostics, full caller audit.** Trace all old blocked-range
  and policy/digest callers, including offline Doctor, state audit,
  degraded boot, retirement, upgrade readiness and recovery. Select
  behavior by stored version, not guessed current policy. Doctor
  observations read-only; repair only existing reviewed host-local
  paths. Update contract docs with actual implementation. PASS:
  no unversioned live compile/verify path, mismatch refusal tests,
  focused integration green. Do not implement existing-install migration
  here; old deployments remain on verified legacy policy pending P4.
  Doctor `root_policy.lan_egress` read-only observation;
  `nativeLANEgressSelectVerifier` from stored identity only; caller audit
  documented in LAN_EGRESS_POLICY.md. Focused `TestPR304P26*` PASS.
  Production create/Peer paths use versioned lifecycle admission; historical
  prepare/quarantine verifiers retained. No Doctor LAN repair; migration is P4.

## P3 — fresh installed network acceptance

Prerequisite P2. Reuse `scripts/s5b_peer_production_native.py/.sh`,
`scripts/s4_b3_native_packet_probe.go`, applicable
`network_peer_*native_test.go`, and
`tests/mcp/scenarios/peer-{forward-baseline,ipv6-packet}.json`.
Extend existing fixture where practical; use actual installed binaries,
authenticated MCP to create/manage owned Boxes, independent packet probes
and positive controls (not mere generated ACL strings).

- [x] **P3.1 — Basic dual-stack connectivity.** Fresh nested install;
  reachable ordinary private/CGNAT/ULA LAN and WAN on reviewed boundaries
  and HTTPS GDS-like fixture; internet=false denies ordinary egress;
  unsolicited ingress and sensitive host services/metadata refused.
  Capture TCP/UDP/ICMP as applicable, route and guard counters; prove
  destination actually responds independently before claiming a drop.
  Sibling #307 lab PASS (`P3_1` / basic connectivity script).
- [x] **P3.2 — Workload isolation and Peer.** Actual same-Project and
  foreign Project private and globally addressed workloads, default
  denial, exact owned directional grant/revoke, reverse/unrelated
  flows preserved, existing connection cleanup and anti-spoof.
  Confirm UUID/NIC binding and kernel/native poststate.
  Sibling #308 lab PASS (`P3_2_PEER_ISOLATION_PASS`).
- [x] **P3.3 — Forward and infrastructure integration.** DNS/DHCP/IPv6
  ND/RA, existing TCP/UDP/Unix Forward modes and external binds with
  normal approval; host proxy and DNAT/hairpin cannot bypass isolation.
  Run baseline endpoint tests on the candidate, verify unrelated traffic.
  PASS for P3 only if all required positive and refusal packet controls
  match; report unsupported real external device separately from fixture.
  Sibling #310 lab PASS (`P3_3_FORWARD_INFRA_PASS`).

## P4 — compatible upgrade and downgrade

Prerequisite P3.
Inspect `internal/install/forward_upgrade_{plan,apply,gate,receipt,witness}.go`,
`internal/state/schema_migration_{registry,pair,apply,witness}.go`,
current installed upgrade scripts and published release compatibility.
Do not cross the Schema 10 baseline or assume old binaries understand
new protected native state.

- [x] **P4.1 — Review and migration implementation.** Exact source
  release v1.7.1 plus supported lineage; review preimages, version and
  approved migration plan; fence before changing ACL, independently
  verify guard and native/SQLite poststate before publishing migration.
  Retain old receipts and ownership, no reinstall/manual ACL edit.
  Use the existing schema evolution contract if a schema change is needed.
  Define the supported reverse transition for the LAN policy. Refuse a
  downgrade that cannot safely preserve protection under the existing
  reviewed downgrade policy. Test positive and refusal
  plans, stale digest and partial migration handling.
  Sibling #311 (`TestPR304P41*` + migrate plan/apply).
- [x] **P4.2 — Installed upgrade acceptance.** Install exact published
  v1.7.1 in independent lab; populate actual Boxes, Peer grants/revokes,
  static addresses, MAC, boot flags, data/volumes, artifacts, Forward
  modes and existing controller state. Upgrade through reviewed entrypoint.
  Compare state and kernel/native identities and actual traffic before/after;
  prove unrelated resources untouched.
  Sibling #312 lab PASS on `0dcadb16-…`.
- [x] **P4.3 — Installed reverse and forward again.** Exercise documented
  compatible downgrade/re-upgrade with real version pairs and state
  populated after the upgrade. Verify legacy protection on downgrade,
  preserved controller state and refusal of unsupported LAN policy
  transitions. Test refused transition leaves state unchanged.
  PASS: both directions and actual effects verified; if policy forbids
  a specific state, show exact refusal rather than claim it migrated.
  Sibling #313 lab PASS (`P4_3_REVERSE_REUPGRADE_PASS`).

## P5 — dynamic topology and edge-protocol acceptance

Prerequisite P3/P4. Focus on drift after a functioning candidate, not
reimplementing P1 review. Reuse native fixture and safe root-owned lab
topology updates.

- [x] **P5.1 — Route and interface evolution.** Add/delete bridges,
  Projects, route tables, policy routing, VPN/physical-relative uplinks,
  overlap, host IP/ifindex changes, external workload route and
  interface replacement. Verify ambiguous/new paths fail closed and
  reviewed convergence permits legitimate LAN again. Observe packets
  during transitions and verify no unmanaged network changes.
  Sibling #315 lab PASS (`P5_1_TOPOLOGY_DRIFT_PASS`).
- [x] **P5.2 — Identity/spoof/protocol cases.** Reuse addresses and
  instance names only in permitted lab fixtures; verify UUID, MAC and
  lease checks, IPv4/IPv6 anti-spoof, IPv6 link-local and ND/RA,
  DHCP/DNS. Test positive infrastructure and negative host-local or
  foreign bypass; do not weaken address holds.
  Sibling #316 lab PASS (`P5_2_SPOOF_PROTOCOL_PASS`).
- [x] **P5.3 — Discovery and indirect paths.** Observe mDNS/SSDP,
  broadcast/multicast, HA discovery, NAT/hairpin and authorized Forward
  traffic. Ordinary LAN discovery should work when safely supported;
  never allow Box-to-Box discovery/communication by multicast as a
  bypass. Document exact permitted/refused protocol behavior and
  limits; any unresolved owner-facing requirement remains open.
  Sibling #317 lab PASS (`P5_3_DISCOVERY_PASS`).

## P6 — nested isolation

Prerequisite P3–P5. Relative layers matter; see docs/design/NESTING.md.
- [x] **P6.1 — L0/L1.** Establish actual inner controller and separate
  sibling/foreign workloads. Independently verify each layer's owner
  and uplink; inner legitimate LAN and explicit Peer positive cases,
  same/cross Project negative, no inherited socket/token/parent scope.
  Sibling #318 lab PASS (`P6_1_NESTED_L01_PASS` on `pr304-p61b-host`).
- [x] **P6.2 — L2 and cross-layer regression.** Repeat at next nested
  layer, including relevant stop/start and parent relative uplink.
  Verify parent/sibling unrelated traffic unchanged. Record layer IDs,
  installed versions, exact guest/native packet evidence. Namespace-only
  or same-layer tests do not satisfy nested proof.
  Sibling #319 lab PASS (`P6_2_NESTED_L2_CROSS_LAYER_PASS` on
  `pr304-p62-host` under `pr304-p61b-host`; cold-boot `652b867d…`,
  retain `4f243fb1…`).

## P7 — failure and recovery acceptance

Prerequisite P4–P6. Use reviewed fault injection and original-operation
recovery tools only in owned disposable labs; preserve durable receipts.

- [x] **P7.1 — Interrupted policy/upgrade.** Interrupt before fence,
  between guard/ACL changes and after native effect before settlement;
  include stale review/drift, lost ACK and UNKNOWN. Inspect original
  root ledger, SQL and kernel independently, prove safe refusal or
  evidence-bound recovery; no blind replay, no broad cleanup.
  Sibling #321 lab PASS (`P7_1_FENCE_UNKNOWN_UNIT_PASS` + live
  corrupt-policy refuse/repair; migrate-interrupt packet path still
  tracked under P7.3).
- [x] **P7.2 — Restart and boot.** Test controller/Incus restart,
  lab cold boot, missing/tampered guard, active grants and partial
  originals, stop/start. Verify independent boot guard prerequisite
  and restrictive fallback before guest traffic; preserve boot flags.
  Sibling #321 lab PASS (`P7_2_LIVE_RESTART_BOOT_PASS` +
  `P7_2_MISSING_TABLE_BOOT_RESTORE_PASS`; op `a837510d…`).
- [x] **P7.3 — Recovery and retirement.** Test reviewed repair/rollback
  on supported pair, duplicate recovery and exact retirement/uninstall
  boundaries; preserve unrelated native resources, original history
  and retained user data as contracted. Re-run affected P3 traffic
  controls after recovery. Record retained or safely cleaned lab state.
  Sibling #323 lab PASS (`P7_3_RECOVERY_RETIRE_PASS`; op `a588817d…`
  on lab `0dcadb16-…`). Forward PlanLive refuses orphan `bw_lan_*`
  without installed policy (`partial LAN migrate observed`).

## P8 — final integration and merge readiness

Prerequisite P1–P7 completed or explicitly owner-dispositioned
unavailable evidence (never relabel NOT_RUN as PASS).
- [x] **P8.1 — Contract and integration review.** Review exact whole PR
  diff and all task comments; verify no missed caller, accidental scope
  expansion, stale docs, mixed policy/schema,
  unsafe rollback, unrelated change or unapproved dependency.
  Run repository formatting/source gates and focused final regression
  on exact tree; revalidate changed installed evidence as applicable.
  PASS: P3–P7 sibling content + #324 LAYOUT sync landed on
  `fix/lan-egress-topology-policy`; focused source/layout gates and
  `ci_source_checks` shell PASS on exact head `59fd6478`.
- [x] **P8.2 — Exact head CI and evidence.** Inspect actual applicable
  required source, native, distribution and schema/Forward workflow
  jobs for current HEAD/current base. Fix real failures; pending,
  cancelled/stale/deferred != PASS. Record exact tree, native acceptance
  matrix and limitations. Do not loosen CI/branch protection.
  PASS: exact head `59fd6478afc9c5e1625c1351f39054ce711a4fb9` — required
  checks green (quality-gate, distribution-build, S2 native, Forward
  install-policy, schema evolution); 50 SUCCESS / 0 failed / 8 skipped.
  Sibling empty Actions remain N/A (base≠v1); lab PASS retained on
  #307–#323.
- [x] **P8.3 — Handoff.** Update PR description/comment with factual
  implementation and validation summary, supported version consequences
  and remaining limitations. Ready only when the LAN acceptance gates
  are met. No merge or Stable publication unless separately instructed.
  PASS: handoff at agent-store `internal/pr304-p8-handoff.md`; #304
  remains draft and is **ready for Ka review** (no undraft/merge/Stable
  without Ka).

## R3 — network boundary experiment (active)

Owner handoff: https://github.com/vanishs/boxweave/pull/304#issuecomment-7829138142  
Plan: [PR304_BOUNDARY_EXPERIMENT.md](PR304_BOUNDARY_EXPERIMENT.md).

Takes priority over expanding R2 topology machinery. Fresh-install
baseline only; no historical upgrade/downgrade. Drafts; no merge.

- Control **A**: pin `#331` code `03170cccfdfac07422fde4cd6d6b45b4c58b8e10`.
- Candidate **B**: branch `cursor/pr304-r3-boundary-660a` from docs
  `d83670ba` (this experiment).
- Carry forward applicable security/recovery/delivery gates from R2.

### R3-0 — pin and measure

- [ ] **R3-0.** Matched labs; trace Create/Start/Stop/Delete/Peer through
  both services; count global GetProjects / GetNetworksAllProjects /
  GetInstancesAllProjects. Status: **IN_PROGRESS** — Create/Start Ready
  windows on scoped-lifecycle show `global_*=0` (lab `d7db67d1…`); Stop
  has no Ready path (recorded). Peer-planning baseline: A (`03170ccc`) /
  B (`e7bd2bcc…` @ `4a13ffce+`).

### R3-1 — remove routine global reads (packet rules unchanged)

- [ ] **R3-1.** Replace scoped Ready Own workload snapshot with exact
  owned Project/bridge observation + local kernel brif membership.
  Status: **PARTIAL** —
  - **R3-1.peer-planning** PASS on B (re-verify op `c6b0399c…` with
    hardened harness; prior `d421af1f…` retained). Harness binds
    grant/revoke `original_id`, expects 2 phases each; reads
    **scoped-lifecycle** JSONL (apply/execute). Empty / missing-key /
    grant-only cannot PASS. A format marks `owned_boundary`/`global_*`
    **unmeasurable**, not measured 0.
  - **R3-1.lifecycle-matrix** **PASS** on B after Ka `7830260712` harness
    tighten + lab re-measure (op `bbfa9e04…`; binary `988de426…` @
    `5c7d597e`). Prior voided run `48210540…` superseded. Expected Ready
    per op; Stop/Start N/A with path proof; split Stop/Delete +
    grant/revoke; apply≠execute. Evidence:
    `internal/pr304-r3-lifecycle-matrix-remeasure.md`.
  - **R3-1.packet-equiv** OPEN.
  - Kernel port path: Peer already uses
    `nativePeerGuardKernelPortsExactAt`; Ready now also calls
    `nativeLANOwnedBoundaryKernelPortsExactAt` (owned HostPorts vs
    `/sys/class/net/<bridge>/brif`) so Project NIC enum alone is not
    sufficient.     Live foreign attach/detach + owned baseline PASS (Ka `7830983904`).
    Ready-refuse correctly FAIL on Create UNKNOWN `1e21f6a1…`; Root log
    proves `owned bridge has 5 live ports, expected 4` — still **retain
    UNKNOWN** (Ka `7831443629`; no auto FAILED map;
    `PENDING_SETTLEMENT_SEMANTICS`). Start under foreign SUCCEEDED →
    isolation **OPEN** until traffic+Peer Guard/INPUT/FORWARD rows (nft
    table name ≠ PASS). Clean-lab isolation script
    `pr304_r3_foreign_brif_isolation.py` parallel. Same-name replace OPEN.
    Evidence: `…-bridge-port-lab-remeasure.md`, `…-product-fault.md`,
    `…-create-unknown-diagnosis.md`.
  Evidence: agent-store `internal/pr304-r3-1-ready-observe-pass.md`,
  `internal/pr304-r3-peer-planning-b-reverify.md`,
  `internal/pr304-r3-lifecycle-matrix-remeasure.md` (PASS; supersedes voided
  `…-b-pass.md` / OPEN note), `internal/pr304-r3-bridge-port-lab-partial.md`
  (Create UNKNOWN discarded `cdf5dc64…` after install re-seal).

### R3-2 — independent policy reduction

- [ ] **R3-2.** Start with host-address enumeration (H1) then foreign-prefix
  duplication (F1). ACL-only unit
  `TestGatewayOnlyHostNarrowsReject` shows gateway-only Host drops
  uplink-host rejects — **not** system INPUT/Forward reachability.
  Keep full-Host protection; H1 blocked until real traffic rows cover
  those destinations. Status: **IN_PROGRESS**.

### R3-3 … R3-5

See [PR304_BOUNDARY_EXPERIMENT.md](PR304_BOUNDARY_EXPERIMENT.md). Remain
OPEN until measured.

## R2 — LAN revision 2 (owner plan 2026-12-17)

Owner comment: https://github.com/vanishs/boxweave/pull/304#issuecomment-7818493454  
R2 IDs are distinct from historical P1–P8. Prior PASS labels do not sign
off this revision. Keep #304 draft; #325 experimental. Implement **B**
first; scoped C2 only subject to R2-P2/P3. No merge/publication/outer Host.
**Superseded for active work by R3 boundary experiment above**; retain
as historical evidence and applicable gate carry-forward.

### R2-P0 — architecture review (design decision only)

- [x] **R2-P0.** Decision recorded: implement B first; C2 only after
  P2/P3; do not ship C1 by default. Evidence: A host-churn FAIL /
  C2 host-churn PASS on prior Ka labs; B microbenchmark only.

### R2-P1 — trustworthy harness and B in the real planning path

- [x] **R2-P1.1 — Host-churn harness assertions.** Inspect FAILED grants
  `111a5598…`, `7cbdf536…`, `c229e235…` (nested ledger
  `SCOPED_PEER_V2_PRE_DISPATCH_REFUSED` on duplicate `allow:true`).
  Separate duplicate-grant tests from revoke→grant→revoke transitions;
  fail harness on unmet required peer/stop/start states; inject-fail
  path (`KA_DISPROOF_INJECT_FAIL=1`) exits nonzero.
  Status: **PASS** on #326 `934c5977` / lab `c250e24a…`
  (inject-fail `KA_R2P1_INJECT_FAIL_PASS`; full A records Ready digest
  drift + create-c UNKNOWN `e1fd6cc7…` as expected A verdict; MCP
  stop→delete cleanup; `phase(box_name=…)` TypeError fixed).
- [x] **R2-P1.2 — B once-per-planning-phase capture.** Wire
  `nativeLANLifecyclePlanningCapture` +
  `nativePeerScopedACLForLifecycleFromReady` into
  `nativePeerScopedRootTransitionForLifecycle`. Preserve apply
  rechecks/locks/ETags. Predicted B counts independent of N.
  Status: **PASS** (lab 2026-12-17) on activated `c250e24a…` with
  candidate `3e367802` / sha256 `61f1b556…`. Real MCP grant/revoke for
  **N=2** and **N=8** distinct members; in-process JSONL rows correlated
  to Peer `original_id`; each planning phase delta **1/2/2/1**
  (`match_b`); grant/revoke each recorded 2 phases (apply+execute) under
  one original. Unit proves harness rejects per-member Ready regression.
  Outer exec `782a0fec…` → `KA_R2P1_REALPATH_OBSERVE_SCRIPT_PASS`.
  Harness fix `adebb6dc` (multi-phase rows). `KA_OBSERVE_PLANNING_B_PASS`
  remains microbenchmark-only.

### R2-P2 — scoped admission and lifecycle integration

- [x] **R2-P2.** Replace lab-only C2 switch / lazy file with versioned
  root-owned durable policy during explicit install/migration. Trace
  Create/Start/Stop/Delete/Peer/offline/recovery/boot with targeted
  owned-bridge checks instead of full Host inventory equality. Prove
  foreign bridge + Host addr/route churn leave routine ops available
  (no UNKNOWN) from clean baselines. Subject to R2-P3 before product
  adoption. Status: **PASS** (lab 2026-12-17) on #327 / `c250e24a…`
  candidate `3e367802`. Split matrix from clean baselines under
  `MODE=SCOPED`: **foreign** (bridge + running foreign NIC), **addr**,
  **route**, then **combined** — each Create/Stop/Start/grant/revoke/
  Delete + traffic PASS; outer exec `dc9f456b…` →
  `KA_R2P2_HOST_CHURN_MATRIX_PASS`. Orphan seal without policy refuses
  Ready (unit). **Availability PASS retained.** Damaged-state coverage
  uses durable `inventory_sealed` activate/migrate evidence (not bare
  file presence). Unit rows D1–D5 **PASS**; **D6 PASS** on lab
  `d7db67d1…` with #330 `d80701e1` digest `455036bee5…` (hard
  stop/start + SCOPED Ready + damaged-state refuse). Boot recompile
  now tolerates ephemeral bridge ports and reseals live uplink
  indexes; owned-stale reclaim uses the refreshed policy digests.
  Prior lab `0da29955…` retained as preflight evidence only.

  | ID | Case | Status |
  | --- | --- | --- |
  | R2P2-D1 | Missing required seal (`inventory_sealed`) refuses | **PASS** unit |
  | R2P2-D2 | Historically unsealed policy keeps full Ready select | **PASS** unit |
  | R2P2-D3 | Residual plans/seal without policy refuses | **PASS** unit |
  | R2P2-D4 | Interrupted/truncated seal refuses (no full fallback) | **PASS** unit |
  | R2P2-D5 | Same-name uplink: strict refuse vs boot AllowIndexDrift | **PASS** unit |
  | R2P2-D6 | Boot + `boxweave` + `boxweave-scoped-lifecycle` agree | **PASS** lab `d7db67d1…` / `d80701e1` |

### R2-P3 — packet safety gate before adopting scoped policy

- [ ] **R2-P3.** Matched A vs B+scoped fixtures; continuous probes;
  protected HTTPS/uplink/foreign guest; Peer revoke; IPv4/IPv6.
  Status: **MOSTLY PASS** on lab `d7db67d1…` / #330 `d80701e1`
  digest `455036bee5…` (`KA_R2P3_CONTINUOUS_PROBE_SCRIPT_PASS
  scenario=all`). R2P3-10 still OPEN (needs comparable A vs SCOPED on
  this candidate). Incident `c250e24a…` UNKNOWN preserved.

  | ID | Case | Status |
  | --- | --- | --- |
  | R2P3-W | Affirmative SCOPED Ready + service digest witness | **PASS** `d80701e1` |
  | R2P3-01 | Continuous probe during foreign bridge+running NIC (SCOPED) | **PASS** (9 samples) |
  | R2P3-02 | Continuous probe during Host addr-only churn (SCOPED) | **PASS** (7 samples) |
  | R2P3-03 | Continuous probe during Host route-only churn (SCOPED) | **PASS** (7 samples) |
  | R2P3-04 | Real foreign guest denied (not only GW) | **PASS** (`198.19.77.131`) |
  | R2P3-05 | Host uplink/bridge/doc + private HTTPS Host deny during churn | **PASS** |
  | R2P3-06 | Peer revoke blocks / regrant allows during Host churn | **PASS** |
  | R2P3-07 | P3.1 basic connectivity under SCOPED Ready (reuse) | **PASS** retained (note binary) |
  | R2P3-08 | P3.2 peer isolation under SCOPED Ready (reuse) | **PASS** retained (note binary) |
  | R2P3-09 | IPv4+IPv6 peer allow parity during foreign churn | **PASS** |
  | R2P3-10 | Matched A vs SCOPED (comparable on this candidate) | **OPEN** |
  | R2P3-11 | After scoped-lifecycle restart: Ready SCOPED + denies hold | **PASS** |

### R2-P4 — ordinary installation, upgrade and compatibility

- [x] **R2-P4.** Fresh + v1.7.1→candidate install/upgrade with documented
  user commands; retain Boxes/Peer/Forward; reboot checks.
  Status: **PASS** lab evidence on `cursor/pr304-r2-p4-660a` (stacked on #329).
  Product CLI: `native-lan-topology-{status,activate-plan,activate,
  migrate-plan,migrate-apply}` (no `BOXWEAVE_PR304_*` for activate/migrate).
  Labs: fresh `d76a949c…`, missing-uplink `663c3609…`, upgrade `cf19c2db…`
  (candidate `1.7.2-dev.pr304p42` @ `965e3c5f…` SHA256 `f8587ff8…`).
  Note: policy reverse still via install.test env gate; product reverse CLI
  not yet exposed. Ordinary downgrade plan refused
  (`UPGRADE_DOWNGRADE_EXPLICIT_REQUIRED`).

  | ID | Case | Status |
  | --- | --- | --- |
  | R2P4-CLI | Product activate/migrate CLI + docs (no test env flags) | **PASS** unit |
  | R2P4-02u | Ambiguous/missing exclusive uplink refuses in activate-plan | **PASS** unit |
  | R2P4-BOOT | Typed FOREIGN refuse; owned-stale fence-first reclaim | **PASS** unit + lab D6 (`d80701e1`) |
  | R2P4-ACT | Activate binds live inventory; owned Boxes → migrate | **PASS** unit |
  | R2P4-PEER | Migrate loads Peer snapshot; BridgeGroup stored | **PASS** unit |
  | R2P4-RET | Downgrade retires satellite files (audit set) | **PASS** unit |
  | R2P4-ST | `native-lan-topology-status` on activated lab | **PASS** lab `d76a949c…` (`topology-lan-v1`, ready_ok) |
  | R2P4-02a | Activate-plan refuses when installed policy already present | **PASS** lab `d76a949c…` (`R2P4_02A_REFUSE_PRESENT_POLICY_PASS`; prior `4e6efc97…`) |
  | R2P4-01 | Documented fresh install → topology via user commands | **PASS** lab `d76a949c…` (`R2P4_01_DOCUMENTED_ACTIVATE_PASS`; groups 31415/31416; plan `8acca5ad…`; no `BOXWEAVE_PR304_*`) |
  | R2P4-02 | Ambiguous/missing uplink review refuses before unsafe write | **PASS** lab `663c3609…` (plan `ready=false` exclusive-group blockers; activate refuses; no policy write) |
  | R2P4-03 | v1.7.1→candidate upgrade retains Boxes/Peer/Forward/flags | **PASS** lab `cf19c2db…` (`P4_2_UPGRADE_CANDIDATE_PASS`; 4 Boxes RUNNING post-upgrade; Forward retained) |
  | R2P4-04 | Post-upgrade migrate: retained + new Boxes LAN/WAN/Peer | **PASS** lab `cf19c2db…` (product `migrate-plan`/`migrate-apply`; `topology-lan-v1` ready_ok; Boxes restarted) |
  | R2P4-05 | After reboot: internet on/off + Peer isolation hold | **PASS** lab `cf19c2db…` (stop/start; Ready `topology-lan-v1`; `P4_2_POST_MIGRATE_PACKETS_PASS`) |
  | R2P4-06 | Reviewed reverse (policy) + binary downgrade/re-upgrade | **PASS** lab `cf19c2db…` (policy reverse → legacy; ordinary downgrade plan `UPGRADE_DOWNGRADE_EXPLICIT_REQUIRED`, candidate retained) |
  | R2P4-07 | Unsupported conversion refuses; state unchanged | **PASS** lab `cf19c2db…` (bad bridge / migrate-without-policy refuse; ledger unchanged) |

### Historical #305–#324 absorption (no wholesale restack)

Integrate by file/diff against #304 head; do not re-merge historical
branches. Inspect script side effects (#319) fixed read-only in this
branch. Product stack remains #326→#327→#329→#330.

### R2-P5 — end-to-end, interruption and nesting

Use actual authenticated MCP operations against activated fixtures with
2 and 8 real Boxes. Run ≥5 measured grant/revoke cycles per size after
warmup; record absolute whole-op latency. Interrupt before/after fence,
guard, ACL and durable commit; missing/tampered policy; service restart;
failed migration; supported recovery/retirement. Repeat critical
LAN/Peer/Host/foreign isolation across L1/L2. Reconfirm P1 scan scaling
and P2 availability on the integrated build.

- [ ] **R2-P5.** MCP N=2/8 timing; interrupt/recovery; L1/L2 isolation.
  Status: **IN_PROGRESS** on `cursor/pr304-r2-p5-660a` (stacked on #330).
  Harness: `scripts/pr304_r2p5_mcp_timing.{sh,py}`,
  `scripts/pr304_r2p5_interrupt_recovery.sh`. Lab: `d7db67d1…`
  (topology-lan-v1 Ready; binary digest `455036bee5…`).

  | ID | Case | Status |
  | --- | --- | --- |
  | R2P5-01 | MCP N=2/8 timing (≥5 cycles after warmup) | IN_PROGRESS lab `d7db67d1…` |
  | R2P5-02 | Interrupt/boot + tamper refuse (P7.1/P7.2) | NOT_RUN |
  | R2P5-03 | Recovery/retire + re-forward (P7.3) | NOT_RUN (needs PRE snapshot) |
  | R2P5-04 | L1/L2 nested isolation reconfirm | NOT_RUN |
  | R2P5-05 | Reconfirm P2 Ready availability on integrated build | PASS lab `d7db67d1…` (topology Ready) |

### R2-P6 — simplify and verify the actual deliverable

- [ ] **R2-P6.** Remove experiment flags; evidence index; quality gates
  on integrated #304 head. Status: **NOT_RUN**.
