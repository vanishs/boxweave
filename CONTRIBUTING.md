# Contributing to BoxWeave v1

[AGENTS.md](AGENTS.md) contains project boundaries. [Quality gates](docs/process/QUALITY_GATES.md) defines actual verification. Historical phase plans are not a prerequisite for contributions.

## Develop

Use a suitable authorized Box, local Git/worktree or VM/CI. Reuse a workspace if useful. Repository-only work needs no Box. Keep changes focused and use normal topic commits/PRs targeting v1. Preserve material uncommitted work and original native receipts; clean up only authorized fixtures and do not delete an unrelated or retained development workspace without authority.

Run relevant format and focused regression checks as you edit; batch coherent local commits. Install repository hooks with `make hooks` if useful in a local clone. Installed hooks perform staged format checks and pre-push verification; the GitHub gate is authoritative. Avoid running the same full suite manually immediately before the hook on unchanged inputs. For source/config changes, use gofmt and the applicable `make verify`/CI checks at integration. For pure documentation changes use the actual docs-only path. Stage intended files; inspect git diff and staged whitespace. Never commit secrets, guessed test results or private artifacts.

## Deliver

Open a normal PR; use Draft while work is incomplete if helpful, and mark ready for review when the change and applicable evidence are ready. A draft is not a CI switch. Describe change, tests, important limitations and outstanding work. Native changes record exact candidate, fixture and actual original effects/poststate as applicable; ordinary docs or source fixes need no native ledger, mandatory checkpoint or learning entry.

The required `quality-gate` and applicable independent source/native checks must pass before merge. A skipped, stale, pending or cancelled required check is not PASS. Docs-only paths intentionally skip unrelated source/native work. The live [v1 ruleset](https://github.com/vanishs/boxweave/rules/26842628) was active at the 2026-12-04 review (strict quality-gate, PR, resolved review threads, no bypass). Verify current settings when needed; never bypass protection or force-push.

## Version and tooling

Go/toolchain and official SDK versions come from `go.mod`; CGO is required for the product. Use UTF-8/LF/final newline and gofmt; see the current format scripts and Makefile. Follow [versioning](docs/process/VERSIONING.md): public MCP contract changes increment Minor, compatible unchanged-contract improvements increment Patch, selected at release preparation. Ordinary development does not require a release or VERSION bump.

Optional [development toolbox](dev/README.md), [workflow](docs/development/AGENT_WORKFLOW.md) and [MCP acceptance](docs/verification/MCP_AGENT_ACCEPTANCE.md) help when relevant.
