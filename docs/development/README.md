# Develop BoxWeave

This guide is for people and Agents changing BoxWeave itself. For an initial understanding of the product, see the [README](../../README.md) and [product overview and FAQ](../product/PRODUCT.md). If you want to use BoxWeave to develop your own software, start with the [user guide](../getting-started/USE_BOXWEAVE.md). Both audiences share the same [installation](../getting-started/MANUAL_INSTALL.md) and [MCP connection](../getting-started/CONNECT_MCP.md) procedures when running a controller.

## Architecture and source map

Start with the [developer architecture diagram and component map](../design/ARCHITECTURE.md), then follow the [MCP binding](../design/MCP_BINDING.md), [durable operations](../design/OPERATIONS.md), [security](../design/SECURITY.md) or [network policy](../design/NETWORK.md) relevant to your change. The README's diagrams describe the user-visible workflow, not internal implementation contracts.

## Choose an environment

BoxWeave-on-BoxWeave is the preferred self-hosted development route where useful: developing the next version inside a Box exercises the product as well as the code. It is not a prerequisite, a special approval phase or a requirement to use any particular Agent. Choose the environment that can do the requested work:

| Environment | Useful work |
| --- | --- |
| Existing authorized Box, with or without an independent nested controller | Source edits, builds, tests, installed lifecycle and native reproduction as supported |
| Codex, Claude Code, a human or another editor in local Linux/VM/CI | Direct Git, compilation, source regression and native work as the environment permits |
| ChatGPT or another Agent with only repository/GitHub access | Review, documentation, proposed code changes, PRs and CI evidence; no checkout or MCP connection required |
| Independent native/physical runner | Assertions needing actual installed, kernel, storage, packet or physical evidence |

No missing optional environment or tool blocks unrelated work. Deliver what can be completed and record any specific missing evidence. Judge acceptance by what was actually verified, not the Agent brand or the development environment. Do not substitute a source test for a native assertion.

## Start with the source

For an ordinary checkout, use a topic branch based on the requested revision (v1 for new work). An existing PR uses its own branch.

```sh
git clone --branch v1 https://github.com/vanishs/boxweave.git
cd boxweave
git switch -c my-change
```

For Go work, install the Go toolchain selected by [go.mod](../../go.mod), a C compiler and libc development headers (CGO is required), Git, Make and Python 3. On Debian/Ubuntu, the usual source-build prerequisites are:

```sh
sudo apt update
sudo apt install git build-essential make python3 ca-certificates
go version
go env CGO_ENABLED
```

Install Go from the [official downloads](https://go.dev/dl/) or the environment's supported toolchain manager if needed. Use the actual required version from go.mod. Documentation-only changes need neither Go nor Incus.

Read [AGENTS.md](../../AGENTS.md) and the relevant [task map](../INDEX.md#develop-and-verify). For a change, inspect the affected package and existing tests, then edit and run useful focused checks. Examples:

```sh
go test ./internal/control
python3 -m unittest discover -s scripts -p 'test_doc_audit.py'
python3 dev/doc_audit.py
git diff --check
```

Select only relevant checks; these examples are not a required sequence. See [quality gates](../process/QUALITY_GATES.md) for the actual integration requirements, [Contributing](../../CONTRIBUTING.md) for delivery, and [optional toolbox](../../dev/README.md) if a helper is useful. No BDH initialization, task checkpoint or full CI per edit is required.

## Develop inside BoxWeave

If a working BoxWeave controller is available, connect using the [shared connection guide](../getting-started/CONNECT_MCP.md). Ask the authorized client to create or reuse a suitable development Box, fetch the requested source revision, install build tools, edit, build and test. [Ordinary Box usage](../getting-started/USE_BOXWEAVE.md) applies unchanged.

For installed-candidate tests, choose a disposable or retained authorized lab Box with nesting enabled where needed. Inside it, prepare an independent Incus using [host preparation](../getting-started/MANUAL_INSTALL.md#1-prepare-the-host) or the tracked [nested lab tools](LAB_TOOLS.md). The containing Box is the target controller's host; the outer controller remains unchanged. See [nested BoxWeave](../getting-started/NESTED_BOXWEAVE.md), [BoxWeave-on-BoxWeave](../design/NESTING.md) and [nested test results](../verification/NESTED_BOXWEAVE_RESULTS.md) for the user path, layer ownership and recorded limits. If nested prerequisites fail, investigate the real error or use another suitable native host rather than abandoning unrelated source work.

For a local candidate built from a reviewed clean source revision:

```sh
CANDIDATE="$(mktemp -d)/boxweave-local"
SOURCE="$(git rev-parse HEAD)"
CGO_ENABLED=1 go build -trimpath -ldflags "-X main.version=$(cat VERSION) -X main.commit=$SOURCE" -o "$CANDIDATE" ./cmd/boxweave
"$CANDIDATE" build-info
SHA256="$(sha256sum "$CANDIDATE" | cut -d' ' -f1)"
```

Do not label a dirty build as the exact committed source; record its changes and digest separately. This is a local test binary, not a verified published release. On a fresh target, use the matching source wrapper and [local candidate install procedure](../getting-started/MANUAL_INSTALL.md#3-reviewed-fresh-installation). If building elsewhere, transfer the matching binary and wrapper and verify the digest on the target. Existing installations use the reviewed [maintenance procedure](../getting-started/MANUAL_INSTALL.md#existing-installations), not the fresh installer. If remote MCP tests are useful, choose a connection in the common guide; local tests do not need a tunnel or OAuth.

For multi-step BOB tests, follow the [script-first workflow](AGENT_WORKFLOW.md#script-first-bob-testing): reuse or create the reviewed tool, deliver and verify its bytes in the test Box, then invoke it separately. This applies across development phases and native/CI checks. Current nested-lab helper commands are listed in [lab tools](LAB_TOOLS.md).

### Installer and uninstaller source

Edit [install_core.py](../../scripts/install_core.py) and
[uninstall_core.py](../../scripts/uninstall_core.py) as their authoritative
Python sources. Both tracked root shell entrypoints are thin checkout
launchers; keep them canonical. For an independently runnable installer
from an exact checkout:

```sh
python3 scripts/generate_install_wrapper.py --check
python3 scripts/generate_install_wrapper.py --output /tmp/boxweave-install.sh
```

The generator requires a separate output path and never overwrites the
tracked launcher. The release packager embeds the exact candidate core in
the self-contained distribution, preserves historical standalone assets
byte-for-byte, and does not add a remote core fetch or a new release asset.
Run focused wrapper, uninstaller, release manifest, stable-gate and RC
distribution regressions. These offline checks do not replace native
acceptance. For future schema changes, use the isolated executable
[paired migration example](../../tests/schema_evolution/README.md); it is not
a production migration route or a normal release entrypoint.

### BOB development autonomy

The project goal for ordinary authorized BoxWeave-on-BoxWeave development is
zero human shell-command relay across repeated development and verification
cycles. The Agent should perform supported routine development work rather
than asking the Host operator to type commands, copy intermediate values or
read ordinary test results on its behalf. This is an engineering usability
goal, not authorization to bypass required approvals or client controls.
Retain human-facing safety mechanisms and genuine authorization decisions.
Measure actual operator actions and report unsupported or blocked cases; a
source check, hosted fixture or offline report alone does not establish this
goal. See the [optional BOB toolbox](../../dev/README.md#bob-source-side-discovery-planning-and-report-review).

## Verify and deliver

If a change affects MCP registration, schema, annotations or advertised limits, run `make mcp-catalog` and review the two generated reference changes. `make mcp-catalog-check` verifies them without rewriting. Both run the existing authenticated source fixture locally; no installed controller or credentials are needed. The [catalog](../design/MCP_TOOLS.md) links the exact JSON and handwritten behavioral contracts.

Use [development workflow](AGENT_WORKFLOW.md) for iteration and [acceptance](../verification/ACCEPTANCE.md) for affected product assertions. An installed controller can be tested with the shared [Agent](../verification/MCP_AGENT_ACCEPTANCE.md) or [Python](../verification/MCP_PYTHON_ACCEPTANCE.md) acceptance guide. Native tests count at their demonstrated scope; physical/release-only assertions need their own evidence. Report the exact source/candidate, tests, meaningful failures and outstanding work in the PR. [Versioning](../process/VERSIONING.md) and [release operations](../process/RELEASE_OPERATIONS.md) apply to authorized release work, not ordinary contributions.

## Repository maintenance

[Copilot Triage](COPILOT_TRIAGE.md) describes repository stewardship, author exclusion, cost controls, staged activation, recovery, and pinned runtime review. It is not a product dependency or a required development step.

## Optional and historical material

The [v1 long-running reliability and capacity acceptance](V1_CAPACITY_SCALABILITY_P8_ACCEPTANCE.md) consolidates #216/#217 evidence and explicitly deferred architecture choices. It is a development record, not an additional acceptance workflow or a prerequisite for using BoxWeave.

Use the [client-owned checkpoint](TASK_CHECKPOINT_CONTRACT.md) only when useful. Completed plans, probes and evidence are in the [historical archive](../history/README.md). A few exact-path fixtures and the release-controller recovery record remain here for existing code/test/provenance references; they are not routine guidance.
