# Host Artifact Handoff — design investigation

Status: owner requested a separate design/development PR. This is a proposal, not an implemented interface, release approval, or permission to expose the Host filesystem. Keep GPU PR #249 independent.

## Problem and observed evidence

In #249, an exact test candidate was compiled inside L1 test2's owned build Box. The Agent verified the binary and matching installer but could not deliver them into the L0 operator's filesystem or invoke the Host-local upgrade. See [P5 evidence](https://github.com/vanishs/boxweave/pull/249#issuecomment-7505232367) and [preflight handoff](https://github.com/vanishs/boxweave/pull/249#issuecomment-7505304543). The product correctly confines guest file and Exec tools to owned Boxes. The operational friction is the last-mile transfer of already generated data, not missing Host administrator authority.

Useful general use cases: build output delivery, application configuration review, portable archives, reports and data exports. A Host-local operator may already use Incus file pull or MCP client downloads, but neither is a uniform BoxWeave-owned artifact handoff. Do not solve the upgrade case by adding a remote Host shell or automatic installer.

## Existing implementation and product constraints

- [Permanent product boundary](../decisions/PRODUCT_BOUNDARY.md), [scope](../product/SCOPE.md) and [security](../design/SECURITY.md) prohibit general Host shell/files and administrator passthrough, maintain one Layer-bounded Actor capability, and keep installation/maintenance Host-local.
- [MCP contracts](../design/MCP_TOOL_CONTRACTS.md#c4-file-and-artifact-composition-pr-208) already support `artifact_apply(action=from_file, source_box_id, source_path)` for exact owned regular guest files (0–128 MiB), private sealed file-kind Artifacts, SHA-256, independent resource IDs and durable operations. Artifacts survive source deletion. `artifact_read` supports paged read of sealed bytes; `box_file_transfer(mode=from_artifact)` only publishes to an exact owned guest.
- [Artifact handlers](../../internal/control/artifact_tools.go) and existing private stage/ledger logic enforce ownership, immutable sealed bytes, capacity, contiguous verified prefixes, and honest UNKNOWN. Existing Artifact caps are 2 GiB per object for archive kinds, 8 GiB logical reservation and 16 objects per layer; file-kind cap is distinct. Recheck actual source and supported kinds in P0; do not infer physical quota or automatic cleanup from logical caps.
- [Forward upgrade](../getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline) requires exact reviewed target bytes, source/target lineage and native proof, explicit operator approval. SHA-256 establishes byte integrity, not provenance, legitimacy or execution authorization.
- No cross-layer resource authority or automatic forwarding. A Layer's own Host may be an ordinary Box of the parent Layer; the parent capability remains independent.

## Proposed architecture

Use the existing private Artifact Store, not a new MCP-writable Host directory.

1. Agent exports a regular owned guest file into the existing sealed Artifact Store through the existing MCP tool, retaining original operation and artifact IDs plus digest. No new Host path argument, no automatic delivery, no executable installation action.
2. Agent gives the operator the Layer identity, exact artifact ID, expected size/digest and intended purpose. These are untrusted data until the operator verifies them.
3. A narrowly scoped Host-local operator CLI may inspect/list eligible sealed artifacts and explicitly claim one by exact ID and digest. The operator alone selects an output location (prefer a newly created private export directory and fixed safe filename or explicit local destination). Candidate naming/CLI spelling is not decided. Prefer a verified regular file, exclusive creation, no overwrites, no symlink traversal, no arbitrary source paths, no trust in artifact labels or supplied filename. No new network listener or MCP tool if feasible.
4. Stage read verifies exact Layer, ownership/ledger, sealed state, object kind, byte count and independently recomputed SHA-256 at point of use. Publication should have bounded copy, no partial successful file, restrictive permissions, no execute bit, safe cleanup of only the new temporary file, and durability appropriate to documented guarantees. Design a no-clobber publication primitive and test concurrent rename/delete/claim. Do not expose private stage paths or grant the operator's authority to the MCP Actor. A claimed copy is operator-owned; its deletion is not an MCP action.
5. Operator reviews content and provenance independently and invokes existing installation or maintenance commands separately if desired. Never auto-execute, auto-extract, import into host system paths, trigger an upgrade, publish a release, or treat conversation consent as backend approval.

The initial feature should be **outbound handoff only**. Any Host-to-Box import, multi-artifact bundle, cross-Layer route, new token scopes or generalized file management needs separate justification. No arbitrary Host source/read, Host write, Host exec, permission expansion or automatic parent/child coordination.

## Threat model and design questions

Treat guest bytes, filenames, metadata, descriptions and receipts supplied by a client as untrusted. Review confused-deputy attacks, path traversal, symlinks/hardlinks, special files, TOCTOU, partial or interrupted copy, concurrent artifact deletion and repeated claims, actor/Layer boundary, disk exhaustion, sensitive content, tampered stage/ledger and upgrades/retirement. Prefer existing nonroot runtime and existing trusted local CLI boundary; do not introduce a root network service or make the private stage world/group-readable. Consider whether an existing authenticated local client download already suffices and compare added complexity. If safe exclusive host-local publication cannot be proved, do not implement it.

Audit must distinguish artifact creation, operator review/claim, destination publication and later installation; no claim of successful upgrade from file copy. Limit data in logs (no secret file content, no foreign IDs). Retention and capacity reuse must be explicit: do not change source deletion, existing expiry semantics, UNKNOWN or logical reservations merely to make a handoff succeed. Analyze compatible behavior across forward upgrade and retirement; no new schema or service unless justified.

## Rolling development plan

- P0: verify exact current v1 source, Artifact stage/ledger, existing local CLI identity/authorization and export mechanics; compare no-change/manual pull, authenticated local client download and a narrow claim CLI. Decide whether feature warrants implementation and document the precise scope exception, if any.
- P1: choose smallest local-only contract, threat model, resource/size/lifetime semantics, atomic/exclusive publication and audit/receipt model; establish refusal and interruption behavior. No public MCP expansion by default.
- P2: implement selected local operator interface and relevant unit tests, reuse existing Artifact store; preserve existing MCP and installed lineage. Review capacity/cleanup, privilege separation, exact digest and durable evidence.
- P3: installed integration: ordinary authorized owned file -> sealed artifact -> explicit Host-local claim -> verified bytes; source deletion independence; exact retry/conflict, revoked/foreign scope, tampered/missing/unsealed/oversize, symlink/special-file/existing destination and interrupted/concurrent cases. Prove no unintended Host effects; no auto-execution.
- P4: operator docs and usage guidance, contract/catalog consistency if affected, upgrade and retirement compatibility, exact-source acceptance, final review and decision. Revise subsequent stages when actual findings change the design; no public release implied.

P0 must decide whether this is a local export convenience within the current maintenance boundary or requires a precise owner-approved product-scope amendment. Do not silently weaken the security invariant or modify AGENTS.md for routine implementation details. No code or runtime change in this initial design checkpoint.

## P0/P1 decision — 2026-12-08

Reviewed v1 at 5ccd7acf3339b281c1afa02affefba57743e646b: artifact_tools.go,
artifact_worker.go, artifact_ledger.go, the product boundary, local connection
guide, and existing scripts/mcp_testkit.py. The existing artifact_read
already authenticates the Actor, confines the Layer, rejects unsealed data,
checks the private inode/size and returns bounded 128 KiB pages with range
digests. Direct Root access to the store would duplicate these boundaries.
The manual #249 route required two Layer hops for three files and checksum
verification at both hops. A 38 MiB file needs about 304 existing read calls;
a local automated client removes the human/Agent byte relay, not the
underlying page count or independent cross-Layer authorization.

**Selected alternative:** optional operator-side Python utility, reusing the
existing loopback-only, read-only MCP client and ordinary authorized Bearer
credential. No server API, ledger, role, service, installer or private stage
access changes. Python 3.10+ and a matching source checkout are required;
it is not automatically installed. This is ordinary client-side download
and does not require amending the permanent product boundary. Do not add a
bundle or cross-Layer forwarding. No automatic credential issuance. Existing
file-kind limit (128 MiB); archive kinds are deliberately excluded.

- Exact operator-reviewed Project, Artifact ID, size and digest are required.
  Project names may recur on different hosts: independently select the
  intended local controller/SSH tunnel; Project is not global host identity.
- Verify sealed file metadata, every range identity/offset/length/EOF/digest,
  whole digest and local readback. Recheck Project and metadata before local
  publication. No server-wide lock is assumed: a deletion/revocation after
  the last authorized observation cannot revoke bytes already downloaded.
- Operator selects an existing private owned absolute directory, with no
  symlink components. Generated ID-based filename, 0600, exclusive temporary
  file and atomic no-clobber hard-link publication; fsync bytes and directory.
  No remote filename/path interpretation or execute bit. Directory identity
  is rechecked; local operator is responsible for trusted ancestors.
- No remote mutations, cleanup, credential or archive execution. Ordinary
  failure before publication removes only this attempt's temporary file.
  A killed process may leave a private .partial file. No automatic resume
  or overwrites: inspect any existing output, then use a fresh private
  directory for retry. If publication occurred but completion cannot be
  confirmed, report that distinction rather than removing the published file.
- JSON receipt confirms only the verified local copy, not build provenance,
  installation approval or remote durable Operation. The operator retains
  the receipt privately if needed. Source creation receipts remain unchanged.

Adjusted plan: P0/P1 design selected; P2 optional script and focused tests;
P3 run exact-source unit/mock checks and a real authenticated sealed-file
download from an installed isolated controller (including source deletion
independence and revoked/foreign refusals). P4 document usage, verify
compatibility and actual CI. Source-only checks are not installed evidence.

See [operator handoff guide](../getting-started/ARTIFACT_HANDOFF.md).

## P2 implementation and P3/P4 evidence

P2 implementation is in scripts/artifact_handoff.py and
scripts/test_artifact_handoff.py. The first focused exact-source check used
ab20f231da68fd5c12783c55f3487b5a4cd2da12 in the independent retained PR247
first-use lab (Python 3.12.3). Original 6178c2026ac0a73baf150d1a3a0d7be8
ran all seven new tests successfully but the existing client regression
had one missing transferred dependency (mcp_lab.py). After adding the
missing existing client modules, original
a3bf5ad513a33716d935b777ce168d66 exited zero: 27/27 tests passed (seven
new, twenty existing). Subsequent review adds bounded page count, exact
temporary inode cleanup, a wire-level synthetic loopback test and guide
navigation; rebind focused test evidence to the updated source.

Installed P3: read-only inventory original ca44c4afe25288b037ff387262d7b306
confirmed Python and active controller/native services in that isolated
lab. The attempted actual installed end-to-end dispatch was rejected by a
client platform safety check before an Operation ID was returned; exact
trigger and server ingress are unknown. No installed copy, credential
issuance/revocation, source deletion or remote cleanup success is claimed.
Do not retry that rejected dispatch through an alternate path. Existing
source-only and synthetic HTTP evidence cannot establish installed
acceptance. A separately authorized operator may exercise the documented
ordinary user workflow in a disposable lab. Preserve unrelated and
retained resources.

P4: no controller, schema, catalog, installer or service changes; source
checkout dependency and lack of automatic installation are deliberate.
No release or merge approval implied. Required exact-head hosted quality
and actual installed P3 remain open.


## Second track — native operator-authorized delivery (owner decision, 2026-12-08)

Keep the Python implementation and its acceptance evidence as Track A. Do
not merge yet. The owner requests a second native implementation and a
controlled functional comparison. The motivation is data minimization,
fewer client dependencies, and verifiable transfer semantics, not avoidance
of client safety enforcement. The earlier bundled agent dispatch refusal
has no established cause; see #255 comment 7512665150. No claim that a
native feature will change platform admission. Never replay, disguise or
reroute a refused request to get a different safety outcome.

Track B design is not yet selected. The permanent product boundary forbids
MCP-granted Host file authority and implicit parent/child credentials.
Investigate native operator-local export and an independently authorized
recipient-side transfer interface before proposing any scope exception.
An arbitrary Host destination supplied by a remote Actor is not an
acceptable default. A local operator must control the destination and
authorize exact artifact identity, size and digest; no credential exposure,
automatic execution, installation, arbitrary file access or inherited
cross-Layer authority. If a new remote-facing contract is necessary,
document the exact authority change and obtain explicit owner review
before implementation. Do not silently broaden existing management tokens.

### Rolling second-track plan

- P5 — source and boundary investigation: inventory existing Artifact
  readers, file transfer, local CLI, authentication, ownership, storage
  and Operation contracts; compare a native local export, authorized
  recipient pull and no-change alternatives. Distinguish data transport
  from management intent and local operator approval. Select the smallest
  useful compatible design, or identify the genuine boundary blocker.
- P6 — contract and threat model: exact identity and destination authority,
  bounded file kinds/size, safe filesystem publication, no-clobber,
  interruption/revocation behavior, audit and truthful receipts. Keep
  data and credentials out of model-visible transcripts where unnecessary,
  without concealing material actions or altering safety enforcement.
  Review any proposed product-boundary exception separately.
- P7 — implementation and focused regression tests: reuse existing
  authenticated Artifact access and native primitives; retain Track A
  unchanged. No new privileges or general-purpose host administration.
  Test denied destinations, identity mismatch, missing/unsealed object,
  resource bounds, interruption, concurrent publication and authorization.
- P8 — independent installed acceptance and A/B comparison: use synthetic
  regular and empty files in separately authorized disposable fixtures;
  compare integrity, permissions, no-overwrite, source deletion
  independence, elapsed time, RPC count, bytes exposed to each client,
  operator effort, resource cleanup and auditability. Include a larger
  file within existing limits if practical. Use the same reviewed input
  and equivalent authority, document differing environments and paths.
  No real secrets needed. Platform refusal is a distinct stop/report
  outcome, not an experimental variable to optimize or a failed product
  assertion to circumvent. Do not retry previously refused calls.
- P9 — final review: compare engineering value, maintenance burden and
  security guarantees, decide supported roles of both implementations,
  update operator docs and compatibility evidence, sync with v1 and run
  required checks. Merge only after owner-approved scope and acceptance.

Reassess the remaining phases after each investigation or implementation
checkpoint; repair earlier assumptions when evidence requires it. Reuse
the exact Track A proof where inputs remain unchanged; measure new claims
separately. Keep #255 diagnostic work and #256 metadata work independent.
No native implementation or comparison result is claimed at this planning
checkpoint.
