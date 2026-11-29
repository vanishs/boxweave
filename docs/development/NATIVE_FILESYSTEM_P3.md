# P3 — Agent file workflows: partial delivery (2026-11-29)

Base 8192813c1279840054b5845bb22286f231af4d77. P2 R5 PASS: six workflows on this head passed (S2 46289277624, N2 46289277625, S1 46289277553, quality 46289277637, candidate 46289277597, P1b 46289277661).

P3.1: strict list/stat/tree/batch_stat and filename/literal text/RE2 search, typed links, bounded scans, explicit incomplete coverage, legacy list compatibility. Catalog 24, Schema 7.
P3.2: mkdir and ordered exclusive batch_create, <=16 items, <=64 KiB aggregate payload and existing 4096-byte safe-intent cap; one durable original with per-item attempt/outcome, verified prefix on collision, UNKNOWN on ambiguous effects or journal failure. Active credential revalidated transactionally before each subsequent item. No overwrite/delete or rollback claim.
Existing read pages and P2 Resources unchanged. New read modes bytes/text/lines/head/tail/batch/digest not implemented: explicit tool safety block prevented source transfer. No bypass attempted. P3.2 and overall P3 remain incomplete.

## Source evidence

Focused tests and vet: 2002f7bd0b7ca460f676e305ac01ac29 exit 0. Final revocation boundary test d0bcf630886d4642f3bb7d2981775335 exit 0.
Broad race original 74cdd461f8bb9e9464c62bd909db71c1 exit 1: Native 1.152s and State 166.680s PASS; Control two stale catalog/mode assertions failed. Exact expectations corrected; replace remains denied. Control race, full vet/build, tidy-diff, module verification and diff check: d71ed8d8837790d370f10df101222bd3 exit 0 (Control 32.908s).

## Native evidence

Restricted Incus 7.7 dir witness e0b3a5f72dbfb3df442ae5ac61bedaf9 exit 0; candidate SHA256 0c0a4ee1f64f6c769b8a9c435223d1e1fe283d357ba5696022a808315eacf1bb; fixture UUID af3e6af3-8c13-4a23-8d6d-b1139d369318. [Witness source](native-filesystem-p3/witness.go.txt) SHA256 763bfc70194ced00d6b15a7e86d460d11dca0d152561d7bb30e1450b94fed369.
Verified catalog, browse/search, case/literal/regex/CRLF, incomplete bounds, invalid regex/foreign denial, ordered mkdir/batch, collision prefix, independent native byte readback, stopped/running lifecycle, long line and symlink negatives, deletion and stale UUID refusal.
Create b49abf39823b29589e12fa8e20ad3059; mkdir 3eca5caf543c23b6c41cab6cdce6a621; batch 002464947d1a0f6bb5aded16b7246a21; collision FAILED 939641a84b4a9c35968333da501cc8cb; start 75e160515040e63e3a1c055a2600d827; exec 3f073f054c0919ed4cf6e67c8a7dc0da; stop bb2ec83a5f25cbe893d7d51f66ffb236; delete 8bd258729a4b9669b43e76d47a64e7af. Previous service restored active, fixture removed.
Witness predates per-item credential hardening; final exact installed-native repeat explicitly blocked by tool safety check. Do not infer exact final native PASS; final candidate CI pending. No new workflows, no P4, merge or release.

## P3.3 — R0/R1 decision: defer editing

Historical P0 SDK counterexample: separate hash/read and overwrite/delete can destroy intervening writes. R0 lab append original a0e0301ac3fd02852a9c97e039c98f4e exited 1; independent readback 798c08d6600cdce80784fd2f5cb83181 exited 0, confirming prefix overwritten, size unchanged. Ordinary/posix rename can overwrite; hardlink no-clobber alone does not solve aliasing, stage ownership or recovery. Stopped guests and serialized controller operations do not prove exclusion of independent native writers. See [R0 lab](NATIVE_FILESYSTEM_R0_LAB.md). Agent line windows and patch deltas are useful patterns, not native CAS proof or measured Agent efficiency.

Recommended optional preview contract, subject to separate approval: one exact owned regular file, <=64 KiB bounded bytes, strict UTF-8 and byte-preserving CRLF; literal hunks with unique matches or deterministic patch rules; reject ambiguity, conflicts and oversize inputs; return observed base digest, bounded diff, proposed digest and coverage. No mutation, mutation Operation, persistent lock, snapshot or CAS guarantee. Revalidate actor, incarnation and native identity. Existing-file mutation requires separate reviewed semantics and concurrency/failure/recovery evidence. Retain UNSUPPORTED for replace/delete/append and no silent Exec fallback. Preview and new mutation modes not registered. Research disposition: deferred pending explicit decision, not implementation PASS.
