---
name: verification
description: Select bounded source or native verification and report exact evidence.
---

# Verification and CI recovery

Use current code and actual CI configuration. Run applicable format and focused regressions, then any required broader acceptance. A source check cannot establish installed-native behavior. Do not weaken tests or bypass protection.

## Consolidated CI observation (BDH-L012 candidate refinement)
Check the exact repository, PR, head and expected workflow once; distinguish missing, pending, skipped, failed and successful checks. Poll only with a finite budget and new evidence.

## Bounded Operation observation (candidate)
Use the original receipt and bounded reads. A timeout is not cancellation or failure proof; do not retry uncertain mutations.

## Batch boundary
Verify the actual changed scope. Use the normal Git workflow available to the Agent. Batch related changes when useful, but preserve material work promptly; do not delay a needed checkpoint or force a particular publication mechanism just to reduce CI. Direct Git object publication should verify the actual base and object identity. Existing source and CI checks remain applicable.

## Staged source batch (candidate)
Optional helper: `python3 dev/staged_batch.py --help`. Local verification and optional text delivery are separate results. If a requested frame is unavailable, ordinary JSON export is returned when representable; if the exporter cannot represent the changes, use normal Git delivery. Exit 3 means local checks passed but the requested delivery did not complete as specified. Read the exact-tree verification record; do not rerun valid checks just to change delivery format. Exit 3 is not publication or product acceptance.

### Manifest-only delivery

If exact-tree checks already exist or the Agent is using ordinary Git, do
not repeat them merely to enumerate changed objects. Use
`python3 dev/staged_batch.py --parent EXACT_PARENT --tree EXACT_TREE --manifest-only`
(or add `--committed-head EXACT_HEAD` for a clean linear committed range).
This returns only changed regular-file paths, modes and blob IDs, with
`verification=NOT_PERFORMED`. Compare the remote base and resulting tree
using normal authorized Git delivery; the manifest is neither source bytes
nor a verification or publication receipt. Unsupported entries use the
ordinary reviewed Git route. Do not use any delivery mode to retry a
platform-denied action. Existing evidence must match the exact tree.

For clean-runner checks that depend on installation absence, inspect the
actual test prerequisites. An installed test lab may correctly refuse a
clean-install case; preserve that result and rerun the affected checks in a
suitable clean environment rather than weakening the assertion. Existing
functional proof remains valid within its observed scope.

## Go failure navigation (candidate)
Optional helper: `python3 dev/go_failure_index.py --help`. Inspect the first relevant failure and rerun the smallest appropriate regression after a fix.

### Committed local batch (candidate)
Verify a clean exact range if using the helper. Do not claim unrun or unobserved checks as PASS.
