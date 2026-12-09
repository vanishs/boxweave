# Reviewed historical UNKNOWN and controller retirement

Status: P0–P3 implemented and regression-tested; P4 closed for development with partial installed acceptance and two outstanding integrated witnesses. Owner authorized P5 CI submission. Release is separate.

## P0 — Observed problem and scope

On the installed v1.2.0 GPU candidate, a configuration Update original from PR #249 remained UNKNOWN (POSTCONDITION_UNVERIFIED). Its native receipt was unavailable during the previous reviewed containment recovery. The separate recovery succeeded with UPDATE_CLAIM_RELEASED and EXPIRED_CONTAINED_UPDATE_CLAIM_RELEASE_NO_OUTCOME. The original remained UNKNOWN with REVIEWED_RELEASED protection. Maintenance reported retirement_scope=UNPROVEN; normal retirement refused DRAIN_OPERATION_UNKNOWN, DRAIN_UNSETTLED_ORIGINALS and ORIGINAL_UNKNOWN.

A verified forward upgrade from 1.2.0-0.gpu.10 to released v1.2.0 (b03327fe8e699ea3ef221b6d797b4ae695ff1ac2) subsequently completed with 27 owned Boxes, zero pending originals and identical before/after native structure/runtime/boot digests. Authenticated MCP operation_get reported CLAIM_RELEASED_OUTCOME_UNKNOWN and READ_EVIDENCE. operation_recover inspect returned NOT_REQUIRED / ORIGINAL_ALREADY_REVIEWED_RELEASED / NOT_CHECKED. A separate Exec stdout GC hold was successfully released using the existing reviewed MCP flow; it is not the same problem.

The released uninstall source still distinguishes normal drain from the narrow offline EXACT_OWNED_POWER_ORIGINAL lane. The released recovery guide explicitly says destructive retirement and purge are unchanged by the contained Update release. Related historical work: #249, #188, #191, #211, #213, #255. This follow-up addresses retirement compatibility, not GPU behavior or a general UNKNOWN unlock.

## Desired semantics

Separate historical outcome truth, current claim protection, and independently verified retirement eligibility. Preserve UNKNOWN, original idempotency receipt, native ID and prior recovery evidence. Only sufficient evidence of original outcome permits changing UNKNOWN to SUCCEEDED or FAILED under existing rules. A reviewed retirement decision must not claim that the original Update succeeded or failed.

Investigate whether the exact existing reviewed containment receipt and fresh retirement evidence suffice, or a distinct auditable retirement disposition is needed. No blanket ignore-UNKNOWN switch, force-unlock, database editing, native replay, adoption, implicit erase, or permission expansion. If exact containment, ownership, dependencies or native inactivity cannot be proved, retain existing refusal. Prefer the existing reviewed retirement workflow and shared evidence evaluators over new tools or redundant approvals.

## Ordered development

- [x] P0: trace current v1 Go recovery/ledger/maintenance/drain logic and Python uninstall capture, plan, apply/resume and purge. Map all consumers of UNKNOWN vs reviewed release, review #249 and #255 evidence, identify supported exact operation class and durable compatibility requirements.
- [x] P1: define and test a narrow retirement eligibility contract for already-reviewed contained configuration Updates; verify original identity, recovery linkage and integrity, released claims, current owned resource identity, native inactivity and relevant dependency/poststate evidence. Review subsequent legitimate Box activity, identity reuse, deleted targets, interrupted retirement and stale reviews. If proof is unavailable, report the precise blocker; do not relax it. Keep historical outcome and existing authorization unchanged.
- [x] P2: implement shared typed evidence and diagnostics, then integrate with existing normal retirement and only applicable offline/resume paths. Preserve exact review binding, fences, native business operations, audit, private archives and independent purge checks. Evaluate MCP operation_get/operation_recover navigation and CLI Doctor output; reuse existing interfaces and expose clear historical-versus-current status. No new MCP mode unless investigation demonstrates necessity and scope is reviewed.
- [x] P3: add focused Go and Python regressions for verified released Update, still-protected/unsupported UNKNOWN, absent or forged recovery linkage, foreign or reused identity, active native operation, stale evidence and interrupted continuation. Confirm no replay, no historical falsification, no regression to Create/GC/power-original recovery, forward upgrade or purge. Check released-schema compatibility and generated contracts if applicable.
- [ ] P4: build a candidate and reproduce in an isolated authorized lab using actual installed Scoped lifecycle; demonstrate prior refusal, exact reviewed recovery, normal subsequent use, reviewed retirement and archived original evidence. Verify resume, independent purge eligibility where applicable, and negative paths. Do not retire the owner's live controller or use its existing 27 Boxes as destructive acceptance fixtures.
- [ ] P5: final review, relevant CI and installed acceptance evidence; update operations/maintenance guidance and report residual cases. Release is separate.

## Acceptance boundary

A successfully reviewed, independently proven retirement-eligible historical Update must not indefinitely prevent a legitimate complete retirement solely because its outcome is UNKNOWN. An unresolved or unproved original remains protected. Any successful retirement keeps the original outcome and its linked review in the retained archive, and purge remains separately reviewed. A planning document alone does not establish implementation or installed acceptance.

References: [Operations](../design/OPERATIONS.md), [Doctor/Recover](../process/DOCTOR_RECOVER.md), [UNKNOWN recovery](../process/UNKNOWN_MANUAL_RECOVERY.md), [Manual installation](../getting-started/MANUAL_INSTALL.md).


## Local execution checkpoint (2026-12-09)

P0–P2: traced Go recovery, maintenance observation, Root drain admission/worker and final cold retirement, plus Python plan/apply/resume SQL checks. Reused the contained Update release predicate and added exact review/receipt/owner/intent/claim binding. Only REVIEWED_CONTAINED_UPDATE_HISTORY is eligible; the original UNKNOWN is unchanged. Final retirement verifies the later exact Delete lineage and includes the history proof in the witness. No public MCP change, no schema migration, no new recovery approval or generic unlock.

Implementation commit: 8cca8a040697416143da4051d573d07949c216cd (tree 5ff9db2adb4544da3d7484ab3eb4f07d3aa02268), local branch only.

P3: targeted Go history tests (15 cases), Python drain tests (15), Python uninstall tests (81), and full Go packages internal/state, internal/control, internal/install, cmd/boxweave passed. Source diff check passed. Original outer Exec receipts: 0371371086311fe9e236e8124ff21816 and 9e7b30df79687818efd01c8fa7ded67f. These are local tests, not hosted CI. The existing 24-original Python diagnostic cap fails closed if exceeded; large reviewed histories beyond that bound are not qualified by this candidate.

P4 partial:
- Built candidate 1.2.1-0.pr266.1 from the implementation commit, schema 8, SHA-256 19e3718f50e25b6e17dea8b2ffb902671a248cc0145a87c3341a99f03116dc4a. Build outer Exec 0eea4b380fb000fcc3cedd5f9938b4e6.
- On the real retained PR249 lab ledger, private read-only Go diagnostic snapshot recognized original 2e7c9c06774381f42f39653bf0e340e9 as REVIEWED_CONTAINED_UPDATE_HISTORY, original UNKNOWN and REVIEWED_RELEASED, proof fc928c1a656e7b561668bb6e20b38dd6127ccb72e0de84a97ec437f91c807cff. Separate unreviewed Create b96b2ce73f696ae8d41d10a91344f47d remains UNKNOWN/RETAINED/UNPROVEN. The new Python drain SQL projection removes only the reviewed Update blocker and retains the Create and DRAIN_UNSETTLED_ORIGINALS. Both observations had guest exit zero (c9f13d55d0d6070119cba6828b919424, 1f6b0d058e2a3f9499274796242a0949); the installed incident was not modified.
- Copied exact candidate into independent disposable pr238-unified-fresh-lab; archive digest b416a5129c9d349be79271147f9067f2090860354bff17f93aa6b5913bf85e45 verified, binary digest matched. Upgrade plan refused before activation: UPGRADE_NATIVE_QUARANTINE_UNVERIFIED (8ed8fd76d7b9ad58f477aadaaade7cea, guest exit 1). Read-only comparison confirmed older v1.1.0-rc.1 Project restricted.devices.gpu=block vs current policy allow; remaining five capability settings matched (669d4e19db9fa4436ebb90cb8751d684). No repair or privilege change was attempted. No current-controller install/uninstall.
- Remaining P4: current-policy isolated installed fixture, native UNKNOWN/reviewed recovery and exact normal retirement/archive/resume/purge eligibility acceptance. The current uninstall contract requires trusted local terminal approval for actual retirement and separately for purge; an automation session must not answer the operator prompt. Do not remove the unrelated retained Create or alter Project policy merely to make the acceptance pass. No P4 completion or CI claim.

Local source: /root/pr266-work in pr249-gpu-upgrade-lab. Candidate: /root/pr266-candidate (also exact transfer in pr238-unified-fresh-lab). P5 and all GitHub source uploads/CI remain held for explicit instruction.


## Owner-requested noninteractive local retirement (P2/P3 extension)

Explicit --approve-local on existing Scoped full/resume and offline
full/resume actions requires an explicit Project and the exact host,
original review and current action-specific snapshot SHA-256 values.
The pre-existing terminal entry, read-only plan and snapshot check remain.
The shared approval boundary feeds the original lock/recheck, drain,
archive and native retirement coordinator. No new MCP method, privilege,
schema, force flag, legacy apply resurrection or purge/cancellation
approval. Resume requires a fresh observation of its original receipt.

P3 local tests: first run exposed two retired Legacy apply error-contract
regressions; restored the original rejection behavior. Corrected run
396df04e1cc139c93a360b15e7c24d5a, guest exit zero: 85 uninstall and 16
drain tests PASS, including all four CLI action routes, missing or wrong
digests, wrong action, nonroot, original terminal fallback, empty/drain
locked rechecks before effects, and refusal for purge/cancellation.
git diff --check PASS. Documentation updated.

P4 still requires a current-policy isolated installed fixture and actual
normal drain/archive/resume acceptance. Noninteractive approval now has a
source-level tested entry, so a separate terminal is not inherently needed
for these actions in the new candidate. No installation or retirement
effect was performed by the noninteractive unit tests. Historical release
wrappers are unchanged. Purge remains a separate terminal-reviewed action.
No remote source upload or CI until owner P5 instruction.

## P4 installed noninteractive acceptance (2026-12-09)

Candidate 1.2.1-0.pr266.2, exact local source affec7d7c07b3fffbc1aeeffb52d13cf0e570a8d,
binary SHA-256 8fa3df25d404fb5d28e14c12cb7cd8d7ac3ad875873a034aa869059592fff465.
Built and copied to the previously retired disposable pr261-p4-native-delivery-lab;
no pre-existing active Controller or Boxes, existing retirement archives retained.
Fresh plan and explicit apply passed (outer Exec dea5d280f26b74305ac1df68546fe747
and 3cba2e297895faeb19f779f1e7d8e8e9).
Installed MCP smoke PASS, temporary credential revoked
(bcec24e93387c9f8d6170f13e41085d3).
Created exact stopped synthetic Box 66f3f448-fda8-49ae-96f6-30d0dff3352a,
Create 7001a8a22fc57efb91da10809ef9f3eb and Update
445e1dd1b76b60ca48fa2db2cedf1b10 SUCCEEDED, native CPU 2 verified.
Temporary fixture credential revoked (5a9fce0aaa57066acd2556767bb4a0d6).
Reviewed normal drain plan ready with exact one-Box stop/delete scope
(214a9c00352a764535cde50bf7ca103b).
Wrong snapshot digest refused LIFECYCLE_REVIEW_CHANGED; Controller active,
fixture still present, entire repeated plan identical
(44a3208a1de4fc876b53e86863a8e0a5).
Exact explicit noninteractive full retirement returned COMPLETE
(e3e95872056fc76f79d0e94eda43ca01); Incus remains active, active Controller
binary/state and native test Box absent. Archive:
 /var/lib/boxweave-retired/retired-j8dmfsf5 on that lab.
Read-only archived SQLite private copy proved original Create/Update plus
Stop e59bb4cbb2e1c41a0de63a2261ce98f2 and Delete
7f1b0bd0f845d34edd3e8de07d4560d7 all SUCCEEDED.
Completed resume-plan and exact noninteractive resume returned COMPLETE;
separate purge plan ready, 74 files and 15 directories, no purge applied
(36454b2a51c7ecc3e29c9dcf5a20ffb4 and 47af999717724ed4880366d075065963).
First archive assertion used wrong basename; corrected to state-ledger.sqlite,
no modification to archived originals.

Remaining combined native UNKNOWN acceptance: the real retained PR249
lab still has reviewed-released Update 2e7c9c06774381f42f39653bf0e340e9
and unrelated protected Create b96b2ce73f696ae8d41d10a91344f47d.
Read-only independent discard preview on old build refused
DISCARD_CREATE_INTENT_OR_RESERVATION_UNVERIFIED
(888171de86bf4d9ad457675bb4c0261e, 1c73b3660948ed9653033ac4e4577dd1,
fa01301502b1d922c03ac2416095ee5b).
Preserve this lab and original receipts; no forced cleanup.
Existing hosted-only native Update fault tests require their real runner;
do not counterfeit runner identity. A separate isolated fixture with a
verified reviewed-released Update and no unrelated blocker is needed for
end-to-end retirement and archived UNKNOWN proof. Actual interrupted resume
remains distinct from already-completed resume. P4 partial; no P5 or CI.

## P4 isolated real UNKNOWN reproduction (2026-12-09)

Read-only discovery across 14 additional nested development labs and three
connected MCP Controllers found no additional suitable released Update-only
controller. Reused retired disposable pr261-p4-native-delivery-lab.
A separate explicitly labeled fault candidate 1.2.1-0.pr266.1.fault
was built from local 64d66bc444b0b27a97a0fbd9cf9fd5d82c5fc759 with a
test-only Go overlay on native UpdateBox. The overlay only substitutes a
different harmless Description for the exact stopped pr266-unknown-fixture
with the designated requested description. No changes to native authority,
verification, ledger or recovery semantics. Tracked source unchanged.
Overlay source SHA-256 2307f6a3028c1d6f9c4f6a75ad50399e85ca86662ea5d0f00d9029c93516088d;
fault binary SHA-256 ae7d5e541c512a1e6ac09dcdbe2e14f57780d00bdee1e7427ef928d212fd9487.
Build 89dc61d2eb9e2d4a74b48e8d7ee1e9be, fresh plan
1b2a7d077330fca0ecab1bd56c68ab4e and install
bcd38d845bfe71f925b452979fad6c1f succeeded.

Real MCP Create 164284936e35b7779c8510bb9f6714c7 succeeded, exact Box
25e0e9eb-faee-4bdb-8580-687f4bc1e2bc. Original Update
5d743744363381d99c62044a4603b241 recorded real native Operation
bcec9922-110d-474d-8b4f-45decde18e2c and terminal
UNKNOWN/POSTCONDITION_UNVERIFIED. Native readback confirmed stopped,
GPU-free, mismatching harmless description. Same key returned original.
Temporary test credential revoked (08620dff813a0b35cc8d3d31b58609c3).
Before release, exact retirement plan rejected DRAIN_OPERATION_UNKNOWN,
DRAIN_UNSETTLED_ORIGINALS and ORIGINAL_UNKNOWN. Independent native query
returned Operation not found (fd33200230b8b18434d1afa2db932f31).
Root-local recovery plan c67e6f487b36aafcf34930283fc4651a returned
REVIEW_READY, LOCAL_RELEASE_CONTAINED_UPDATE_NO_REPLAY, original UNKNOWN,
one retained claim, exact expired native receipt/idle/stopped pinned Box
witness, apply_available=true. Plan is time-limited and not approval.
Exact reviewed apply tool call was explicitly blocked by OpenAI safety
check, no recovery receipt available; do not retry around the refusal.
Subsequent read-only maintenance observation 6970ba94cc1b72bc4c187cfcc45173e1
confirmed one owned Box and original UNKNOWN/RETAINED/UNPROVEN, services
active. Fixture intentionally retained. No production modification.

Next: authorized local operator review of the retained original through
the documented product recovery procedure if appropriate; fresh plan
required. After independent verified release, use the unmodified
candidate for the combined retirement/archived UNKNOWN acceptance.
Interrupted resume acceptance also remains outstanding; completed resume
and all earlier noninteractive installed results remain valid.
P4 remains partial, P5 and CI not run. No fault overlay in product commit.


## P5 pre-submission review (2026-12-09)

The owner authorized closing P4 development and submitting P5 CI with
the remaining installed acceptance limitations explicitly retained.
The disposable pr261-p4-native-delivery-lab was stopped and deleted
at owner request. Outer Stop b18303237b41a81d2edf2bac8adbb935 and Delete
0d3bb451acad745e9f5fcee9059894ff succeeded; independent lookup reported
BOX_NOT_FOUND_OR_NOT_OWNED. Its unreleased synthetic UNKNOWN and local
archives were removed with the disposable lab, not settled by Recover.
The separate development checkout, verified bundle and documented
receipts remain. No live controller retirement was attempted.

P4 outstanding: exact installed retirement with an already reviewed
released UNKNOWN and verification of its archived original/review pair;
actual interrupted retirement resume. Earlier normal retirement,
completed resume, purge eligibility, real reviewed history classification
and negative unreviewed UNKNOWN evidence remain valid. No claim of full
integrated acceptance; these two witnesses remain open.

P5 local final source review and diff check completed. Reconnected
L0 after endpoint replacement; verified intact clean source at 6528584c,
remote PR branch at 7a22fb3f. Format check PASS (2198 tracked files),
16 scoped drain and 85 uninstall tests PASS, exact Exec
b8afcb75da238fdde4e22e95f09bf3d2, guest exit zero. Earlier Go package
regression evidence retained; product source unchanged in final
documentation checkpoint. Hosted CI pending at submission.
