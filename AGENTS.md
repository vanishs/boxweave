# BoxWeave — repository guidance

## Work on the requested outcome

Follow the owner's scope and sequence. Use current source, actual tool contracts and observed results; confirm the target and revision/resource identity. Historical records are evidence, not active tasks.

Make the smallest useful change and run relevant checks. Reuse valid evidence; perform applicable integration and required acceptance before claiming completion. Continue independent work during waits, diagnose actual failures, and save material work in Git/PR or a useful handoff. Report limitations and unresolved effects. No mandatory bootstrap, BDH, checkpoint, learning cycle, repository tour or per-commit full CI.

Continue the authorized task through intermediate results and pending work without asking for another "continue". If work remains and no owner action is needed, keep executing useful steps in the current turn, including bounded checks of pending originals. Finish only at the requested outcome/boundary, a real need for owner input, or an actual limit with no further useful authorized action. See [continuation guidance](docs/development/AGENT_WORKFLOW.md#continue-without-owner-prompts).

## Development autonomy

BoxWeave-on-BoxWeave is preferred where useful, not required. A host is relative to its controller: an inner host can be an ordinary owned Box of the outer layer. Choose any suitable environment; see [developer guide](docs/development/README.md).

Within the granted development scope, create, configure, install, uninstall, upgrade, build, test, repair, rebuild and clean up lab resources, including the independent Incus and services inside a lab Box. Use suitable development tools and authorized test connections without repeated project approval. Respect actual product, native and platform checks.

Effects beyond the granted scope, including changes to the outer host itself or unrelated shared/production services, need applicable authority. Formal publication follows its separate authorization. Preserve retained work and original effects; no inherited parent privilege. Keep v1 separate from legacy main on its dedicated host. Use normal topic PRs; no force-push, protection bypass, secret disclosure or fabricated evidence.

## Product contracts

Preserve the [product boundary](docs/decisions/PRODUCT_BOUNDARY.md), [security](docs/design/SECURITY.md), [durable operations](docs/design/OPERATIONS.md), [MCP contracts](docs/design/MCP_TOOL_CONTRACTS.md), [network](docs/design/NETWORK.md) and [upgrade compatibility](docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline) relevant to the change. These constrain product behavior, not ordinary authorized guest administration. No unapproved product/API expansion or bypass of actual refusals. Test matrices are evidence, not runtime allowlists. See [nesting](docs/design/NESTING.md) for layer-relative behavior.

## Find only what you need

Use the [task-based documentation map](docs/INDEX.md#develop-and-verify) or [optional toolbox](dev/INDEX.md) for relevant references; direct source, Git and tests are valid alternatives. Run [applicable checks](docs/process/QUALITY_GATES.md); source, installed-native, physical and release proof are distinct. Follow [versioning](docs/process/VERSIONING.md) at release preparation, not every commit. Use English in repository code/docs and the user's language in replies.
