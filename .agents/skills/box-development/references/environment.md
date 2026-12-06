# Development environment and recovery

Read for workspace selection, prerequisite failures or nested development. The [developer guide](../../../../docs/development/README.md), [nesting contract](../../../../docs/design/NESTING.md) and [installer guide](../../../../docs/getting-started/MANUAL_INSTALL.md) own current product instructions.

Prefer a suitable existing owned Box (BoxWeave-on-BoxWeave); create an isolated checkout/worktree rather than replace retained work. Confirm controller layer, exact Box UUID, guest readiness, path, HEAD, dirty state and actual tools. The inner controller's host is relative to that controller; no inherited outer-host authority. Local Git, VM, CI or remote-only GitHub review are valid when simpler.

Match prerequisites to the assertion. Git/Python may suffice; Go, CGO, installed services, clean hosts, storage and networking are separate requirements. Optional `python3 dev/bwdev --json doctor` with relevant --require flags is advisory, not a gate. Missing Git/base ref: obtain the real dependency or choose an equivalent relevant check. Missing optional utility: use a supported equivalent preserving the oracle; P0 reused the checkout and used Python timing after exit 127. A populated fixture is not clean-install proof; preserve it and choose a separate authorized fixture when needed.

For upgrades follow actual installed help and current installer plan/apply/recovery route. Verify installed state and preserve original receipts; source compilation is not installed proof.

Provenance: L001/L002/L006, [H5 delivery](../../../../docs/history/development/PR188_H5_DELIVERY.md), [P0 research](../../../../docs/development/BDH_P0_RESEARCH.md). Historical environment assumptions are not current compatibility allowlists.

## Practical preflight and reuse

A native Running Box may have no current guest-ready proof. Read the exact Box once and use the first authorized small Exec to verify the actual checkout and relevant tool versions. A successful guest exit and consumed output are separate from the durable Operation state. Reuse that result rather than repeating doctor, status and inventory calls. Preserve existing worktrees; use a new isolated path when a different revision or clean fixture is needed. Prefer ordinary Git fetch and exact checkout in an existing suitable repo, not repeated clone of the same history. Never silently replace dirty or unrelated retained work.

Tool presence is not enough: use optional `python3 dev/bwdev --json doctor --require go-compatible` to check the local compiler minimum against go.mod without downloading a toolchain, and check CGO/compiler and actual installed prerequisites only when relevant. A missing Make executable does not block equivalent direct Python checks; an older Go or absent Incus does block unsupported current-build/native claims. Use the current [build and install reference](build-install.md) to select the next useful action. See the [P3 witness](../../../../docs/development/BDH_P3_BOX_DEVELOPMENT.md) for the observed source-only Box and measured transfer paths.

If an optional convenience command is missing (for example Make with exit 127), check the exact underlying prerequisite and reuse the existing checkout for an equivalent direct Python/source check where supported. Do not install dependencies, recreate a Box or rerun a completed effect solely because a wrapper is absent. This does not replace an unavailable required compiler, native service or product assertion.
