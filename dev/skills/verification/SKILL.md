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
Verify the actual changed scope; do not reuse stale results for a different revision. Where practical, include related code, tests and evidence documentation in one coherent publication batch rather than publishing each file and repeatedly triggering PR CI. Preserve intermediate local work; an interruption or material new result can justify a separate publication. Use a tested exact tree, validate full 40-character lowercase hexadecimal Git object IDs programmatically (do not manually transcribe them), confirm returned tree/commit and changed scope against the expected base, and perform one normal fast-forward ref update. On malformed responses, conflict or uncertain writes, inspect actual remote state before deciding what remains. Never force-push or skip required checks.

## Staged source batch (candidate)
Optional helper: `python3 dev/staged_batch.py --help`. Inspect the current command and select the actual intended paths. When requesting framed export, the helper now validates the selected frame shape before local checks. Choose a frame size compatible with the actual output-page interface, or use bounded ordinary export when a row does not fit. A delivery-format problem is not a failed product regression; retain and reuse valid evidence for the exact unchanged tree.

## Go failure navigation (candidate)
Optional helper: `python3 dev/go_failure_index.py --help`. Inspect the first relevant failure and rerun the smallest appropriate regression after a fix.

### Committed local batch (candidate)
Verify a clean exact range if using the helper. Do not claim unrun or unobserved checks as PASS.
