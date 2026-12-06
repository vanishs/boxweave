# Development environment and recovery

Read for workspace selection, prerequisite failures or nested development. The [developer guide](../../../../docs/development/README.md), [nesting contract](../../../../docs/design/NESTING.md) and [installer guide](../../../../docs/getting-started/MANUAL_INSTALL.md) own current product instructions.

Prefer a suitable existing owned Box (BoxWeave-on-BoxWeave); create an isolated checkout/worktree rather than replace retained work. Confirm controller layer, exact Box UUID, guest readiness, path, HEAD, dirty state and actual tools. The inner controller's host is relative to that controller; no inherited outer-host authority. Local Git, VM, CI or remote-only GitHub review are valid when simpler.

Match prerequisites to the assertion. Git/Python may suffice; Go, CGO, installed services, clean hosts, storage and networking are separate requirements. Optional `python3 dev/bwdev --json doctor` with relevant --require flags is advisory, not a gate. Missing Git/base ref: obtain the real dependency or choose an equivalent relevant check. Missing optional utility: use a supported equivalent preserving the oracle; P0 reused the checkout and used Python timing after exit 127. A populated fixture is not clean-install proof; preserve it and choose a separate authorized fixture when needed.

For upgrades follow actual installed help and current installer plan/apply/recovery route. Verify installed state and preserve original receipts; source compilation is not installed proof.

Provenance: L001/L002/L006, [H5 delivery](../../../../docs/history/development/PR188_H5_DELIVERY.md), [P0 research](../../../../docs/development/BDH_P0_RESEARCH.md). Historical environment assumptions are not current compatibility allowlists.
