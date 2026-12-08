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


### P5 — architecture investigation and selection (2026-12-08)

Source reviewed at 007d20892e0d4c53665683f8f856f51a1c5b7a0a.
Track A implementation and installed evidence remain unchanged.
This is a source/design result, not a new native implementation.

**Existing data plane and gaps**

- [Artifact MCP handler](../../internal/control/artifact_tools.go):
  authenticated Project-scoped list/detail/read; read is bounded at
  128 KiB of raw bytes per call and serializes base64 in the MCP response.
  A final token check is performed by
  [privateReadReply](../../internal/control/private_read.go).
  Export from an owned regular guest file is an existing durable mutation,
  limited to 128 MiB. No recipient Host destination is admitted.
- [Artifact ledger](../../internal/state/artifact_ledger.go) reconstructs
  exact sealed metadata from original successful evidence and subsequent
  operations, with independent lifetime and resource accounting.
  [Artifact worker](../../internal/state/artifact_worker.go) checks the
  sealed state, exact stage identity and size for ReadArtifactRange;
  its artifact lock is scoped to a Store instance, not a cross-process
  lease. OpenArtifactForImport and openArtifactForFileTransfer are bound
  to existing exact DISPATCHING originals and durable resource claims.
  They are not generic export or local-operator authorization functions.
- [Existing native transfer](../../internal/control/file_transfer_tools.go)
  already delivers an exact sealed file Artifact into an owned Box via
  from_artifact and original resource claims. Same-Project Box-to-Box
  delivery needs no new API. Guest publication is exclusive but does not
  promise atomic visibility or native fsync. A Host is not an owned
  guest of its own controller; this mode cannot target the Host.
- [Private stage primitives](../../internal/state/file_transfer_stage.go)
  and [stage verification](../../internal/state/file_transfer_stage_io.go)
  pin and verify confined regular inodes and hashes. They are intended
  for controller-derived private stage paths; do not expose those paths
  or repurpose the import claim. The read and publication concerns must
  remain separate.
- [CLI dispatch](../../cmd/boxweave/main.go),
  [command inventory](../../cmd/boxweave/cli_contract.go) and
  [ledger opening](../../cmd/boxweave/ledger_open.go) already have
  installation/retirement/upgrade fences and explicit operator commands.
  [Store opening](../../internal/state/store.go) uses mode=rw for
  OpenExistingRecovery and performs initialization/validation; it is
  not a read-only export snapshot. A second Store does not inherit the
  live service's in-memory artifact lock. Reusing this opener and
  assuming same-process deletion serialization would be unsafe.
- [Track A](../../scripts/artifact_handoff.py) uses a local process with an
  independently authorized Bearer credential. Bytes and credentials are
  not inherently visible to a model just because the client is Python.
  The original refused bundled automated test is not evidence that the
  downloader was refused. Keep platform reports separate (#255).

**Alternatives**

| Candidate | Benefits | Limits / disposition |
| --- | --- | --- |
| A: retain Python | Already verified; no server changes, same authority as current MCP reads | Requires matching checkout/Python and paged JSON/base64; retain |
| B1: packaged Go recipient pull over existing MCP | No Python/checkout; ordinary recipient-selected local directory; no new service privilege or server API; official Go MCP SDK already a dependency | Same 128 KiB paging and authentication; not a controller-side data-plane optimization; fallback if B2 is disproportionate |
| B2: native Host-local sealed-file export | Native byte copy from existing verified private Artifact data to an explicitly authorized local recipient; removes MCP JSON/base64 from that local data path; no remote Host-write capability | Requires a narrow reviewed local command/authority contract, read-only existing-ledger view or equivalently safe service-side read, bounded lifetime/concurrency and secure publication; preferred design to review in P6 |
| New remote MCP Host destination or implicit parent-layer forwarding | More automated remote dispatch | Violates current boundary, grants a new Host consequence to a management Actor; rejected in this plan |
| New network download service or arbitrary outbound push | Potential streaming performance | Additional transport, endpoint, authentication, destination and network policy surface; not justified for first delivery candidate; defer |
| Existing same-layer from_artifact | Native server-side byte transfer and durable original | Already supported for owned guest destination; not a Host export and not an A/B substitute |

**P5 decision:** keep A intact and advance B2 as the preferred **local
operator-authorized** native design, not an MCP-accessible Host file
operation. A local operator selects the intended installed controller and
the recipient directory and explicitly reviews exact Artifact ID, kind,
size and SHA-256. The product must never acquire additional authority
on behalf of a remote Actor. The destination must be confined to the
authorized local recipient's own private directory, with no arbitrary
privileged writes or change to the private Store's permissions. No
cross-Layer credential inheritance, auto-dispatch, auto-execution,
automatic cleanup, installation, or root/sudo passthrough. Retain
sealed source independence and file-kind 0..128 MiB for the comparison.
No new public MCP method, listener, storage schema, or remote approval
shortcut is proposed.

This design is conditional on P6 proving a safe local authorization and
data access contract. The permanent scope currently enumerates limited
local CLI functions. Document the exact proposed narrow local-only
addition and get explicit owner review before changing that scope.
Do not silently widen the CLI, duplicate a controller writer, open a
new ledger, disable a maintenance fence, assume an interprocess lock,
or ask for root just to make delivery possible. If P6 cannot prove the
direct-copy boundary without additional privileged paths or a parallel
storage subsystem, choose B1 (native packaged recipient client) and
state the narrower benefit; do not implement B2 regardless of cost.

**Refined P6–P9 gates**

- P6: establish the local invocation principal, exact installed identity
  and destination owner; prove no general Host file authority. Select
  the read-only view/concurrency contract, maintenance/retirement
  interaction, post-copy metadata and inode observations, cancellation,
  final publication/receipt and no-clobber semantics. Resolve service
  user vs recipient ownership without widening permissions. Distinguish
  local copy proof from durable server Operation, and define truthful
  behavior if publication occurred but completion is uncertain. Obtain
  required owner scope review before implementing.
- P7: implement only the approved design, reusing existing file and
  digest primitives where their contracts fit. Keep Python and its tests.
  Unit and integration cases must cover wrong controller/Project/ID/hash,
  non-file/unsealed/deleted objects, empty files, concurrent removal,
  unsafe directory and competing destination, interruption and no
  change to private source or unrelated Host data.
- P8: test equivalent synthetic inputs and operator-approved recipients
  under the same independently authorized fixture. Compare correctness,
  local CPU/time, peak memory, MCP requests and encoded payload bytes,
  operator steps, resulting filesystem effects and evidence quality.
  For the existing 128 KiB page budget, 524544 bytes need five data
  reads and 38 MiB needs 304; these are calculated lower-bound page
  counts, not measured durations. Zero-byte A still checks one page.
  A true local B2 path has zero MCP data pages by design, not yet
  demonstrated. B1 would retain the page count. Do not test for or
  optimize admission against a platform refusal, or replay a refused
  call. Separate any such observation from product correctness.
- P9: decide whether the actual native advantage justifies the extra
  supported interface, update docs and compatibility tests, preserve
  Track A and the original P0–P4 evidence, integrate current v1 and
  satisfy all relevant checks.

P5 complete: source inspection, architecture trade-off and conditional
selection. P6 remains open; no product code, permissions, installed
state or platform configuration changed. No new runtime test claimed.


### P6 — proposed native local export contract and security review (2026-12-08)

Reviewed exact source 8849d7328a7bab5376e33c2a61cd3e858fa90a59.
The following is a design contract awaiting the narrow owner scope review
required by P5. It is not an authorization to perform an export, an
implementation, or a new permission granted to an MCP Actor.

**Decision.** Retain B2 as the native candidate, with one deliberately
limited recipient: the existing local controller service account acting
under an independently authorized local operator invocation. Use a
synchronous Go CLI command in the existing binary (proposed name
artifact-export-local). It exports one reviewed sealed regular-file
Artifact to a dedicated, existing private delivery directory owned by
that same account. An ordinary operator who needs a copy as their own
UID, or a recipient on another host, continues to use Track A. No
automatic ownership conversion, sudo/setuid helper, server-side arbitrary
destination, new service, token grant, new public endpoint, or parent
controller authority. A separate locally authorized file move is not part
of the product contract. Do not add a privileged path just to eliminate
this limitation.

#### Local authority and identity

- The local OS principal is the already-authorized dedicated nonroot
  service identity, not an MCP principal. Refuse root execution and a
  mismatched effective UID, foreign installation, unverified runtime
  identity, or absent/mismatched installation metadata. Establish the
  exact installed Project and ledger/binary lineage through the existing
  local installation identity checks; no arbitrary ledger override in
  the production command. A source-only fixture may inject the
  dependencies in tests, not via a production privilege override.
- Exact reviewed Project, 32-character lowercase hex Artifact ID,
  decimal size (0..128 MiB), 64-character lowercase hex SHA-256 and
  locally selected existing destination directory are required. File
  kind is fixed; no archive handling. Explicit local approval of these
  values is required. Project alone is not global host identity.
  No remote session, work_ref, user-supplied review label, or chat
  instruction is local OS authority. Do not issue or collect credentials.
- Output authority is the invocation UID only. Require a dedicated
  owner-only real directory outside controller state, install,
  credential, system/service configuration and other managed paths.
  Never create/chown directories, write to the Artifact Store, or
  broaden permissions. Refuse unsafe ancestors, aliases, protected
  directory overlap, and unsupported filesystem publication semantics.
  A dedicated delivery directory is not a remotely writable inbox.
  Final name is the exact Artifact ID plus .bin; source path and labels
  cannot select filenames. P7 must prove directory identity and boundary
  checks, including protected path aliases and mount/rename hazards;
  fail closed if the required observation cannot be made. No general
  Host write primitive or parent-owned resources are exposed.

#### Read-only data access and concurrency

P5 identified a writable Store opener as unsuitable. P6 found an
existing stronger building block:
[network_audit_read_only.go](../../internal/state/network_audit_read_only.go)
pins the existing directory/DB identity with O_PATH, uses SQLite
mode=ro and query_only, validates the exact schema, verifies connection
reopens and drops idle physical connections. It does not initialize a
ledger. However, the existing network-audit Store deliberately has
auditReadOnly=true and no Artifact stage access; artifact_worker.go's
openArtifactDirectory refuses it. Do not unset that guard, reuse a root
network-audit privilege, or hand a general-purpose Store/DB interface
to the export command.

Factor only the applicable protected read-only DB identity/connector
primitives into a narrow Artifact metadata reader (or equivalent
unexported composition), keeping the existing audit contract and
regressions intact. Reuse readArtifact with an existing read-only
transaction for a coherent short-lived metadata observation, never
duplicate its SQL/ledger reconstruction. Derive the stage location
only from the verified installed ledger, then use the existing
private-directory and regular-inode checks and bounded hash/read
primitives. No caller-selected source path, SQL, direct stage access,
schema migration, recovery, WAL initialization by a writable opener,
or new durable resource claim. A read-only SQLite connection may still
require native WAL/SHM coordination; it is not an immutable disk
snapshot. Do not force immutable=1 or copy an active ledger as a
workaround. If read-only opening, schema validation or WAL coordination
fails, refuse.

Use fresh short metadata transactions before copy and before
publication. Require exact Project/ID/kind/size/hash, verified byte
count, sealed state and expected device/inode. For file-kind exports,
refuse any Final pending/uncertain deletion and pending range, even
if the state field remains SEALED. The source confirms readArtifact
can report SEALED and Final simultaneously for an admitted delete.
Open only the exact existing private regular inode read-only and pin
the descriptor while reading. Recheck its type, identity, size and
stage directory/entry identity; do not rely on a Store-local mutex
across processes. Read exact bytes in bounded chunks and require EOF
at the reviewed size, compare the whole SHA-256, then verify the staged
recipient copy independently. Empty file still requires actual inode
and zero-byte hash validation. No source mutation.

The existing [forward command gate](../../internal/install/forward_upgrade_gate.go)
holds a shared lifetime lock and enforces the activation fence. Use
the normal command and applicable maintenance, drain, retirement and
purge checks, including a fresh prepublication check. Do not create a
second controller writer, acquire a bypass or assume that these
checks serialize all Artifact deletes or all maintenance effects.
If deletion/replacement/fence/identity change is observed before
publication, refuse and clean only our stage. A deletion after the
last authorized observation may race publication; the contract is a
verified copy from the previously observed sealed object, not an
atomic remote claim, a source retention promise, or guaranteed
revocation of already-read bytes. Do not hold a long SQLite read
transaction across filesystem I/O. If stronger guarantees prove
necessary, stop and re-evaluate rather than silently add global
locks, a new service or a durable write.

#### Publication, bounds and receipt

- Run in the invoking process with a bounded copy deadline and signal
  cancellation. Proposed 120-second default with bounded explicit
  upper limit to be confirmed in P7; check between chunks and before
  publish. No claim that a blocked kernel I/O can be interrupted.
  Bounded working memory; no archive extraction, execution, import,
  install or network transfer.
- Use a private same-directory exclusive temporary regular file,
  0600 with no execute bit; pin directory and staged inode. Reject
  existing destination including links and special objects. Hash
  while copying, fsync, re-read exact size/hash from the same file.
  Use an atomic no-replace filesystem publication primitive, sync
  directory, and confirm published inode and path. No fallback to
  overwrite or cross-device copy. Concurrent competing publication
  must preserve the first file. Treat the same UID and trusted
  operator/ancestors as the trust boundary, not hostile same-UID
  isolation. No file may be advertised as verified solely from the
  source hash or from a successful write call.
- On failure before publish remove only the exact stage still owned
  by the attempt; never delete an unexpected replacement, unrelated
  file, or source Artifact. A crash may leave a private partial.
  After publication, failure to prove completion is a distinct
  unconfirmed outcome, not a rollback or a safe automatic retry.
- JSON success receipt: VERIFIED_COPY, reviewed Project, Artifact ID,
  exact size and SHA-256, local path and local-native delivery method.
  Include a bounded observation timestamp and installed identity if
  supportable; do not include content, tokens, raw ledger details or
  stage paths. No synthetic Operation ID: this is a local copy
  receipt, not a controller mutation, new durable journal, proof of
  provenance, or installation approval. No auto-retry or auto-cleanup.

#### P7 design work and acceptance gates

| Area | Required positive and negative proof |
| --- | --- |
| Local identity | Matching existing installation/nonroot UID; refuse root, foreign/missing/mismatched identity and unsafe destination without effects |
| Metadata and bytes | Ordinary, empty and multi-page-sized synthetic payloads; wrong ID/Project/hash/size, missing/unsealed/archive, tampered/replaced inode, pending/UNKNOWN/delete and malformed ledger refused |
| Read-only data path | Existing pinned read-only connector behavior, exact schema, active WAL and connection reopen; no DML, no fresh DB, no new state/credential files; original audit guard stays intact |
| Publication | 0600, exact independent readback, existing file/symlink/special, protected directory and alias, concurrent winner, interrupted copy, short read, ENOSPC, pre/postpublication failures and exact cleanup |
| Lifecycle | Source Box deletion independence, concurrent Artifact deletion before final observation refused, honest last-observation race, upgrade/drain/retirement fence, no change to source or unrelated Host files |
| Compatibility | Existing MCP catalog unchanged, CLI inventory/help/parser/fences aligned, no new privileges or schema; Track A regression and applicable installed tests |

P7 first implements/test-proves the narrow local reader and publisher,
then CLI integration; review the actual authority and filesystem
semantics before accepting it. If a safe dedicated-UID local export
cannot be implemented without a privilege helper or broad new
infrastructure, stop B2 and return to the existing-MCP Go recipient
alternative. Do not claim zero MCP calls until B2 exists and is
tested. P8 compares A and B using the same synthetic bytes and
equivalent authorized recipients, records any UID/credential
differences rather than pretending they are identical, and measures
engineering behavior, not platform admission rates. A platform refusal
is not a benchmark to optimize. Keep #255 incident reporting separate.

**Scope decision requested for P7:** extend the enumerated host-local
CLI scope by one narrowly typed, nonroot, operator-authorized export
of a reviewed sealed file to an existing private directory owned by
that invocation identity. No public MCP/Host file authority or
privilege expansion. Record explicit owner approval before updating
the product boundary or implementing the command. P6 design complete;
implementation remains gated on that decision. No source/runtime
changes, privilege changes, live data access or new runtime proof in
this phase.

### P7 — implementation checkpoint (2026-12-08)

The owner's instruction to start and complete P7 following the explicit
P6 scope-review request authorizes the narrowly described local CLI
addition only. Retain both tracks. Refine the local candidate further:
one existing, independently administrator-provisioned private delivery
directory at /var/lib/boxweave-delivery, not an arbitrary path or
service-managed inbox. Refuse root, require the matching installed
nonroot UID and manifest, use normal local command gates and a fixed
120-second copy context. No installer provisioning, privilege helper,
new RPC, listener, credential or state schema. A copy in this directory
is operator-owned data outside the managed retirement inventory.

Source implementation in internal/state/artifact_local_export.go reuses
the protected metadata connection through a narrow private composition,
leaves the audit guard unchanged, reads coherent short metadata
transactions and a pinned sealed regular inode, refuses pending deletes,
checks exact SHA-256 and independent local readback, and uses Linux
renameat2 NOREPLACE on a pinned directory. Fail closed on unsupported
openat2/renameat2 or unsafe destination. The command only selects the
fixed installed identity. The Python client is unchanged.

Focused tests cover synthetic ordinary/empty files, exact review
mismatches, absent ledger, tampering, pending delete, cancellation,
unsafe/symlink destinations, competing target and renamed directory.
Manifest and parser negatives are also supplied. They require real
execution before claiming PASS. Remaining explicit fault proof includes
postpublication failure, ENOSPC, replaced source/stage and actual
installed fences/UID checks. No claim of completed P7 acceptance or
new installed evidence until checks run.

P7 source review: separate bounded copy and publication helpers to verify
short reads, digest mismatch, injected disk-full write and unconfirmed
publication. Extend synthetic fixtures for missing/non-file/unsealed and
pending/UNKNOWN/removed Artifact state, exact inode replacement and
read-only connection reopen, including a negative write assertion and
preserved audit guard. These tests do not establish actual disk exhaustion
or installed lifecycle behavior. Keep the normal no-fresh-ledger
command rule defensively aligned. The copy context starts in the CLI;
installation identity is checked before access and before publication.
