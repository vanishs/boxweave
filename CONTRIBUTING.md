# Contributing to BoxWeave v1

[Develop BoxWeave](docs/development/README.md) is the practical entry point for contributing with or without a Box. [AGENTS.md](AGENTS.md) contains project boundaries. [Quality gates](docs/process/QUALITY_GATES.md) defines actual verification. Historical phase plans are not a prerequisite for contributions.

## Develop

Use a suitable authorized Box, local Git/worktree or VM/CI. [BoxWeave-on-BoxWeave development autonomy](AGENTS.md#development-autonomy) applies at any supported depth. Reuse a workspace if useful; repository-only work needs no Box. Keep changes focused and use normal topic commits/PRs targeting v1. Preserve material uncommitted work and original native receipts; clean up only authorized fixtures and do not delete an unrelated or retained development workspace without authority.

Run relevant format and focused regression checks as you edit; batch coherent local commits. Install repository hooks with `make hooks` if useful in a local clone. Installed hooks perform staged format checks and pre-push verification; the GitHub gate is authoritative. Avoid running the same full suite manually immediately before the hook on unchanged inputs. For source/config changes, use gofmt and the applicable `make verify`/CI checks at integration. For pure documentation changes use the actual docs-only path. Stage intended files; inspect git diff and staged whitespace. Never commit secrets, guessed test results or private artifacts.

## Deliver

Open a normal PR; use Draft while work is incomplete if helpful, and mark ready for review when the change and applicable evidence are ready. A draft is not a CI switch. Describe change, tests, important limitations and outstanding work. Native changes record exact candidate, fixture and actual original effects/poststate as applicable; ordinary docs or source fixes need no native ledger, mandatory checkpoint or learning entry.

Follow the [server-side merge and verification policy](docs/process/QUALITY_GATES.md). Never bypass protection or force-push.

## Version and tooling

Go/toolchain and official SDK versions come from `go.mod`; CGO is required for the product. Use UTF-8/LF/final newline and gofmt; see the current format scripts and Makefile. Follow [versioning](docs/process/VERSIONING.md) at release preparation; ordinary development does not require a release or VERSION bump.

Use the [task-based navigation](docs/INDEX.md#develop-and-verify) when relevant. The [documentation audit](dev/README.md#documentation-audit) is an optional local review aid, not another gate.

## License

BoxWeave uses [Apache-2.0](LICENSE). Contributions intentionally submitted for inclusion are governed by its contribution terms unless explicitly stated otherwise. Contribute only material you have the right to license, and preserve applicable third-party copyright, license and attribution notices.
