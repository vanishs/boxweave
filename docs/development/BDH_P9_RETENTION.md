# BDH P9 — retention, dormant isolation and compatibility

Status: P9 implementation and repository-local audit complete; independent client/Agent trials and hosted integration pending. Incoming head 92be781ad574e18a3f791a49560f6fdf43d9838c, v1 baseline e17381e4b21fde0116210bcb7b6bd02aa575de82, exact tested implementation c99a2a6d3e148696cbb0670218c5b8b1a65ec4d6.

## Full original retention, not only a census

The original inventory and current [disposition map](BDH_P2_ASSET_DISPOSITION.json) have the same 340 original path/blob pairs. Each retained path resolves to the exact blob and all designated destinations exist. 328 blobs remain at original paths and 12 exact originals are archived. Independently compare the complete v1 and tested Git trees, including mode and blob: every original path still exists, exactly 12 original entries changed, and every changed original has a byte- and mode-identical retained copy. There is no deleted original v1 path. No change in root/nested critical guidance, product source, product/CI policy, original five skills, original learning records, retired transfer planner, or retired learning/evolution/episode/work implementations. This is a complete tree retention check against the named v1, not recertification of all historical claims.

| Original modified path | Exact retained original |
| --- | --- |
| dev/INDEX.md | dev/legacy/p2/INDEX.md.original.txt |
| dev/README.md | dev/legacy/p2/README.md.original.txt |
| dev/harness/cli.py | dev/legacy/p1/cli.py |
| dev/harness/context.py | dev/legacy/p1/context.py |
| dev/harness/verification.py | dev/legacy/p1/verification.py |
| dev/harness/checkpoint.py | dev/legacy/p5/checkpoint.py |
| dev/harness/environment.py | dev/legacy/p6/environment.py |
| docs/development/CI_DEVELOPER_TOOLS.md | dev/legacy/p4/CI_DEVELOPER_TOOLS.md.original.txt |
| docs/INDEX.md | dev/legacy/p9/docs-INDEX.md.original.txt |
| dev/templates/CHECKPOINT.md | dev/legacy/p9/CHECKPOINT.md.original.txt |
| dev/doc_audit.py | dev/legacy/p9/doc_audit.py |
| scripts/test_doc_audit.py | dev/legacy/p9/test_doc_audit.py |

Four previously retained intermediate implementation blobs independently matched their documented source revisions: P4 verification (50975e7653534dc807ab20adf6acc823109048a4), P6 context (c3681d820eb5d28e726a5dca06523eeb89a51f2a), P7 CLI (d9f94957b8784113cb86965cd48e49e23b6c7215), P8 scope (619a431e0ca3a7dc4cf313a5a795dd4b25457367). Intermediate source snapshots are not counted twice as original v1 entries. The preservation requirement is not a demand to archive every intermediate edit.

## Observed isolation and necessary P9 corrections

Original probe Operation e23709423c5e4f59b5db4c93a9a39f7b in the retained L0 Box reached guest exit zero; both streams consumed. Fresh Python process module observations of ordinary context (English CI, Chinese transfer, handoff), doctor, verify plan, exact optimization lookup and strict context --all do not import learning, episodes, evolution, feedback, work, workflow or signals. Context and verify plan import records and checkpoint for shared JSON validation; these are not retired executions. Do not remove useful shared code just to reduce a module count. Explicit eval intentionally imports older behavior fixtures; explicit legacy CLI routes remain registered. Help registration alone is not execution. P9 tests catch SystemExit in help probes and observe actual loaded modules. The context probe instruments skill_header: four canonical headers are read, none of the five original skill bodies. This verifies the repository helper, not every external native scanner.

Found and corrected active navigation drift:
- docs/INDEX.md linked ordinary resume to the old dev/skills entry; redirect to canonical .agents. The checkpoint template also linked obsolete early-checkpoint instructions; redirect to current continuity guidance.
- dev/README.md expanded old transfer/journal procedures in the ordinary toolbox. Keep the old headings and exact pinned original procedure plus local preserved original snapshot; prefer current native/Git route. Historical batch links explicitly labeled compatibility, current evidence guidance first. Toolbox bytes 20440 to 16041, 21.5% smaller; not a token or end-to-end improvement claim.
- Go failure index and staged batch candidates were normally ranked for matching queries despite explicit-use disposition. Mark both Explicit in the registry; original code/tests and full-registry access remain. Transfer planner and P7 signal stay Explicit. Historical skills/evidence remain excluded from normal recommendation. Current verification reference describes actual use.
- doc_audit classified only two original skills as historical. Classify all five retained originals and dev/legacy/ as historical for ordinary audit/duplicate corpus. Explicit selection or include-history still checks historical links; a current explicit anchor link may read its historical target for validation, not activation. Retain original doc-audit implementation and regression file, add one new scope regression without removing any original tests.

The earlier CI release efficiency plan retains historical phase references; do not rewrite dated evidence as current instructions. Existing dev/skills alias rows and original learning inbox links retain historical identity. No product/CI behavior change, no new helper, scanner, mandatory audit or workflow. The previous baseline archive map already covered all eight changed originals; P9 adds four exact original copies. No baseline hash rewritten to hide drift.

## Executed final validation

Reused owned L0 research Box d5a72ae4-7654-426b-a4de-edb5728ce788, isolated checkout /tmp/bdh-pr244-p1-zdx4e0r4/repo. Original Operation ea8ccb1d29e055fc124686fbb047083c on c99a2a6d3e148696cbb0670218c5b8b1a65ec4d6: terminal guest exit zero and both streams consumed. All required individual tests and independent assertions passed. Historical audit intentionally returns exit 1, not a failure of the new regression suite.

| Check | Result |
| --- | --- |
| All baseline assets and destinations | 340/340 |
| Complete v1 tree changed-original retention | 12/12, no original path deleted |
| Intermediate archived source snapshots | 4/4 |
| New isolation/navigation regression | 5/5 PASS, 0.947 s |
| Full BDH regression | 212/212 PASS, 42.110 s |
| Deterministic Eval | 24/24 PASS |
| Doc-audit unit tests | 6/6 PASS |
| Focused current navigation audit | 21 documents, zero findings |
| Full default current-document audit | 102 documents, zero findings, 0.292 s |
| Format | PASS, 2094 tracked files |
| Whole-PR whitespace | PASS |
| Explicit old learning audit | REVIEW_REQUIRED, expected exit 1, 53544 stdout bytes |

The explicit old audit preserves the historical drift rather than rewriting evidence or claiming promotion; it is not executed by default. Legacy command help and full behavior regressions remain available. New isolation fixtures exercise ordinary context including all registered assets, help, doctor and verify plan; read-only header instrumentation and negative candidate ranking; canonical links; explicit old help; actual historical-document audit scope. Existing full suite includes the original 159 tests, old transfer and structured feedback/episode/task behavior. No independent authenticated client activation, model routing, or end-to-end utility signoff. Hosted observation for the tested implementation head returned 30 of 39 checks, {"pending":30}; this is not final-head acceptance. The report and plan follow the exact tested code.

Next P10: independent held-out paraphrases, actual client availability and matched useful outcomes; preserve limitations and negative evidence. P11: exact final source/CI, applicable native acceptance and final integration. Reopen affected phases for concrete defects, not arbitrary redesign or blanket new checks.
