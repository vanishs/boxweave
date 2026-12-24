# AT-AT evaluation path

This is a reusable evaluation path for the `mcp-usability` family. It is not
an AT-AT success claim and not a live telemetry service.

[Netflix AT-AT](https://arxiv.org/html/2610.34679v1) updates a shared toolset
offline from **evaluated** agent traces while holding the caller agent fixed.
BoxWeave currently has no authorized production trajectories in Git.

## What exists

| Source | What it is | AT-AT use |
| --- | --- | --- |
| `tests/mcp/scenarios/*.json` | Developer scenario manifests | Task inventory only |
| `scripts/mcp_lab.py` journals | Lab-generated scenario evidence | Label `lab-generated`, never production |
| `dev/evals` | Deterministic harness navigation fixtures | Not agent traces |
| `scripts/mcp_catalog_diff.py` | Wording/schema comparison | Description-diff aid, not a score |
| Installed `tools/list` | Current tool catalog | Contract check, not a trajectory |

## Inventory first

```sh
python3 .agents/skills/boxweave-duodiscover/scripts/round.py atat-inventory
```

The inventory never returns `SUCCESS`. If authorized evaluated traces are
absent, freeze an `mcp-usability` contract with evaluator `none` and finish
`UNAVAILABLE`.

## If traces later exist

1. Keep only sanitized evaluated traces. Never paste raw private inputs,
   credentials or guest output into GitHub.
2. Label lab-generated journals separately from production traces.
3. Split discovery and hold-out tasks by family. Do not optimize on the
   hold-out set.
4. Hold the caller model, prompt, tools and budget fixed.
5. Compare task success, result quality and refusal/ownership invariants
   before call count, time or tokens.
6. Repeat held-out trials. A single cheaper run is not a gain.
7. Description-only edits and contract-preserving feedback edits are
   separate candidates. Neither may add tool permissions or expand the API
   by default.
8. Cross-client generalization is extra evidence, not a requirement for
   the first path.

A later round may collect controlled lab executions and label them
lab-generated. That still does not authorize an AT-AT product change.
