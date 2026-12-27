# Paired pilot

Before running, publish the SHA-256 of the exact private plan bytes and a sealed task and acceptance manifest. Pin the model version, tool permissions, context, environment and token ceiling. Use separate clean checkouts, randomize arm order, and give both arms the same user goal. Ordinary gets a plain find-and-fix or optimize request without the skill. Duo gets the explicit trigger. The runner's direct evaluation mode belongs to Duo. Hide labels, reference solutions, controls and the other arm's results.

Use 12 task IDs, six bugs and six optimizations across at least three families. Include two clean controls, a fresh non-rename/non-issues task and a costly evaluation. Treat historical successes as calibration. Count a repeated underlying cause once per arm. Keep timeouts and no-change runs. A blinded reviewer assigns canonical root IDs and replays the exact diff on the pinned commit with hidden tests, sibling checks and regression checks. For optimization also require improvement beyond repeated baseline noise with unchanged behavior. Archive wall time, tool calls, model tokens including retries, evaluator time, review time, raw samples and failures. Unblind only after adjudication.

## Run a rehearsal before spending 24 runs

Use three fresh task pairs excluded from the pilot. Give two isolated sessions the same permissions, model, background and ceilings. A useful ordinary prompt is “Find and fix a consequential bug or improve a meaningful performance bottleneck in this checkout. Choose the target yourself. Verify behavior and regressions, report costs and uncertainties, and leave the tree unchanged if the evidence is weak.” Give the other session exactly that request with an explicit DuoDiscover invocation. Start it with the bare trigger and deliver the common goal as context. Allow the ordinary agent normal tools, history and testing. Hide prior solutions from both. Measure from first inspection through handoff, including skill reading, retries and setup. Preserve timeouts as losses or abstentions. Do not count a rehearsal toward the pilot.

Before unblinding, ask a reviewer to replay anonymous patches in fresh worktrees and try one behavior that the author's own check misses. Use a separately prepared acceptance manifest. A new finding outside the expected solution deserves the same independent review. For open search, use clean controls only within a well-defined reviewable scope. Do not label an entire live repository defect-free. Record which reader, counterexample or measurement actually changed the decision. If isolation is unavailable, report what is missing and keep the comparison unscored. Isolation is unavailable when a disposable worker can still read a sibling sentinel, a coordinator sentinel or coordinator calibration files. Telling the worker not to read those paths does not make isolation available. Put diagnostic writeups in the pull request comment thread, not in Git.

## Private dispatch and blinded scoring

Use one live bug, one live optimization and one clean control spanning at least two families for the three-pair rehearsal. Set the same fields as for the full plan below. For dispatch also include:

- A private top-level `nonce` of 32 random bytes encoded as 64 lowercase hex digits. Generate once before sealing. Set `acceptance_sha256` to the SHA-256 of the separate hidden acceptance manifest.
- A neutral `goal` per task. Keep the task ID, defect, labels, hidden cases, expected solution and role out of the goal. In an open search specify the same user outcome and scope without naming a target.
- Verify the manifest digest independently before review. With `--acceptance`, preflight checks the manifest bytes, goals, packet fields and workload ceilings. Identical trimmed goals on the same SHA produce indistinguishable worker contexts and are rejected. Use genuinely different scopes. Dispatch checks the packet fields and creates a new private directory. Keep the plan, reviewer material, key and packets outside both worktrees.

```sh
scorer=.agents/skills/boxweave-duodiscover/scripts/paired.py
python3 "$scorer" plan.json --rehearsal --acceptance acceptance.json --preflight
# After the coordinator publishes the digest and secures the independent sessions:
python3 "$scorer" plan.json --rehearsal --acceptance acceptance.json --plan-sha256 "$PUBLISHED_DIGEST" --dispatch private-packets
# Only after the blind reviewer locks all six rows:
python3 "$scorer" plan.json blind.json --rehearsal --acceptance acceptance.json --plan-sha256 "$PUBLISHED_DIGEST" --anonymous
```

The coordinator alone keeps `coordinator.json`. Assign opaque packet filenames in sorted order. Packet format v2 uses HMAC-SHA256 keyed by the private nonce. Generate a fresh nonce with `python3 -c 'import secrets; print(secrets.token_hex(32))'` in the private coordinator environment. Keep the nonce and raw plan private even after publishing the plan digest. Old packet IDs are incompatible. Archive those cohorts as diagnostics and never relabel old judgments as fresh blind evidence. Deliver one packet per isolated session. Give its context first and its request as the user instruction. Each arm gets identical goals and limits. Keep ordinary tools available to both. The coordinator must actually enforce resource ceilings and session separation. Separate checkouts on one shared filesystem are not session separation. The script launches no agents.

The reviewer gets anonymized artifacts keyed by packet stem, without prompts, branch names, method logs or the key. Store the arm object described below under each stem in `blind.json`. Include timeouts and abstentions. Anonymous scoring recomputes the assignment from the sealed plan and requires every stem exactly once. Rehearsal exit 0 means valid reporting only, with `pilot_pass: null`. Review every loss, cost and false claim. For a fresh 12-pair plan omit `--rehearsal` throughout. Never pool the two stages.

## Input

Plan fields are model, tools and environment (fixed identifiers covering the runner image and shared context), budget (positive integer token ceiling per arm per task), wall_limit (positive integer seconds per arm per task), tasks (array). Each task has id, sha (40 lowercase hex digits), kind (bug or optimization), family, clean, held_out and expensive. The final three are booleans.

Preflight the private plan before publishing its digest. The output contains the digest and budget ceilings, without task contents. Without the manifest, `sealed_inputs_checked: false` means a budget estimate only. Require true before dispatch. Pass the identical nonempty manifest file at dispatch and anonymous scoring. Digest equality does not verify whether the tests are sound. Seal the hidden acceptance manifest separately and bind its digest in the private plan. Preflight cannot check independence or grant a pass.

    python3 .agents/skills/boxweave-duodiscover/scripts/paired.py plan.json --acceptance acceptance.json --preflight

Results are keyed by task ID, then ordinary and duo. Example of one arm, with illustrative values only:

    {"model":"model-version","tools":"toolset-digest","budget":50000,
     "environment":"image-and-context-id","wall_limit":1800,
     "wall_seconds":735,"tool_calls":36,
     "sha":"0123456789abcdef0123456789abcdef01234567",
     "replay":"archive/task01/blind-B","claimed":true,"accepted":true,
     "severe":false,"changed":true,"root":"canonical-cause-1",
     "cost":39000,"review_seconds":115}

Use whole seconds rounded up, with a minimum of one. Include all tool calls. Missing environment, elapsed time or call counts invalidate a comparison. Do not invent values for old runs. Cost means total tokens consumed, including failed attempts. Round review seconds up to a minimum of one. Changed means submitted product diff. Claimed means reported success. Accepted means independently confirmed gain. Severe means serious regression. Supply unique replay references for both arms including abstentions.

    python3 .agents/skills/boxweave-duodiscover/scripts/paired.py plan.json blind.json --acceptance acceptance.json --anonymous --plan-sha256 "$PUBLISHED_DIGEST"

Named input without `--anonymous` produces `NAMED_DIAGNOSTIC` with a null `pilot_pass`. Its exit code and `threshold_met` describe arithmetic only. The Python `score()` function also computes arithmetic only. A pilot report requires `stage=BLIND_PILOT`, verified isolation, locked judgments and independent audit. Do not use exit zero alone.

Exit 2 indicates invalid evidence, 1 misses the target, 0 clears the pilot threshold. Require zero Duo false claims, severe regressions and clean-control changes, no extra aggregate review time, and either two additional unique wins or equal positive yield at least 20% cheaper. Publish per-task outcomes and discordant pairs alongside totals. Inspect all losses and the aggregate wall-time difference. The 20% rule concerns tokens. A token saving alone does not establish lower latency. The per-task new_root field tracks the first occurrence in plan order. Twelve pairs are exploratory. The scorer cannot verify replay contents, blinding, held-out status or the honesty of cost records. Review those independently before claiming benefit.
