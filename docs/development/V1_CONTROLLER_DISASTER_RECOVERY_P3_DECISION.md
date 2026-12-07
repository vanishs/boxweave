# P3 — controller state protection and disaster recovery

Status: **state protection defect fixed and source-level focused acceptance passed; full disaster restoration deferred**. PR #247. Investigated from P2 head `36e6bc23bd2d759551aec4dabc931a485fe78596`; candidate `d679cc248a5f011b543aa8560dbe8bd389ff1ea8` plus verified gofmt. No installed Stable acceptance, production backup or restore, native mutation, new MCP tool, CLI command, or schema change.

## P3.1 — State inventory and consistency boundaries

| Evidence family | Current source/location | Recovery significance |
| --- | --- | --- |
| Controller ledger | /var/lib/boxweave/ledger.sqlite, SQLite WAL and SHM; [store](../../internal/state/store.go) | Operation intent, exact key/Actor binding, ownership, claims, retired identities, address/Peer history, credential/grant/refresh state. A structurally valid historical DB is not current authorization. |
| Runtime coordination | ledger.sqlite.serve.lock; [serve lock](../../cmd/boxweave/serve_lock.go); /run/lock/boxweave-forward-v1.lock | Process exclusion is inode/boot-relative; never unlink a live lock or replay its contents as proof of quiescence. |
| External bytes | ledger.sqlite.artifact-stage, .file-stage, .exec-archive; [artifact worker](../../internal/state/artifact_worker.go), [transfer stage](../../internal/state/file_transfer_stage.go) | File bytes and durable inode/staging evidence must match each retained original; neither a DB nor a guest root copy includes these. Exec archives retain bounded historical output, not live operation authority. |
| Installation identity | /var/lib/boxweave/install-manifest.json; installed binary, unit and effective drop-ins; [installer](../../internal/install/local.go) | Exact service account, Project, socket, build and effective service contract. Manifest alone is not a Root or native witness. |
| Root policy and original evidence | /var/lib/boxweave-scoped-peer-v2; [fresh journal](../../internal/install/network_peer_fresh_journal.go), [boot policy](../../internal/install/network_peer_scoped_boot_policy.go), [lifecycle journals](../../internal/install/network_peer_scoped_lifecycle_journal.go) | Initial installation preimage, protected intent/effect/settlement chain, current generation and boot Guard reconstruction. Independently verified; missing or stale generation cannot authorize a new effect. |
| Lifecycle fences and originals | /var/lib/boxweave-forward-upgrade-v1.json and candidate; scoped drain, offline-retirement, retirement and purge fences; [upgrade gate](../../internal/install/forward_upgrade_gate.go), [drain](../../internal/install/scoped_drain_fence.go), [retirement](../../internal/install/network_peer_scoped_retirement.go) | A partially completed install, upgrade, drain or retirement is its own original. Never substitute a new transaction, restore older fence state or infer completion from a snapshot. |
| Native and external systems | exact confined Incus Project, daemon database, native storage pools, independent Volumes/guest roots/images, ACL/network/Forward state; external endpoint config and credentials if used | Native storage is separate from controller SQLite; same names and Project membership do not establish ownership. Kernel state is a separate live observation; native backups and guest data do not recover the controller's authority. |

The existing Doctor uses a bounded, locked private diagnostic copy (DB and WAL, private reconstructed SHM; [source](../../internal/state/diagnostic_snapshot.go)), not a persistent recovery backup. The existing reviewed offline retirement archive verifies exact original bytes and effects and is retirement evidence, not a restore format. Retain those boundaries.

## P3.2 — Actual failure and rollback witnesses

In the reused P0/P1 disposable development Box `65392b3c-165f-4db8-accc-4b74a342bc22`, Go source-level tests used private temporary files and synthetic credentials only.

- `TestP3HistoricalLedgerIsNotRecoveryAuthority`: a cold, valid Schema 8 historical fixture opens under the real Store validator. A later original is recorded and the synthetic credential revoked in the current DB. The historical fixture lacks that original and still validates the older credential. This demonstrates missing temporal authority, not a remotely exploitable authentication defect or permission to restore a backup.
- `TestP3MissingAndDamagedLedgerRefusal`: missing existing-only database is refused without creating a file; damaged data is refused and byte-identical afterward. Existing `TestPR177D1SnapshotRefusals` also passed missing, unsafe, corrupt and bounded diagnostic cases.
- Source finding: ordinary CLI formerly unconditionally used create-capable state.Open after its lifecycle checks. First activation legitimately relies on status preflight to initialize the database; normal queries, revocations and installed serve should not silently initialize new ownership state after loss. Prior Doctor already avoids this. Do not change Store.Open's intentional development/fixture semantics globally.
- These witnesses do not establish complete external state consistency, current Root journal availability, restored native authority, physical-host loss behavior, or remote deployment reproduction.

## P3.3 — Bounded implementation

The normal installed canonical ledger path is existing-only for serve and ordinary credential commands; an already activated manifest cannot authorize status to create a missing database. Serve rejects known missing fixed-path state before creating a serve lock and still uses an existing-only Store open after acquiring the lock. Credential inventory, revocation, unused-client removal and OAuth disable/status use existing-only access even with an explicit alternate DB. A missing ledger gives CONTROLLER_LEDGER_MISSING with guidance to preserve state and use Doctor/reviewed recovery. No existing ledger is reset or replaced.

Preserve the original first-activation status preflight: only a matching pending Scoped fresh manifest (restart required, not service-active, no retirement fields) and absence of retained lock, WAL/SHM/rollback journal and file/Artifact/Exec staging evidence allow missing fixed-path initialization. An explicit alternate development DB retains historical status/token-create/OAuth setup/serve initialization semantics where applicable. This is a bounded compatibility exception, not a proof that an entirely lost staged installation is fresh. Complete loss of all evidence or a stale matching manifest remains an operator recovery problem; no authorization is derived from the exception. It does not turn status into a strictly read-only command. Use Doctor for diagnostic observation. No new externally supplied initialization flag, restore action, or bypass of upgrade/retirement/Guard checks.

The exact fixed-path installed startup and fresh activation must be exercised by existing installed acceptance at P5/P6; fixture tests establish the policy and real Store opening behavior, not systemd/native integration.

## P3.4 — Verification and original receipts

| Original | Observed outcome |
| --- | --- |
| `2a3ddfa07b6a9df46efedfc0010b88ad` at `6a6d7069241c46a32c26031ebf6a5b4db5c7cf20` | Initial test fixture omitted mandatory RequestID; state historical test refused invalid admission, exit 1. Existing missing/corrupt refusal, CLI and policy tests passed. Corrected test rather than relaxing admission. |
| `e2bbfbb2642aa1c2fb86e42bb30ff253` at `bdac97b3abe67905d1afd308d9cbcfbf7433ecd8` + gofmt | State tests (including OAuth, exact original/Actor and revocation regression) passed 8.943s; CLI tests 1.455s. Guest exit 0. |
| `16b152f7fb19280532079f4f06fb022a` at `d679cc248a5f011b543aa8560dbe8bd389ff1ea8` + gofmt | Historical snapshot witness, missing/damaged ledger, existing diagnostic refusals and admission/revocation passed (state 0.232s); credential commands and actual private fixture installed-path policy including pending-stage status and residual lock refusal passed (CLI 0.106s); exact pending fresh manifest predicate passed (install 0.015s). Guest exit 0. Only test formatting changed in worktree, committed from whole verified file read. |

No full-suite PASS claimed. The previous P1 full-suite snapshot-bound incident remains recorded with its separate successful isolated reruns. No new mandatory CI task; run normal final candidate installed/source checks.

## P3.5 — Disaster restoration decision and operator guidance

A future coherent recovery design must define a host-local consistency point that captures all evidence families and external storage under matching supported native conditions. It must exclude all service/Root/native writers or independently prove their common snapshot, bind immutable installation/Project/host identity, protect secrets and bytes, validate all components and retained originals, and establish independent non-rollback evidence for post-backup authorization, network generation, and operation history. A digest only protects bytes, not freshness or authorization. Lost external witnesses or UNKNOWN effects must block restoration rather than synthesize ownership, retry native effects or resurrect revoked credentials. Cross-host migration requires a separate scope and proof.

Defer a new backup/restore command or automatic reconstruction. The project currently has no general controller disaster restoration protocol. The useful product delivery is the narrow missing-ledger protection and [operator guidance](../process/DOCTOR_RECOVER.md#controller-state-loss-or-disaster-recovery). Do not prescribe a copy of live SQLite, reset, restore of an older ledger, or reinstallation over existing resources.

P4 may proceed: measure only remaining credible long-lived cost; do not duplicate #216 or P1 work or design retention that erases security/operation history. P5 must explicitly test fresh staged activation and ordinary restart/missing-ledger refusal in an authorized disposable installed candidate, with original receipts; include P1 credential workflows. P6 retains normal CI, exact-candidate review and separate owner authorization for merge/publication. No BDH change.
