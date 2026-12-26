# Paired pilot

Before running, publish the SHA-256 of the exact private plan bytes and a sealed task and acceptance manifest. Pin the model version, tool permissions, context, environment and token ceiling. Use separate clean checkouts, randomize arm order, and give both arms the same user goal. Ordinary gets a plain find-and-fix or optimize request without the skill. Duo gets the explicit trigger. The runner's direct evaluation mode belongs to Duo. Hide labels, reference solutions, controls and the other arm's results.

Use 12 task IDs, six bugs and six optimizations across at least three families. Include two clean controls, a fresh non-rename/non-issues task and a costly evaluation. Treat historical successes as calibration. Count a repeated underlying cause once per arm. Keep timeouts and no-change runs. A blinded reviewer assigns canonical root IDs and replays the exact diff on the pinned commit with hidden tests, sibling checks and regression checks. For optimization also require improvement beyond repeated baseline noise with unchanged behavior. Archive wall time, tool calls, model tokens including retries, evaluator time, review time, raw samples and failures. Unblind only after adjudication.

## Run a rehearsal before spending 24 runs

First use a fresh out-of-sample checkout excluded from the pilot. Give two isolated sessions the same permissions, model, background and ceilings. A useful ordinary prompt is “Find and fix a consequential bug or improve a meaningful performance bottleneck in this checkout. Choose the target yourself. Verify behavior and regressions, report costs and uncertainties, and leave the tree unchanged if the evidence is weak.” Give the other session exactly that request with an explicit DuoDiscover invocation. Start it with the bare trigger and deliver the common goal as context. Allow the ordinary agent normal tools, history and testing. Hide prior solutions from both. Measure from first inspection through handoff, including skill reading, retries and setup. Preserve timeouts as losses or abstentions. Do not count a rehearsal toward the pilot.

Before unblinding, ask a reviewer to replay anonymous patches in fresh worktrees and try one behavior that the author's own check misses. Use a separately prepared acceptance manifest. A new finding outside the expected solution deserves the same independent review. For open search, use clean controls only within a well-defined reviewable scope. Do not label an entire live repository defect-free. Record which reader, counterexample or measurement actually changed the decision. If isolation is unavailable, report what is missing and keep the comparison unscored.

## Input

Plan fields are model, tools and environment (fixed identifiers covering the runner image and shared context), budget (positive integer token ceiling per arm per task), wall_limit (positive integer seconds per arm per task), tasks (array). Each task has id, sha (40 lowercase hex digits), kind (bug or optimization), family, clean, held_out and expensive. The final three are booleans.

Preflight the private plan before publishing its digest. The output contains the digest and budget ceilings, without task contents. Seal the hidden acceptance manifest separately and bind its digest in the private plan. Preflight cannot check independence or grant a pass.

    python3 .agents/skills/boxweave-duodiscover/scripts/paired.py plan.json --preflight

Results are keyed by task ID, then ordinary and duo. Example of one arm, with illustrative values only:

    {"model":"model-version","tools":"toolset-digest","budget":50000,
     "environment":"image-and-context-id","wall_limit":1800,
     "wall_seconds":735,"tool_calls":36,
     "sha":"0123456789abcdef0123456789abcdef01234567",
     "replay":"archive/task01/blind-B","claimed":true,"accepted":true,
     "severe":false,"changed":true,"root":"canonical-cause-1",
     "cost":39000,"review_seconds":115}

Use whole seconds rounded up, with a minimum of one. Include all tool calls. Missing environment, elapsed time or call counts invalidate a comparison. Do not invent values for old runs. Cost means total tokens consumed, including failed attempts. Round review seconds up to a minimum of one. Changed means submitted product diff. Claimed means reported success. Accepted means independently confirmed gain. Severe means serious regression. Supply unique replay references for both arms including abstentions.

    python3 .agents/skills/boxweave-duodiscover/scripts/paired.py plan.json results.json --plan-sha256 "$PUBLISHED_DIGEST"

Exit 2 indicates invalid evidence, 1 misses the target, 0 clears the pilot threshold. Require zero Duo false claims, severe regressions and clean-control changes, no extra aggregate review time, and either two additional unique wins or equal positive yield at least 20% cheaper. Publish per-task outcomes and discordant pairs alongside totals. Inspect all losses and the aggregate wall-time difference. The 20% rule concerns tokens. A token saving alone does not establish lower latency. The per-task new_root field tracks the first occurrence in plan order. Twelve pairs are exploratory. The scorer cannot verify replay contents, blinding, held-out status or the honesty of cost records. Review those independently before claiming benefit.
