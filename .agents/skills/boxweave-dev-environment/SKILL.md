---
name: boxweave-dev-environment
description: Develop BoxWeave itself; provision or reuse a development lab, build or upgrade a nested controller, transfer source, or diagnose development dependencies and native prerequisites.
---

# Box development

For changes to BoxWeave itself, not ordinary product workloads. Prefer BoxWeave-on-BoxWeave when useful. Identify the exact owned workspace, source revision and available tools before creating another environment. An inner controller can use the containing Box as its independent host; do not inherit outer-host authority. Use ordinary local Git, VM or CI when simpler.

- See [developer setup](../../../docs/development/README.md), [nested BoxWeave](../../../docs/getting-started/NESTED_BOXWEAVE.md), [nesting](../../../docs/design/NESTING.md) and [nested test results](../../../docs/verification/NESTED_BOXWEAVE_RESULTS.md). Check actual prerequisites; do not force a historical fixture.
- For nested independent clients, verify the actual host, installed build and authorized client identity; see [task-bounded Python acceptance](../../../docs/verification/MCP_PYTHON_ACCEPTANCE.md#task-bounded-credential-lifetime).
- Prefer Git for tracked source; use the native file tools for untracked inputs, generated artifacts or bounded file delivery. Select the route from [source transfer](references/source-transfer.md), not from the old planner. Match exact destination, bytes and required mode; retain original receipts and reconcile uncertainty.
- For nested lab identity, delivery, saved receipts, readiness, install and preflight, use [nested lab tools](references/nested-lab.md) and the tracked helpers in [lab tools](../../../docs/development/LAB_TOOLS.md). Locate current helpers with `python3 dev/bwdev --json context --query "lab tools"` or `python3 dev/bwdev --json bob catalog`. Do not reuse a one-lab Box ID or digest as a product default. A hosted CI digest is not the nested lab binary. Empty samples, UNKNOWN, MCP errors, nft table names and native Running are not PASS.
- Follow the [script-first BOB testing rule](../../../docs/development/AGENT_WORKFLOW.md#script-first-bob-testing) for multi-step tests: reusable reviewed script, exact file delivery and verification, then separate invocation. Reuse existing tools; no alternate transport for a refused effect.
- Use [CI developer tools](../../../docs/development/CI_DEVELOPER_TOOLS.md) for local checks and builds; a local result is not hosted/native acceptance.
- Match the required Go version and CGO/host prerequisites to the task before building or choosing an installed fixture. Use [build and install recovery](references/build-install.md) for a local candidate or supported upgrade; don't make native setup a prerequisite for source-only work.

Optional existing-note tag: `skill.box-development` + material evidence.

The old transfer planner remains available for explicit reviewed use, not a default transfer workflow. The previous skill body and original evidence are retained at their historical paths.

Read only when relevant: [environment and prerequisite recovery](references/environment.md).
