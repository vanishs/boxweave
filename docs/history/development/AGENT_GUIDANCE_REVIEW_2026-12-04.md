# Agent guidance review — 2026-12-04

This is a record of the documentation cleanup, not a new task or policy. Reviewed protected source: f45a0c30728ca175afd87c029a356112efd0b462 (#232). Related work: #224 CI/CD efficiency. This is a separate documentation PR to avoid coupling the cleanup to that implementation.

## Research and design

- [OpenAI: Rethinking skills and prompts for GPT-6 Astra](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra) (2026-09-11): remove unnecessary always-loaded context, load only relevant references, keep skill descriptions narrow, avoid excessive step-by-step procedures and explicitly distinguish safe development autonomy from real decision boundaries.
- [Anthropic: Best practices for Claude Code](https://code.claude.com/docs/en/best-practices): keep root instructions short and useful, put repeatable procedures in skills, give the agent an observable check, distinguish guidance from deterministic enforcement.
- [Google: Gemini CLI project context](https://geminicli.com/docs/cli/gemini-md/) and [progressive disclosure](https://google.github.io/skill-reach/concepts/progressive-disclosure/): scope context to relevant components and load detailed skill resources on demand.

These are design inputs, not new provider-specific requirements. No new Agent runtime, mandatory hook, framework or provider-specific duplicate instruction file is introduced. Existing product safety and actual CI enforcement remain authoritative.

## Audit method and scope

Complete Git tree inventory: 1,988 entries, 497 tracked Markdown/MDX/RST files, of which 263 are under docs/history. Scanned current non-archive documents for imperative/approval/phase and stale schema/version language and inspected root/module AGENTS, five SKILL files, contribution and PR template, development tools/registry, workflow and checkpoint guides, quality/release/acceptance and relevant product/dependency contracts. Scanned tracked documentation paths for agent instruction filenames; no separate CLAUDE.md/GEMINI.md was present. Reviewed test references to the affected instruction paths. The inventory and keyword scan are broad; the semantic review is targeted, not a claim that every historical sentence or every external client configuration was manually revalidated. Historical evidence is preserved, not edited to alter past results.

## Dispositions

| Finding | Development friction | Change |
| --- | --- | --- |
| Installer AGENTS still says schema 7 and no upgrade | High: can cause a false refusal of supported schema-8 forward upgrade work | Correct to current contract; preserve actual legacy/downgrade refusals |
| Full tests before any commit and duplicate local verification | High: repeated slow suites while iterating | Focused local feedback, coherent batches, actual hooks and integration/required CI retained |
| Root instructions repeat lengthy process and scope reminders | Medium: context and false stops | Short task/authority guidance, actionable commands, scoped links |
| PR template asks every task for BDH work profile, checkpoints and learning disposition | Medium: redundant bookkeeping, artificial gates | Compact actual-change/evidence review; native evidence when applicable |
| Draft as a mandatory state until every applicable job passes | Medium: confuses readiness and actual merge checks | Draft is useful workflow preference, required checks remain at integration |
| Every successful development Box retained until another user decision | Medium: extra user intervention even for authorized ephemeral cleanup | Preserve useful work, clean up only authorized fixtures, new authority for out-of-scope deletion |
| Checkpoint/phase/learning templates sound universally mandatory | Medium: agent stops to generate process artifacts | Optional handoff; preserve original effect receipts and existing selected protocol integrity |
| Older dir-only/nested quota fixture language in dependency guide | High when treated as compatibility restriction | Label as historical fixture; require real capabilities and applicable native proof |
| Quality docs claim protection disabled; live API shows active ruleset | High: false merge/release blocker | Record actual readback, no setting changes |
| Implementation plan and release closeout still point to first-stable or disabled production route | High: restart completed work or block current release | Current stable and Unified route, historical references remain |
| Continuity matrix says 20/23 tools and activity tool unimplemented | High for discovery and tests | Label old counts and phase statements historical; use current actual installed catalog |
| Duplicated generic workflow and skill advice | Low/medium: unnecessary context | Short descriptions, direct scripts and references; no overlapping new skills |

The terms high/medium/low classify unnecessary development friction, not the severity of genuine security controls. The following are deliberately unchanged: ownership and authentication, guest/parent isolation, native effects and exact original receipts, UNKNOWN reconciliation, actual install guards, network and quota assertions, credential redaction, protected merge/release provenance, required checks and independent applicable native proof. These are product/authority constraints, not workflow preferences. No execution permission or release authorization is granted by this review.

## Follow-up

Clarified the historical consolidation/filesystem plans and acceptance map; repaired stale versioning, recovery and skill references; linked retired source files and the old Stable workflow to their original baseline. Historical evidence remains unchanged.

## Single-source follow-up

Inventory-wide scans of current-looking tool/schema/version/count claims, exact duplicated paragraphs and recurring policy/bounds identified competing live descriptions. The documentation index now points to the owning catalog, contracts, source, release record and procedures; overview pages link to those facts. Dated evidence remains revision-specific. No new linter, required check or workflow rule.

## Validation

Use the actual changed tree for documentation formatting and whitespace checks, local relative-link/anchor comparison, and targeted BDH regressions where instruction metadata affects discovery. The existing CI classifier treats the PR template under .github as FULL, so the hosted required gate and candidate checks remain applicable. No workflow/runtime changes or new test gate are part of this review. Report actual check results in the PR; do not infer hosted or native PASS from documentation checks. Comparative Agent productivity and real model behavior have not been measured.

## Archive follow-up

Completed development and dated acceptance/research material was relocated to the existing history tree. Routine indexes now favor current contracts and practical guides. Exact-path machine fixtures and the release recovery record remain in place; original structured evidence was not rewritten. The only executable edits relocate optional helper/test path literals.

The original decision register was also archived; live attribution and development-loop references no longer contain obsolete phase assignments. The original mixed continuity design is pinned to its pre-archive commit.
