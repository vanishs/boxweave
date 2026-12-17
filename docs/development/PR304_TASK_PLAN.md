# PR 304 — executable task handoff

Status: active implementation plan; not a release or acceptance receipt.
Planning input: `7dc4d1decbb3fa699867cfafecdb43edc756ff9b`.
Scope: [LAN design and OAuth scope](LAN_EGRESS_POLICY.md); [PR discussion](https://github.com/vanishs/boxweave/pull/304).
The owner may dispatch one task ID (for example P2 or P2.2) to a new agent
without copying prior conversations. This file is the task contract.

## Dispatch protocol

1. Read this file at the **current PR head**, repository AGENTS.md,
   module AGENTS.md and the requested task's references. Check PR head,
   status, recent comments and predecessor evidence; do not assume this
   planning SHA is still the head. Work on the PR branch
   `fix/lan-egress-topology-policy`, never directly on v1.
2. A parent task (P2, O2, etc.) means finish its listed children in order,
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
   BLOCKED and PASS; a generic SDK test is not actual Cursor proof.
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
  Incus/product proof; P1 remains open. Do not reimplement those candidates.
- LAN track order: P1 -> P2 -> P3 -> P4 -> P5 -> P6 -> P7 -> P8.
- OAuth track: O0 -> O1 -> O2 -> O3 -> O4. O0 may run before P1;
  if actual Cursor is unavailable, record the missing client evidence
  and proceed with the standards-based O1–O3 work; do not mark O0 PASS
  or claim the original problem fixed. Revisit that evidence in O4.
- Recommended owner dispatch: P1, P2, P3, then O0–O4, then P4–P7 and P8.
  P4 must test the combined final schema/layout candidate *after* O2/O3.
  O4 can share an installed HTTPS fixture, but cannot substitute for
  LAN proof. Integration fixes discovered during P3–P7 return to the
  responsible component and require rerunning impacted evidence.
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

- [ ] **P2.1 — Versioned contract and ACL compiler.** Define explicit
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
  P2.1 audit started; compiler/digest and persisted policy contract not
  yet implemented. No P2 completion or P3 eligibility claimed.
- [ ] **P2.2 — Root guard writer and fence.** Implement scoped nft
  installation/replacement and independent readback using P1.2, under
  root-only existing transaction/lock model. Record original intent,
  review digest, fence, verified installed state and recovery evidence.
  Install deny/fence before relaxation, preserve unrelated tables,
  reject stale approval or changed boundaries, refuse uncertainty.
  Test lost ACK, pre/post-write failures, duplicate/recovery and drift;
  isolated kernel mutation tests confirm fence persists on failure.
  PASS: no permissive path before verified guard, no foreign writes.
- [ ] **P2.3 — Fresh install and boot.** Wire new policy into reviewed
  fresh prepare/install, systemd guard prerequisite and boot restore.
  Preserve native autostart rules and existing cold-boot degraded policy
  only with proven restrictive guard; no new uncontrolled boot fallback.
  Persist policy/review identity appropriately, cover restart, absent/
  tampered tables, configuration drift, failure ordering and uninstall
  ownership. PASS: real fresh lab install, guard independently verified
  before start/ACL relaxation; failure remains fenced.
- [ ] **P2.4 — Create and lifecycle.** Integrate policy with UUID-derived
  ACL, stopped quarantine, NIC/lease/anti-spoof and lifecycle admission
  for create/start/stop/restart/delete and applicable clone/import/
  restore consumers. Never attach an active unverified policy or
  accidentally authorize address reuse. Exercise focused lifecycle
  and exact native/ledger checks; verify failed Create/Delete originals
  remain recoverable and unrelated resources untouched.
- [ ] **P2.5 — Peer transitions and recovery.** Integrate exact directional
  grant/revoke, ACL ETag CAS, root transition and conntrack cleanup,
  boot journal updates, root recovery and original-bound UNKNOWN.
  Preserve deny-first revoke/allow-last grant and reverse/unrelated flows.
  Verify native guard plus ACL and journal readback before settlement.
  PASS: positive and negative transition tests including interrupted
  grants/revokes and wrong incarnation; no arbitrary network editor.
- [ ] **P2.6 — Diagnostics, full caller audit.** Trace all old blocked-range
  and policy/digest callers, including offline Doctor, state audit,
  degraded boot, retirement, upgrade readiness and recovery. Select
  behavior by stored version, not guessed current policy. Doctor
  observations read-only; repair only existing reviewed host-local
  paths. Update contract docs with actual implementation. PASS:
  no unversioned live compile/verify path, mismatch refusal tests,
  focused integration green. Do not implement existing-install migration
  here; old deployments remain on verified legacy policy pending P4.

## P3 — fresh installed network acceptance

Prerequisite P2. Reuse `scripts/s5b_peer_production_native.py/.sh`,
`scripts/s4_b3_native_packet_probe.go`, applicable
`network_peer_*native_test.go`, and
`tests/mcp/scenarios/peer-{forward-baseline,ipv6-packet}.json`.
Extend existing fixture where practical; use actual installed binaries,
authenticated MCP to create/manage owned Boxes, independent packet probes
and positive controls (not mere generated ACL strings).

- [ ] **P3.1 — Basic dual-stack connectivity.** Fresh nested install;
  reachable ordinary private/CGNAT/ULA LAN and WAN on reviewed boundaries
  and HTTPS GDS-like fixture; internet=false denies ordinary egress;
  unsolicited ingress and sensitive host services/metadata refused.
  Capture TCP/UDP/ICMP as applicable, route and guard counters; prove
  destination actually responds independently before claiming a drop.
- [ ] **P3.2 — Workload isolation and Peer.** Actual same-Project and
  foreign Project private and globally addressed workloads, default
  denial, exact owned directional grant/revoke, reverse/unrelated
  flows preserved, existing connection cleanup and anti-spoof.
  Confirm UUID/NIC binding and kernel/native poststate.
- [ ] **P3.3 — Forward and infrastructure integration.** DNS/DHCP/IPv6
  ND/RA, existing TCP/UDP/Unix Forward modes and external binds with
  normal approval; host proxy and DNAT/hairpin cannot bypass isolation.
  Run baseline endpoint tests on the candidate, verify unrelated traffic.
  PASS for P3 only if all required positive and refusal packet controls
  match; report unsupported real external device separately from fixture.

## P4 — compatible upgrade and downgrade

Prerequisite P3 and O2/O3 schema contract finalized (prefer O4 complete).
Inspect `internal/install/forward_upgrade_{plan,apply,gate,receipt,witness}.go`,
`internal/state/schema_migration_{registry,pair,apply,witness}.go`,
current installed upgrade scripts and published release compatibility.
Do not cross the Schema 10 baseline or assume old binaries understand
new protected native state.

- [ ] **P4.1 — Review and migration implementation.** Exact source
  release v1.7.1 plus supported lineage; review preimages, version and
  approved migration plan; fence before changing ACL, independently
  verify guard and native/SQLite poststate before publishing migration.
  Retain old receipts and ownership, no reinstall/manual ACL edit.
  Coordinate with O2 schema edge; do not invent a second schema writer.
  Define supported reverse transition, including confidential OAuth
  clients: never silently turn a secret-bearing client into public.
  Refuse a downgrade that cannot safely preserve/disable the feature
  under existing reviewed downgrade policy. Test positive and refusal
  plans, stale digest and partial migration handling.
- [ ] **P4.2 — Installed upgrade acceptance.** Install exact published
  v1.7.1 in independent lab; populate actual Boxes, Peer grants/revokes,
  static addresses, MAC, boot flags, data/volumes, artifacts, Forward
  modes and OAuth/Bearer grants. Upgrade through reviewed entrypoint.
  Compare state and kernel/native identities, actual traffic and
  credentials before/after; prove unrelated resources untouched.
- [ ] **P4.3 — Installed reverse and forward again.** Exercise documented
  compatible downgrade/re-upgrade with real version pairs and state
  populated after the upgrade. Verify legacy protection on downgrade,
  existing public grants retained and any unsupported confidential
  client state refused or handled only by an explicitly approved,
  documented policy. Test refused transition leaves state unchanged.
  PASS: both directions and actual effects verified; if policy forbids
  a specific state, show exact refusal rather than claim it migrated.

## P5 — dynamic topology and edge-protocol acceptance

Prerequisite P3/P4. Focus on drift after a functioning candidate, not
reimplementing P1 review. Reuse native fixture and safe root-owned lab
topology updates.

- [ ] **P5.1 — Route and interface evolution.** Add/delete bridges,
  Projects, route tables, policy routing, VPN/physical-relative uplinks,
  overlap, host IP/ifindex changes, external workload route and
  interface replacement. Verify ambiguous/new paths fail closed and
  reviewed convergence permits legitimate LAN again. Observe packets
  during transitions and verify no unmanaged network changes.
- [ ] **P5.2 — Identity/spoof/protocol cases.** Reuse addresses and
  instance names only in permitted lab fixtures; verify UUID, MAC and
  lease checks, IPv4/IPv6 anti-spoof, IPv6 link-local and ND/RA,
  DHCP/DNS. Test positive infrastructure and negative host-local or
  foreign bypass; do not weaken address holds.
- [ ] **P5.3 — Discovery and indirect paths.** Observe mDNS/SSDP,
  broadcast/multicast, HA discovery, NAT/hairpin and authorized Forward
  traffic. Ordinary LAN discovery should work when safely supported;
  never allow Box-to-Box discovery/communication by multicast as a
  bypass. Document exact permitted/refused protocol behavior and
  limits; any unresolved owner-facing requirement remains open.

## P6 — nested isolation

Prerequisite P3–P5. Relative layers matter; see docs/design/NESTING.md.
- [ ] **P6.1 — L0/L1.** Establish actual inner controller and separate
  sibling/foreign workloads. Independently verify each layer's owner
  and uplink; inner legitimate LAN and explicit Peer positive cases,
  same/cross Project negative, no inherited socket/token/parent scope.
- [ ] **P6.2 — L2 and cross-layer regression.** Repeat at next nested
  layer, including relevant stop/start and parent relative uplink.
  Verify parent/sibling unrelated traffic unchanged. Record layer IDs,
  installed versions, exact guest/native packet evidence. Namespace-only
  or same-layer tests do not satisfy nested proof.

## P7 — failure and recovery acceptance

Prerequisite P4–P6. Use reviewed fault injection and original-operation
recovery tools only in owned disposable labs; preserve durable receipts.

- [ ] **P7.1 — Interrupted policy/upgrade.** Interrupt before fence,
  between guard/ACL changes and after native effect before settlement;
  include stale review/drift, lost ACK and UNKNOWN. Inspect original
  root ledger, SQL and kernel independently, prove safe refusal or
  evidence-bound recovery; no blind replay, no broad cleanup.
- [ ] **P7.2 — Restart and boot.** Test controller/Incus restart,
  lab cold boot, missing/tampered guard, active grants and partial
  originals, stop/start. Verify independent boot guard prerequisite
  and restrictive fallback before guest traffic; preserve boot flags.
- [ ] **P7.3 — Recovery and retirement.** Test reviewed repair/rollback
  on supported pair, duplicate recovery and exact retirement/uninstall
  boundaries; preserve unrelated native resources, original history
  and retained user data as contracted. Re-run affected P3 traffic
  controls after recovery. Record retained or safely cleaned lab state.

## O0 — Cursor investigation

References: [connection guide](../getting-started/CONNECT_MCP.md),
`internal/control/oauth.go`, `internal/state/oauth.go`, RFC 7591,
RFC 8252 and MCP authorization specification. Current server only
advertises none, rejects secrets, accepts HTTPS or HTTP loopback
redirects, requires exact registered redirect/resource and S256;
no requested application scopes. Cursor supports static client ID
with optional secret; desktop and web callback surfaces differ.

- [ ] **O0.1 — Reproduce and classify.** Identify actual Cursor version
  and surface, use isolated authorized HTTPS controller and sanitized
  MCP output/wire metadata. Inspect anonymous 401, protected resource
  and issuer metadata, register method and redirects, authorize query
  parameter names (redact values as needed), callback and token result.
  Distinguish tunnel/configuration, invalid custom-scheme redirect,
  mismatched callback, DCR/auth method and missing resource/PKCE.
  Never record raw credentials, codes, tokens, state or verifier.
  Record actual failure stage and reproducible request shape. If Cursor
  unavailable, record BLOCKED with exact requested user action, plus
  independent source/protocol tests; do not guess root cause.
- [ ] **O0.2 — Contract choice.** Document exact supported callback
  forms and token methods based on evidence. Prefer static public
  client registration; maintain DCR for other clients. Do not accept
  missing resource, broaden redirect matching or add scopes just for
  compatibility. Any redirect scheme expansion needs explicit security
  review; prefer exact supported HTTPS/loopback. No new dependency.

## O1 — static public-client registration

Prerequisite O0 source/protocol review; actual Cursor evidence may
remain blocked. `cmd/boxweave/main.go`, `internal/state/oauth.go`,
`internal/state/credential_inventory.go`.

- [ ] **O1.1 — Store path.** Separate reusable validation and bounded
  atomic registration from public DCR admission/rate controls. Add
  host-local pre-registration using existing oauth_clients table,
  generated ID, reviewed exact redirect(s), same 200 capacity; maintain
  existing DCR behavior. No new schema expected. Test bad redirects,
  duplicate/capacity races, unknown ID and public authorize+refresh.
- [ ] **O1.2 — CLI.** Add proposed `oauth-create-client` using current
  dedicated service-account, Project and local permission checks.
  Interactive selection/name/redirect confirmation and safe scriptable
  input if needed; show client ID once/with inventory, not approval
  password. Add help, argument validation and unauthorized caller
  refusal tests. Verify manual ID skips DCR against a protocol client;
  browser approval and PKCE still required. No MCP admin tool.

## O2 — optional static secret

Prerequisite O1. Reuse Go crypto, go-oauth2 v4, SDK and SQLite; retain
the existing atomic state implementation, not library Manager.

- [ ] **O2.1 — Schema and secure registration.** Add explicit per-client
  auth method and digest-only storage of high-entropy server-generated
  secret; default all existing clients to none. Enforce method/digest
  constraints, register static secret locally only; never accept
  caller-supplied secret at DCR endpoint. Use supported next schema
  edge, fixture/fingerprint and forward/reverse review; do not erase
  or reinterpret legacy grants. If downgrade cannot represent
  confidential clients, refuse rather than silently remove protection.
  Tests for existing database, new public/confidential rows, rollback
  and secret absence from SQL inventory outputs.
- [ ] **O2.2 — Token endpoint/client authentication.** Implement supported
  basic/post methods based on observed interoperability and RFC;
  use explicit stored method, constant-time digest comparison and
  reject mixed/duplicated or missing/wrong credentials. Validate before
  consuming code or rotating refresh; bind validation and grant mutation
  atomically against concurrent rotation/revocation. Keep exact
  redirect/resource, PKCE and original stable Actor. DCR public
  none continues; advertise only actually supported methods.
  Test successful code and refresh for all advertised methods,
  wrong/missing secret no-state-effect, replay, wrong ID/resource/
  redirect/PKCE, malformed Basic/form, and concurrent exchange/refresh.
- [ ] **O2.3 — Integration and migration source gates.** Verify
  `internal/state`, `internal/control`, `cmd/boxweave` targeted tests,
  race tests where applicable, schema registry and CLI migration
  fixture tests including no-op failures. Coordinate installed
  upgrade with P4. Confirm go.mod/go.sum unchanged.

## O3 — credential lifecycle

Prerequisite O2. Use existing `credential_inventory.go`,
`oauth-list-clients`, `oauth-remove-unused-client`, grant revoke.

- [ ] **O3.1 — Operator flow and inventory.** Extend local create CLI
  with explicit public/confidential selection; protect terminal one-time
  secret delivery, never arguments/env logs, MCP or returned inventory.
  Show auth method and non-secret status in bounded inventory; reuse
  existing client/grant references and removal constraints. Test
  service-account permission, pagination, secrets redacted, capacity.
- [ ] **O3.2 — Rotation/revocation.** Define/document precise semantics:
  old client secret immediately fails future exchanges/refresh; existing
  access/grants remain governed by explicit grant revocation and expiry
  (unless approved stronger policy is documented). Preserve retained
  grant history and Actor identity. Add local rotation command using
  existing review/permission pattern, test concurrent token mutation,
  wrong/old secret, new secret, revoke and unused client removal.
  No password reset or broad revoke as a side effect.

## O4 — compatibility acceptance and documentation

Prerequisite O3. Reuse `scripts/s4_oauth_installed_probe.go`,
`scripts/s4_oauth_native_integration.sh`, existing HTTP/control tests.
- [ ] **O4.1 — Installed OAuth matrix.** Dedicated installed controller
  through reachable HTTPS: DCR and registered public/confidential
  clients; browser approval, code+PKCE, refresh, old-secret rejection,
  revoked grant, list and owned-only authenticated `host_status`/
  `box_list`. Test unauthenticated and invalid requests unchanged.
  Record source/binary and independent protocol observations.
- [ ] **O4.2 — Real clients.** Actual Cursor static ID-only and ID+secret
  where supported; appropriate DCR regression; confirm authorization
  window, password approval, callback, discovery, read-only tools,
  reconnect/refresh. Test ChatGPT and Codex real client flows where
  available. If unavailable, record exact client gap; protocol
  emulation cannot certify a real client. Revisit O0 blockage.
- [ ] **O4.3 — User/developer docs.** Update connection guide and CLI
  documentation/affected Skills with actual commands, config examples,
  exact callback and method behavior, credential handling/rotation,
  existing DCR guidance, migration and limitations. Run format/link
  checks. Do not document proposed commands as implemented until
  verified. Mark O4 complete only with applicable actual evidence.

## P8 — final integration and merge readiness

Prerequisite P1–P7 and O0–O4 completed or explicitly owner-dispositioned
unavailable evidence (never relabel NOT_RUN as PASS).
- [ ] **P8.1 — Contract and integration review.** Review exact whole PR
  diff and all task comments; verify no missed caller, accidental scope
  expansion, secret exposure, stale docs, mixed policy/schema,
  unsafe rollback, unrelated change or unapproved dependency.
  Run repository formatting/source gates and focused final regression
  on exact tree; revalidate changed installed evidence as applicable.
- [ ] **P8.2 — Exact head CI and evidence.** Inspect actual applicable
  required source, native, distribution and schema/Forward workflow
  jobs for current HEAD/current base. Fix real failures; pending,
  cancelled/stale/deferred != PASS. Record exact tree, native acceptance
  matrix and limitations. Do not loosen CI/branch protection.
- [ ] **P8.3 — Handoff.** Update PR description/comment with factual
  implementation and validation summary, supported version/credential
  consequences and remaining limitations. Ready only when both tracks
  meet gates. No merge or Stable publication unless separately instructed.
