# PR #333 experimental asset handoff

This archive keeps PR #333 installed-acceptance work reproducible and auditable.
It is not a product branch.

## Standing rules

1. Keep one independent branch, `experiment/pr333-acceptance-assets`. Commit the current valuable assets first, then add later work on the same branch. Do not create a new branch for each increment.
2. Save experimental scripts, helper tools, investigation documents, environment setup scripts, acceptance records, success and failure cases, intermediate experiments, and important raw evidence. Keep ordinary lab data, IPs, Box IDs and Operation IDs. Do not commit credentials, private keys or other real secrets.
3. Maintain [INDEX.md](INDEX.md) in English: purpose, how to run, related acceptance item, product commit SHA, result, known issues and next suggestion.
4. After a finished phase, an important experiment, a key finding, or a handoff, update this branch and put the latest asset-branch commit SHA and file paths in the #333 phase report.
5. Prefer complete preservation and reproducibility over cleanup or refactoring. Codex decides which assets belong in the product repository.
6. Do not let asset filing block development or acceptance. Do not merge this branch into PR #333 or `v1`.

## First archive contents

- `scripts/`: 336 lab helpers originally kept untracked as `scripts/pr333_*`
- `reports/`: acceptance reports and investigation notes
- `evidence/`: exported inventories and leftover A7 cold-boot capture files
- `tmp-snapshots/`: unique leftover helpers or logs not already present in `scripts/`
- `MANIFEST.sha256`: SHA-256 of archived files at first commit

Product HEAD at first archive: `d1f5cb76c3268ced87fc08b10eb4992e11df0924`.
