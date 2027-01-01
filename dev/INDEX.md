# Development asset index

Machine-readable registry for optional `bwdev context` discovery. Select relevant assets only; recommendations are not instructions. Deprecated rows preserve historical IDs; Explicit rows are accessible by direct lookup or full registry, not normal recommendations. Migrated Skills have one canonical body in `.agents/skills/`; `context --all` preserves historical `dev/skills/` aliases, while ordinary recommendations return canonical paths. Client-visible names use the boxweave- namespace; stable skill.* evidence IDs retain their original spelling ([name migration](../docs/getting-started/AGENT_SKILLS.md#canonical-names-and-stable-identities)).

## Choose a task

The [task-based documentation map](../docs/INDEX.md#develop-and-verify) identifies source and current references. For a checkout, optionally use `python3 dev/bwdev --json context --path internal/install --limit 3` or `--query "MCP file contract" --limit 3`. This returns paths, not their contents; open only the relevant results. Use `--compact` for targeted IDs and paths, or `--all` for strict registry review. English and common Chinese engineering phrases are supported; unknown phrases are not translated by a model.

## Asset registry

| Stable ID | Scope / trigger | Canonical asset | Status |
| --- | --- | --- | --- |
| rules.entry | Every task | [AGENTS](../AGENTS.md) | Existing |
| rules.bootstrap | Optional short entry reference | [bootstrap](BOOTSTRAP.md) | Initial |
| knowledge.remote-entry | No-checkout support, deployment entry | [remote entry](examples/REMOTE_ENTRY.md) | Initial |
| template.work | Portable task boundary and no-checkout record | [envelope](examples/WORK_ENVELOPE.json) | Initial |
| knowledge.index | Find architecture, security, MCP, decisions | [docs index](../docs/INDEX.md) | Existing |
| knowledge.product-overview | Evaluate BoxWeave capabilities, product use cases, fit, FAQ, what is BoxWeave | [product overview](../docs/product/PRODUCT.md) | Existing |
| knowledge.user-guide | Use BoxWeave for own project, workspace, storage, app test, practical examples | [user guide](../docs/getting-started/USE_BOXWEAVE.md), [device guide](../docs/getting-started/DEVICES.md) | Existing |
| knowledge.artifact-handoff | Sealed Artifact delivery to controller Host or independent recipient | [Artifact handoff](../docs/getting-started/ARTIFACT_HANDOFF.md) | Existing |
| knowledge.skill-distribution | Optional product Skill installation, provenance, client compatibility and canonical inventory | [product Skills](../docs/getting-started/AGENT_SKILLS.md), [registry](INDEX.md) | Existing |
| knowledge.developer-start | Develop BoxWeave source, checkout, build candidate, any environment | [developer guide](../docs/development/README.md) | Existing |
| knowledge.mcp-connect | Connect client, local remote MCP, OAuth, Cloudflare tunnel, proxy | [connection guide](../docs/getting-started/CONNECT_MCP.md) | Existing |
| knowledge.workflow | Optional development examples | [workflow](../docs/development/AGENT_WORKFLOW.md) | Existing |
| knowledge.mcp-contracts | MCP schema, file, wire tool contract, native user metadata | [Catalog](../docs/design/MCP_TOOLS.md), [contracts](../docs/design/MCP_TOOL_CONTRACTS.md) | Existing |
| knowledge.release | Release version publication candidate | [Release operations](../docs/process/RELEASE_OPERATIONS.md), [versioning](../docs/process/VERSIONING.md) | Existing |
| knowledge.operations | Original Operation, UNKNOWN | [Operations](../docs/design/OPERATIONS.md), [recovery](../docs/process/UNKNOWN_MANUAL_RECOVERY.md) | Existing |
| knowledge.checkpoint | Resume, interruption | [contract](../docs/development/TASK_CHECKPOINT_CONTRACT.md) | Existing |
| knowledge.network | Peer, Forward, native networking | [network](../docs/design/NETWORK.md) | Existing |
| knowledge.nesting | Nested BoxWeave user path, design limits, recorded test results, independent nested host | [user guide](../docs/getting-started/NESTED_BOXWEAVE.md), [nesting](../docs/design/NESTING.md), [test results](../docs/verification/NESTED_BOXWEAVE_RESULTS.md) | Existing |
| knowledge.compatibility-baseline | Fresh Schema 10 / Layout v2 compatibility reset, historical CI reproduction, future paired upgrade/downgrade | [baseline record](../docs/development/ENDPOINT_FORWARD_FRESH_BASELINE_PLAN.md#p8-implementation-record), [release compatibility](../docs/getting-started/RELEASE_COMPATIBILITY.md) | Existing |
| knowledge.schema-evolution | SQLite schema evolution, historical migration pairs, preservation and isolated demo | [executable example](../tests/schema_evolution/README.md), [schema plan](../docs/development/SCHEMA_EVOLUTION_PLAN.md) | Existing |
| knowledge.maintenance | Installer/uninstaller, diagnostic, Project evolution | [install](../docs/getting-started/MANUAL_INSTALL.md), [Doctor/Recover](../docs/process/DOCTOR_RECOVER.md) | Existing |
| skill.task-resume | Continue, handoff, dirty work, lost response | [boxweave-task-resume](../.agents/skills/boxweave-task-resume/SKILL.md), [legacy identity](skills/task-resume/SKILL.md) | Initial |
| skill.boxweave-usage | Own workloads, Box lifecycle, storage, connectivity, product capabilities | [boxweave-usage](../.agents/skills/boxweave-usage/SKILL.md) | Initial |
| skill.boxweave-diagnostics | Live controller or owned Box symptoms, readiness, operation, capacity, network or version mismatch | [boxweave-diagnostics](../.agents/skills/boxweave-diagnostics/SKILL.md) | Initial |
| skill.mcp-development | BoxWeave MCP interface changes, compatibility review, schemas, typed errors and generated references | [boxweave-mcp-development](../.agents/skills/boxweave-mcp-development/SKILL.md) | Initial |
| skill.box-development | BoxWeave development, lab provision/reuse, dependency or environment problem | [boxweave-dev-environment](../.agents/skills/boxweave-dev-environment/SKILL.md), [legacy identity](skills/box-development/SKILL.md) | Initial |
| skill.verification | Testing, CI failure, native evidence | [boxweave-verification](../.agents/skills/boxweave-verification/SKILL.md), [legacy identity](skills/verification/SKILL.md) | Initial |
| skill.ci-optimization | CI efficiency, timing, scheduling, build/evidence reuse, API and artifact costs | [boxweave-ci-optimization](../.agents/skills/boxweave-ci-optimization/SKILL.md) | Initial |
| skill.bdh-optimize | Explicit BDH优化 / BDH optimization: review this session for BOB, Skill, discovery, tool and knowledge improvements | [boxweave-bdh-optimization](../.agents/skills/boxweave-bdh-optimization/SKILL.md) | Explicit |
| skill.boxweave-duodiscover | Explicit DuoDiscover: one bounded autonomous optimization round over reviewed objective families | [boxweave-duodiscover](../.agents/skills/boxweave-duodiscover/SKILL.md) | Explicit |
| skill.harness-improver | Historical Evolve Loop, deferred candidate and feedback reference | [improver](skills/harness-improver/SKILL.md) | Deprecated |
| skill.continuous-learning | Failure, correction, stage end, reusable improvement | [continuous-learning](skills/continuous-learning/SKILL.md) | Deprecated |
| module.install | Edit installer internals | [local guide](../internal/install/AGENTS.md) | Initial |
| tool.go-failure-index | Run selected Go regressions with compact failure navigation, or index existing logs | [helper](go_failure_index.py), [selection and limitations](../.agents/skills/boxweave-verification/references/evidence.md#retained-helpers-use-only-for-a-concrete-gap) | Explicit |
| tool.staged-batch | Staged source verification, bounded export and exact-tree delivery | [helper](staged_batch.py), [selection and limitations](../.agents/skills/boxweave-verification/references/evidence.md#retained-helpers-use-only-for-a-concrete-gap) | Explicit |
| tool.native-transfer | Current native file upload, copy, artifact, digest, original prefix recovery and transfer-resume | [source transfer](../.agents/skills/boxweave-dev-environment/references/source-transfer.md), [mcp_lab](../scripts/mcp_lab.py), [current MCP contracts](../docs/design/MCP_TOOL_CONTRACTS.md) | Existing |
| tool.feedback-signal | Explicit selected evidence projection for material feedback, not routine execution | [signal helper](harness/signals.py), [maintenance reference](../.agents/skills/boxweave-bdh-optimization/references/evidence-and-candidates.md#selected-evidence-projection) | Explicit |
| tool.transfer-plan | Bounded guest file transfer, MCP chunk upload/copy, payload assembly, SHA256, receipt journal, interruption recovery | [offline planner](transfer_plan.py), [Box skill](../.agents/skills/boxweave-dev-environment/SKILL.md) | Explicit |
| tool.bwdev | Optional source-tree development helper | [CLI](bwdev), [toolbox guide](README.md) | Existing |
| knowledge.profiles | Optional environment observations | [profiles](profiles.json), [box skill](../.agents/skills/boxweave-dev-environment/SKILL.md) | Initial |
| tool.context-domains | Deterministic path associations | [domains](context_domains.json) | Initial |
| verification.eval | Harness behavior and comparative evaluation plan | [eval guide](evals/README.md), [cases](evals/cases.json) | Initial |
| tool.doc-audit | Documentation link, anchor, duplicate prose, stale fact review | [audit](doc_audit.py) | Existing |
| tool.make | Format, Go/source checks | [Makefile](../Makefile) | Existing |
| tool.mcp-testkit | Candidate HTTP MCP tests | [test kit](../scripts/mcp_testkit.py) | Existing |
| tool.mcp-catalog-diff | Compare MCP wording, schemas and full discovery metadata at two reviewed commits | [source comparison](../scripts/mcp_catalog_diff.py), [verification](../.agents/skills/boxweave-mcp-development/references/verification.md) | Existing |
| tool.bob | Optional development composition and recorded evidence review | [discovery and guide](README.md#bob-source-side-discovery-planning-and-report-review), [local CLI](../scripts/bob_local.py), [disposable UNKNOWN workflow](README.md#disposable-unknown-fixture-workflow-p5) | Existing |
| tool.lab-identity | Nested lab tools, checkout-status, delivered-file, candidate pin and HEAD rebind identity | [lab tools](../docs/development/LAB_TOOLS.md), [identity](../scripts/bob_lab_identity.py), [pin](../scripts/bob_candidate_pin.py) | Existing |
| tool.lab-delivery | Exclusive helper delivery plan, saved Operation/transfer receipt next-action, inventory and evidence pack | [lab tools](../docs/development/LAB_TOOLS.md), [delivery](../scripts/bob_lab_delivery.py), [receipt](../scripts/bob_lab_receipt.py), [inventory](../scripts/bob_lab_inventory.py), [evidence](../scripts/bob_lab_evidence.py) | Existing |
| tool.lab-ready | Saved Box native Running versus wait-ready guest readiness; timeout is not unreadiness proof | [lab tools](../docs/development/LAB_TOOLS.md), [ready](../scripts/bob_lab_ready.py) | Existing |
| tool.lab-activity | Saved activity pages, retained UNKNOWN versus released history, native_network observation; no absence proof | [lab tools](../docs/development/LAB_TOOLS.md), [activity](../scripts/bob_lab_activity.py), [receipt](../scripts/bob_lab_receipt.py) | Existing |
| tool.lab-unknown-unlock | UNKNOWN unlock acceptance on disposable labs only: mutating restart, nested, parent-stop, resource and network scenarios | [lab tools](../docs/development/LAB_TOOLS.md#unknown-unlock-acceptance), [shared evidence](../scripts/bob_unknown_evidence.py), [acceptance](../scripts/bob_unknown_unlock_accept.py), [nested](../scripts/bob_unknown_unlock_nested.py) | Existing |
| tool.lab-delta | Product HEAD delta versus installed lab identity; hosted digest is not the lab binary | [lab tools](../docs/development/LAB_TOOLS.md), [delta](../scripts/bob_lab_delta.py) | Existing |
| tool.lab-preflight | Saved receiver independence and public-IPv6 upstream preflight; no reboot or upstream retry | [lab tools](../docs/development/LAB_TOOLS.md), [preflight](../scripts/bob_lab_preflight.py) | Existing |
| tool.lab-harness | Fail-closed saved matrix rows: empty sample, UNKNOWN, MCP error, table name, Start success and stamped traffic.pass are not isolation PASS | [lab tools](../docs/development/LAB_TOOLS.md), [harness](../scripts/bob_lab_harness.py) | Existing |
| tool.ci-schedule | Saved PR check census or paged GitHub Checks by head SHA and required names; cancelled checks are not PASS | [lab tools](../docs/development/LAB_TOOLS.md), [schedule](../scripts/bob_ci_schedule.py), [CI recovery](../.agents/skills/boxweave-verification/references/ci-recovery.md) | Existing |
| tool.nested-host | Empty nested Incus host, Project image alias, lab candidate build, private inner token receipt | [lab tools](../docs/development/LAB_TOOLS.md), [host setup](../scripts/bob_nested_host_setup.sh), [image](../scripts/bob_lab_image.sh), [build](../scripts/bob_lab_build.sh), [inner token](../scripts/bob_inner_token.sh) | Existing |
| tool.lab-service-identity | New Layout v2 lab dedicated boxweave account and confined Incus Project; missing identity is INSTALL_MISSING_SERVICE_IDENTITY | [lab tools](../docs/development/LAB_TOOLS.md), [service identity](../scripts/bob_lab_service_identity.sh) | Existing |
| tool.lab-install | Reviewed local-candidate install or reseal, copied-binary refusal, installed identity | [lab tools](../docs/development/LAB_TOOLS.md), [install helper](../scripts/bob_lab_install.py) | Existing |
| tool.nanny-accept | First-wave nested nanny install and uninstall acceptance that retains Incus | [lab tools](../docs/development/LAB_TOOLS.md), [nanny acceptance](../scripts/bob_nanny_accept.py) | Existing |
| tool.inner-mcp | Inner loopback MCP from a private token receipt; never prints the token | [lab tools](../docs/development/LAB_TOOLS.md), [inner MCP](../scripts/bob_inner_mcp.py), [mcp_lab](../scripts/mcp_lab.py) | Existing |
| tool.mcp-acceptance | Optional Agent or local Python portable MCP coverage | [Agent guide](../docs/verification/MCP_AGENT_ACCEPTANCE.md), [Python guide](../docs/verification/MCP_PYTHON_ACCEPTANCE.md), [BOB fixture handoff](../docs/verification/MCP_PYTHON_ACCEPTANCE.md#borrow-existing-bob-fixtures), [entry](../scripts/mcp_acceptance.py), [manifests](../tests/mcp/README.md) | Existing |
| tool.endpoint-acceptance | Reusable installed endpoint payload matrix, FD and fault-evidence oracles | [shared acceptance](../docs/verification/MCP_PYTHON_ACCEPTANCE.md#reusable-endpoint-payload-and-fault-evidence), [payload](../scripts/mcp_endpoint_payload.py), [matrix](../scripts/mcp_endpoint_matrix.py), [evidence](../scripts/mcp_endpoint_evidence.py) | Explicit |
| tool.host-shares-check | Read-only installed Host Shares policy, exact generation and mount-shape verification; synthetic tests also run without Incus | [observer](../scripts/host_shares_check.py), [tests](../scripts/test_host_shares_check.py), [scope and evidence](../docs/development/FILESYSTEM_LAYOUT_V2_HOST_SHARES_PLAN.md#reusable-shares-observer) | Explicit |
| tool.host-shares-source-check | Reusable source-only Host Shares Go and Python regression runner, without native policy changes | [runner](../scripts/host_shares_source_check.sh) | Explicit |
| tool.host-shares-offline-check | Non-mutating Host Shares configuration-contract test runner with synthetic native state | [runner](../scripts/host_shares_offline_check.sh), [Go fixtures](../internal/install/host_shares_offline_test.go) | Explicit |
| tool.installed-lifecycle | Scoped installed lifecycle tests; use the applicable fixture | [script](../scripts/n2_installed_lifecycle.sh), [test scenarios](../scripts/n2_installed_lifecycle.py) | Existing |
| tool.ci-scope | Exact whole-PR impact, independent Python/BDH, docs and release scope | [classifier](../scripts/ci_change_scope.py), [quality policy](../docs/process/QUALITY_GATES.md) | Existing |
| tool.ci-run-report | Exact original CI run and attempt report, failure navigation, timing and API observations | [report](../scripts/ci_run_report.py), [developer guide](../docs/development/CI_DEVELOPER_TOOLS.md) | Existing |
| tool.ci-native-inputs | Describe exact native modes, compile disposable development inputs, offline native preflight | [modes](../scripts/ci_native_modes.py), [build](../scripts/ci_native_build.py), [preflight](../scripts/ci_native_preflight.py), [developer guide](../docs/development/CI_DEVELOPER_TOOLS.md) | Existing |
| tool.ci-read-metrics | Summarize sanitized invocation-local read counters | [metrics](../scripts/ci_read_metrics.py), [developer guide](../docs/development/CI_DEVELOPER_TOOLS.md) | Existing |
| verification.acceptance | Applicable product acceptance (not per-edit checks) | [acceptance](../docs/verification/ACCEPTANCE.md) | Existing |
| knowledge.agent-agnostic-evolution | Explicit BDH optimization, architecture review, cross-Agent utility | [evolution direction and research](../docs/history/development/BDH_AGENT_AGNOSTIC_EVOLUTION.md) | Deprecated |
| knowledge.reliable-evolve | Material feedback and candidate review | [v0.6 plan](../docs/history/development/BDH_V06_RELIABLE_EVOLVE_PLAN.md) | Deprecated |
| knowledge.proactive-improvement | Evolve Loop residual friction, improvement execution and independent utility evaluation | [v0.7 plan](../docs/history/development/BDH_V07_PROACTIVE_IMPROVEMENT_PLAN.md), [investigation](../docs/history/development/BDH_V07_IMPROVEMENT_RESEARCH.md) | Deprecated |
| knowledge.consolidation | Pre-release consolidation PR, runtime retirement and CI conversion | [plan](../docs/history/development/CONSOLIDATION_PLAN.md), [progress](../docs/history/development/CONSOLIDATION_PROGRESS.md), [acceptance](../docs/history/development/CONSOLIDATION_ACCEPTANCE.md), [workflow dispositions](../docs/history/development/P4_WORKFLOW_DISPOSITION.md) | Deprecated |
| evidence.h5 | Historical test environment and SHA pitfalls | [H5 delivery](../docs/history/development/PR188_H5_DELIVERY.md) | Deprecated |
| template.task | Start or replan task | [task card](templates/TASK.md) | Initial |
| template.checkpoint | Durable handoff | [checkpoint](templates/CHECKPOINT.md) | Initial |
| learning.inbox | Candidate improvements, disposition | [inbox](LEARNING_INBOX.md) | Deprecated |

For original GitHub CI checks, use the actual PR head and associated run/job metadata, not copied historical links. For BoxWeave MCP use actual tools/list and the [catalog](../docs/design/MCP_TOOLS.md); installed versions may differ. Registered script references do not authorize execution; inspect applicable prerequisites and effects. For unknown tasks, use the source and ordinary search. Extend the index only for assets with a useful discovery path. Unregistered local Skill headers are discovered as Candidate.
