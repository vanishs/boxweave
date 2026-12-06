# Test selection and evidence correctness

Read [quality gates](../../../../docs/process/QUALITY_GATES.md) and [acceptance](../../../../docs/verification/ACCEPTANCE.md) for applicable requirements.

- Choose the smallest informative check, then applicable integration checks. A passing command with zero tests is not a passing regression. Existing nonempty runner: `python3 dev/harness/check_runner.py 'test_bwdev*.py'`. For Go filters confirm the intended tests actually ran.
- Bind each result to source/environment and actual exit. Dirty-source success is useful development evidence, not a clean candidate result. Inspect committed, staged and unstaged changes separately; a worktree revert can conceal a staged edit. Verify exact tree, blob bytes and executable mode on delivery.
- Reuse evidence only at its proven scope and under current policy. Source, hosted, installed-native, physical/external and release proofs are distinct; pending, skipped, missing, stale or failed required results are not PASS.
- Use existing Make targets and optional bwdev verify plan/registered checks. A local evidence record with an exit and digest is not a remote/native acceptance oracle.
- Use the existing Go failure index to locate actual failing test names/packages when useful; inspect raw errors. The staged batch helper is useful only if ordinary Git delivery is unsuitable and exact clean source can be verified. Export failure does not retroactively fail prior local checks. Do not automatically invoke either candidate.

L002/L003/L010/L011/L013/L015, H5 and existing regressions support these distinctions. Historical export/log byte reductions are scoped measurements, not end-to-end savings. Historical test conversion or retirement evidence is not authorization to remove current assertions.
