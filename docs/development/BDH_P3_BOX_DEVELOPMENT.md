# BDH P3 — Box-first development and native transfer witness

Status: P3 implementation and local verification complete; hosted integration and independent Agent trials pending. Incoming source ec00d063cdb6c1388d167c9e4076bcb6f12a3b3d; baseline v1 e17381e4b21fde0116210bcb7b6bd02aa575de82. Reused owned L0 research Box d5a72ae4-7654-426b-a4de-edb5728ce788 (pr216-p0-research); actual controller reported v1.0.0-rc.21, commit 32bb92b5460313d53e1288cf03b59c53355af745. Connector discovery exposes native transfer copy/begin/chunk/commit/abort/from_artifact, batch file apply, bounded digest and batch operation observation. Only the tested subset is claimed as witnessed. No product, CI policy, AGENTS or BOOTSTRAP changes.

## Matched payload and actual outcomes

Fresh fixture /tmp/bdh-pr244-p3-bzmwdsq6 in the existing Box, separate from retained source checkout /tmp/bdh-pr244-p1-zdx4e0r4/repo. Exact tracked source docs/development/BDH_P0_ASSET_BASELINE.json, Git blob 99b64cb17036d43449b390c25d556eeb3ff789f6, mode 100644, 79,657 bytes, SHA256 4ffff9555f1359aeba648e267cab7158dd29fd959867a69948909ec415209f1a. Same bytes for every route; different fresh paths; no existing workspace overwritten. Source fixture is public repository data.

| Route | Observed result | BoxWeave calls in bounded route |
| --- | --- | ---: |
| Reused checkout fetch + exact Git export | 0.503 s sync, 0.003 s exclusive export; exact bytes and mode 0644 | 3 (Exec, original state, both streams) |
| Native upload, negotiated 32,768-byte range | 3 chunks (32,768/32,768/14,121), controlled pause after first range, full digest and stage released | 15 |
| Native upload, negotiated 79,657-byte range | one chunk, full digest and stage released | 9 |
| Native same-Box copy | exact full digest, one new destination | 3 (copy, original state, digest) |

Native count includes admission, each original state, prefix observations, final stage and destination digest. For copy the digest was observed after the exact replay; replay and collision controls are excluded from the positive-route count. Git's count includes preparation/export; common readiness read, GitHub source fetches (2 three-chunk, 1 one-chunk), caller preparation, extra independent guest mode checks and controls excluded. Three-range upload was 5 mutations + 5 original observations + 3 prefix reads + final original + digest; one-range 3+3+1+1+1. 40% fewer observed native MCP calls on this one payload; not total Agent, elapsed-time, token or cost improvement. Git begins from a warm repo; native copy begins from a local source file. These are route-specific comparisons, not interchangeable cold-start trials. No blind or independent model trial. No old planner executed: two prior independent REOPENs, current native capabilities and lack of an unmet need justify retaining it without normal invocation, not a numeric comparison against it.

## Original evidence

- Git preparation/export: 629c160f01972f3a409dcf59ff066b78, guest exit 0, both streams consumed, SHA verified.
- Three-range begin 55fe59b75d8679de3230c24851fc76b6; chunks 3694cf84b7fb5694d4f0e012b10e7fbb, 112b72f6a751804501a09b8fecc2debb, 0f013cc7d5e2494cdc044d328dac4c64; commit 23fbbb358df85e46f83e51af2b871d64. Each original SUCCEEDED, prefix 0/32768/65536/79657; original COMMITTED/STAGE_RELEASED. Digest tracking 2d3b6f1d244686980f91aa95247b6104, complete, consistent_snapshot=false.
- One-range begin 03d6f957ddc84ec67687c35de97d4139; chunk 1580c08c9ba8b407009fb935951109b6; commit 63baf84c4550d2bc4793cdf00feecc2f. Each original SUCCEEDED, full prefix, original COMMITTED/STAGE_RELEASED. Complete digest tracking 633cb24ddf1654abe109ed8a67251b48, consistent_snapshot=false.
- Copy 7aeddfb72c1c79b1e315f4e9d2b9ffef SUCCEEDED; exact repeat returned duplicate=true and same original. New-key collision 28b9848725b44b1e986646a8d312cdfe FAILED, SFTP_EXCLUSIVE_TARGET_EXISTS. Post-refusal full digest tracking e4be161ffb8cd643e2c1ff6d4f1ab98b unchanged. No attempt to bypass refusal.
- Independent guest read/mode and prerequisite check d7c8fd8de0775b545ea6e589a0aa6bb9, guest exit zero, streams consumed: Git and three-range native bytes equal, both mode 0644. Git executable scripts/n2_installed_lifecycle.sh exact blob 2ba36da626da264023344598532c5e01e783bed1 mode 0755. Make probe exit127; doctor required go/base exit0 but native capability UNKNOWN; Go presence alone insufficient (installed 1.22.2, go.mod 1.26.10). No Make/Incus/boxweave binary, Box nesting false, so source checks only; no build/install or current stable/native acceptance claim.

All mutations stayed inside the exact owned lab fixture. No controller upgrade or outer host changes. Paused transfer was a controlled inter-call resume, not a process crash or lost acknowledgement. Complete digest coverage is not a consistent snapshot; independent guest read of stable isolated fixture supplies byte equality, not a concurrency guarantee. Fixture retained for further source/mode evidence, not a durable runtime dependency.

## Design disposition

Keep concise box-development entry; add task-specific route selection and concrete original-receipt workflow, actual capability checks and build/install recovery reference. Prioritize Git/native copy and larger supported chunks, not old per-call journal. Use direct tool contracts; no new product or BDH runtime/transfer wrapper. Preserve legacy planner and tests without default recommendation. Support BoxWeave-on-BoxWeave by reuse of real owned lab, not compulsory nesting or rebuilding. Use current version/authority and relevant independent evidence. Current authenticated stable or nested acceptance remains separate; do not upgrade this research Box merely to manufacture P3 proof.

Next P4: use actual CI read/attempt and nonempty evidence; count relevant calls with setup and negative controls separately. P5: reuse original receipts for actual continuation; avoid duplicate ledger. P6: surface current native transfer route and compact result without reviving old default planner. P7/P8: use actual 3-vs-1 range evidence and prerequisite gap as bounded feedback, not a mandatory record. P9: retain original bytes and recheck links/callers. P10: matched independent client/Agent trials remain needed; no broad efficiency claim.

## Final acceptance

Exact tested commit c18d04e3a3a822149a5e6f0f6e5ed4386772922d. Original L0 Operation 72f6949b86afa689ebaf8d0383693fea: terminal guest exit zero, both streams read to end; each subprocess exited zero. Independent guest byte and mode equality verified for all four files (Git, three-range, one-range, copy), all 79,657 bytes, same SHA256 and 0644. All 340 baseline retained blobs matched; protected guidance/product/CI and legacy transfer planner unchanged.

| Check | Result | Wall seconds |
| --- | --- | ---: |
| Matched four-file byte/mode verification | PASS | not separately measured |
| Original asset retention | 340/340 PASS | not separately measured |
| Skill links and protected diff | PASS | not separately measured |
| Full BDH regression | 169/169 PASS | 39.242 |
| Deterministic Eval | 24/24 PASS | 1.027 |
| Doc audit tests | 5/5 PASS | 0.227 |
| Format | PASS (2063 files) | 2.299 |
| Focused doc audit | 5 documents, zero findings | 0.168 |

Hosted checks were pending/in progress on the tested implementation revision (quality, distribution scope, native build and S25); final head requires applicable CI. The earlier historical P0–P2 evidence remains retained. No new production code, transfer wrapper, external dependency, native build or installed upgrade is required for these source/skill changes. P3 completed for the feasible source and transfer scope; no current stable/native or independent Agent performance claim.
