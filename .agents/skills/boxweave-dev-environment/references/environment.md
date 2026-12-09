# Development environment and recovery

Read for workspace selection, prerequisite failures or nested development. The [developer guide](../../../../docs/development/README.md), [nesting contract](../../../../docs/design/NESTING.md) and [installer guide](../../../../docs/getting-started/MANUAL_INSTALL.md) own current product instructions.

Prefer a suitable existing owned Box (BoxWeave-on-BoxWeave); create an isolated checkout/worktree rather than replace retained work. Confirm controller layer, exact Box UUID, guest readiness, path, HEAD, dirty state and actual tools. The inner controller's host is relative to that controller; no inherited outer-host authority. Local Git, VM, CI or remote-only GitHub review are valid when simpler.

Match prerequisites to the assertion. Git/Python may suffice; Go, CGO, installed services, clean hosts, storage and networking are separate requirements. Optional `python3 dev/bwdev --json doctor` with relevant --require flags is advisory. Obtain the real Git/base ref for exact comparisons. A populated fixture is not clean-install proof; preserve it and choose a separate authorized fixture when needed.

For upgrades follow actual installed help and current installer plan/apply/recovery route. Verify installed state and preserve original receipts; source compilation is not installed proof.

Provenance: L001/L002/L006, [H5 delivery](../../../../docs/history/development/PR188_H5_DELIVERY.md), [P0 research](../../../../docs/development/BDH_P0_RESEARCH.md). Historical environment assumptions are not current compatibility allowlists.

## Practical preflight and reuse

A native Running Box may have no current guest-ready proof. Read the exact Box once and use the first authorized small Exec to verify the actual checkout and relevant tool versions. A successful guest exit and consumed output are separate from the durable Operation state. Reuse that result rather than repeating doctor, status and inventory calls. Preserve existing worktrees; use a new isolated path when a different revision or clean fixture is needed. Prefer ordinary Git fetch and exact checkout in an existing suitable repo, not repeated clone of the same history. Never silently replace dirty or unrelated retained work.

Tool presence is not enough: `python3 dev/bwdev --json doctor --require go-compatible` checks the local compiler minimum against go.mod without downloading a toolchain. Verify CGO/compiler and native prerequisites when relevant. A missing Make or convenience command permits an equivalent direct check preserving the oracle; do not rebuild the environment or rerun completed effects solely for a missing wrapper. This cannot replace a required compiler, native service or product assertion. See [build and install](build-install.md) and the [P3 source-only and transfer witness](../../../../docs/development/BDH_P3_BOX_DEVELOPMENT.md).

When an installed lab assertion depends on creating a Box but not on image download, prefer a verified existing local image in the exact target Project. If image acquisition is implicated in a failure, inspect the original and use the installed Incus help to distinguish source `--project` from destination `--target-project` on image copy; verify the target alias/fingerprint before using it. A cache in another Project is not target availability. In #249, an official catalog copy into the intended Project followed by a local alias made the isolated fixture usable; the earlier failed Create was separately recovered. Do not enable a daemon listener or repeat an uncertain Create to work around a missing image. Preserve on-demand image acquisition as a separate assertion when it is the feature being tested.
