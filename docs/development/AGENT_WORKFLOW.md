# Agent development workflow

[AGENTS.md](../../AGENTS.md) defines the boundaries. This is optional practical guidance, not a required sequence.

## Fast development, strict acceptance

Start with the requested change and relevant source. Reproduce a failure when useful, implement, run the smallest informative check, fix and retest. Batch related changes in Git; use the existing hooks and normal CI for applicable integration and required acceptance. Reuse verified evidence within its actual scope, and keep source/native/physical/release proof distinct. Do not run full CI for every small iteration simply because the final integration requires it.

When CI is pending, do independent work on the next coherent change without invalidating the tested head. If a run fails, inspect its original job/attempt and actual error before rerunning. Retain the current evidence and material work in a handoff when useful. No mandatory learning cycle, phase transition or checkpoint.

## Development environment and Box lifecycle

A local checkout, existing owned development Box, independent nested lab, VM or CI are all useful choices. Choose based on the actual test. Ordinary authorized BoxWeave-on-BoxWeave development, independent installation and authenticated test endpoints are in-scope when requested. Observe capabilities; use a fresh host only when the specific assertion requires it. Respect actual native refusals and preserve the parent host and unrelated resources. Clean up authorized disposable fixtures; keep useful retained work or ask if deleting it exceeds the granted scope.

## Version, publication and handoff

Use [quality gates](../process/QUALITY_GATES.md), [versioning](../process/VERSIONING.md) and [release operations](../process/RELEASE_OPERATIONS.md) for the corresponding work. Report actual changes, evidence, limitations and unresolved effects. A release is a separately authorized effect, not the default end of a development task.

For repeatable checks, prefer existing scripts, Make targets and optional [skills/tools](../../dev/INDEX.md).
