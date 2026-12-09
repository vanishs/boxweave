# Test selection and evidence correctness

Read [quality gates](../../../../docs/process/QUALITY_GATES.md) and [acceptance](../../../../docs/verification/ACCEPTANCE.md) for applicable requirements.

- Match the command to its actual guest shell: `sh -lc` is not Bash. Use explicit paths rather than Bash-only brace expansion under `sh`, or select a verified available interpreter when its features are needed. A failure before test invocation is a setup failure, not a test result; correct that command and read the new original exit/output.
- Choose the smallest informative check, then applicable integration checks. A passing command with zero tests is not a passing regression. Existing nonempty runner: `python3 dev/harness/check_runner.py 'test_bwdev*.py'`. For Go filters confirm the intended tests actually ran.
- Bind each result to source/environment and actual exit. Dirty-source success is useful development evidence, not a clean candidate result. Inspect committed, staged and unstaged changes separately; a worktree revert can conceal a staged edit. Verify exact tree, blob bytes and executable mode on delivery.
- Reuse evidence only at its proven scope and under current policy. Source, hosted, installed-native, physical/external and release proofs are distinct; pending, skipped, missing, stale or failed required results are not PASS.
- Use existing Make targets and optional bwdev verify plan/registered checks. A local evidence record with an exit and digest is not a remote/native acceptance oracle.
- Use the existing Go failure index to locate actual failing test names/packages when useful; inspect raw errors. The staged batch helper is useful only if ordinary Git delivery is unsuitable and exact clean source can be verified. Export failure does not retroactively fail prior local checks. Do not automatically invoke either candidate.

For independent-client acceptance, select evidence needed for the assertion; admission or client exit alone does not prove an asynchronous outcome. Compare equivalent test conditions and investigate uncertain results at the relevant boundary. Match the product actor's native permissions, source identity and preexisting object/cache state; administrator setup is not a scoped execution witness. For identity assertions use full structured identifiers, not abbreviated CLI table columns. See [Python acceptance evidence](../../../../docs/verification/MCP_PYTHON_ACCEPTANCE.md#independent-client-evidence). For a newly adapted external CLI, verify pinned-version invocation syntax and result parsing against synthetic responses before using an actual task credential. For installed read-only interoperability, check the actual advertised names and structured controller identity, not just a zero exit code or cached catalog; when checking revocation, distinguish the client's observed result from independent server denial. Bearer acceptance is not browser OAuth acceptance. A harness parsing or invocation error is not evidence of a controller failure.

When changing observable CLI or runtime semantics, trace affected consumers beyond direct tests: installer wrappers, shared CI setup, acceptance witnesses, archive decoders, format labels, historical artifacts and structured metadata. Test new defaults, old supported callers and negative cases; explicitly establish prerequisites when removing an implicit side effect. Distinguish absent, explicit empty and configured values from effective behavior. Preserve frozen released policy preimages independently of evolving fresh-install fixtures; bind each upgrade/retirement witness to its actual policy stage. An unchanged schema or tool count does not prove compatibility. See [#247 shared setup correction](https://github.com/vanishs/boxweave/pull/247#issuecomment-7481504490) and [#267 compression checkpoint](https://github.com/vanishs/boxweave/pull/267#issuecomment-7557346853) (candidate evidence, not released defaults).

Include exact-object and field/type comparisons even for additive output changes. Exercise the real affected command through its consumer; for build-info use [candidate build and SQLite smoke](../../../../scripts/ci_candidate_build.py) and its fixture. [#261](https://github.com/vanishs/boxweave/pull/261) passed unit suites but failed the shared exact-object check across distribution/native jobs. Update producer and consumer together without weakening identity checks.

L002/L003/L010/L011/L013/L015, H5 and existing regressions support these distinctions. Historical export/log byte reductions are scoped measurements, not end-to-end savings. Historical test conversion or retirement evidence is not authorization to remove current assertions.

## Fast local iteration and whole-PR delivery

A format scanner is not the same as Git's introduced-whitespace check. Use the actual local merge base of the requested PR/base (verify it against the authoritative base) and check all relevant layers:

```sh
git diff --check BASE_COMMIT HEAD
git diff --cached --check
git diff --check
```

Review new untracked files separately; these commands do not inspect them. Do not guess a base or label a dirty checkout a clean candidate. A historical #244 quality failure was a newly introduced blank line at EOF even though format and YAML had passed. The current full PR, not just the last docs commit, is the classifier input.

For connector-only Go edits, format the complete intended bytes of every changed Go file (including tests) with `gofmt`, preferably from the pinned toolchain. Inspect errors and `gofmt -d` output; exit zero alone does not prove a match. Verify committed bytes against the formatted files. An older formatter is preliminary evidence; unavailable formatting stays unverified. Git whitespace, visual alignment and compilation are not gofmt proof. Batch coherent edits and retain required CI. See [#255 P0](https://github.com/vanishs/boxweave/pull/255#issuecomment-7523038505) and [P1](https://github.com/vanishs/boxweave/pull/255#issuecomment-7526089215) format-only failures.

If an exact comparison exits 128 (for example, a missing revision), check `git cat-file -e "${BASE_SHA}^{commit}"`, the corresponding head object, and `git rev-parse --is-shallow-repository`. Even when both objects exist, shallow history may conceal the true merge base. In an authorized shallow checkout, fetch the known source/base refs and deepen the relevant history only as needed; recheck the original SHAs, merge base and ancestry before retrying the same comparison. Keep HEAD and local edits intact. Do not substitute HEAD~1, the latest moving base, or an empty diff for missing evidence. If the exact history cannot be obtained, report the comparison as unverified; independent checks may still run.

Optional `python3 dev/bwdev --json verify plan` now exposes advisory direct whitespace commands and focused existing CI fixture choices for changed helper/test/workflow inputs. A documentation filename containing recovery is not by itself an installed recovery test change. Inspect available checks and run only relevant ones; `verify run CHECK FRESH_EVIDENCE_DIR` remains source-only with original exit/digest and nonempty discovery. Direct commands are equally valid.

For broader scope use the existing exact-source `python3 scripts/ci_source_evidence.py plan --base BASE_SHA --head HEAD_SHA --stage pr`; its output is LOCAL_PLAN_ONLY, not an authorization to reuse hosted evidence. Recipe, source and environment binding belong to the hosted adapter; do not fabricate hosted inputs. Keep required integration checks intact even when a local plan is small.

## Retained helpers: use only for a concrete gap

If ordinary Git delivery is unsuitable, the existing `python3 dev/staged_batch.py --parent PARENT --tree TREE --manifest-only` compares immutable Git objects without executing tests or changing checkout. Use the actual parent/tree and separately verify the destination. For a clean committed local candidate the existing --committed-head mode binds the exact commit; review --help before executing its explicitly selected checks. A framed export exit 3 denotes a delivery limitation, not a failed previous local check. Do not rerun a passing test merely to recover its delivery; recover the original evidence and use a supported export or ordinary Git instead.

When an already captured Go test log is too large, `python3 dev/go_failure_index.py LOG` is an optional navigation aid. Inspect the original failing test/package and actual error; missing names or zero failures in an index are not proof of a nonempty passing execution. Prefer the current CI reporter for exact job diagnosis. Neither helper is a default recommendation or a substitute for acceptance.

The existing `verify plan` also selects the registered doc-audit-fixture for actual changes to the documentation auditor or its tests. Use direct doc audit for relevant document changes; inspect findings even on exit zero. No additional required gate.

For repeated local edits on a long PR, optionally use `python3 dev/bwdev --json verify plan --since PREVIOUS_SHA` with an exact observed ancestor between the merge base and HEAD. The separate local_iteration reports the net current delta (including dirty layers) and focused local hints. The original full-PR paths, recommendations, classification and required gates remain unchanged. A starting SHA does not establish that any prior tests passed; verify prior evidence independently. Use direct commands if the small delta is already known.
