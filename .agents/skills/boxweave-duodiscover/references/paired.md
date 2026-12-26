# Paired pilot

Before running, publish the SHA-256 of the exact private plan bytes and a sealed task and acceptance manifest. Pin the model version, tool permissions, context, environment and token ceiling. Use separate clean checkouts, randomize arm order, and give both arms the same user goal. Ordinary gets a plain find-and-fix or optimize request without the skill. Duo gets the explicit trigger. The runner's direct evaluation mode belongs to Duo. Hide labels, reference solutions, controls and the other arm's results.

Use 12 task IDs, six bugs and six optimizations across at least three families. Include two clean controls, a fresh non-rename/non-issues task and a costly evaluation. Treat historical successes as calibration. Count a repeated underlying cause once per arm. Keep timeouts and no-change runs. A blinded reviewer assigns canonical root IDs and replays the exact diff on the pinned commit with hidden tests, sibling checks and regression checks. For optimization also require improvement beyond repeated baseline noise with unchanged behavior. Archive wall time, tool calls, model tokens including retries, evaluator time, review time, raw samples and failures. Unblind only after adjudication.

## Input

Plan fields are model and tools (fixed identifiers), budget (positive integer token ceiling per arm per task), tasks (array). Each task has id, sha (40 lowercase hex digits), kind (bug or optimization), family, clean, held_out and expensive. The final three are booleans.

Results are keyed by task ID, then ordinary and duo. Example of one arm, with illustrative values only:

    {"model":"model-version","tools":"toolset-digest","budget":50000,
     "sha":"0123456789abcdef0123456789abcdef01234567",
     "replay":"archive/task01/blind-B","claimed":true,"accepted":true,
     "severe":false,"changed":true,"root":"canonical-cause-1",
     "cost":39000,"review_seconds":115}

Cost means total tokens consumed, including failed attempts. Round review seconds up to a minimum of one. Changed means submitted product diff. Claimed means reported success. Accepted means independently confirmed gain. Severe means serious regression. Supply unique replay references for both arms including abstentions.

    python3 .agents/skills/boxweave-duodiscover/scripts/paired.py plan.json results.json --plan-sha256 "$PUBLISHED_DIGEST"

Exit 2 indicates invalid evidence, 1 misses the target, 0 clears the pilot threshold. Require zero Duo false claims, severe regressions and clean-control changes, no extra aggregate review time, and either two additional unique wins or equal positive yield at least 20% cheaper. Publish per-task outcomes and discordant pairs alongside totals. Inspect all losses. Twelve pairs are exploratory. The scorer cannot verify replay contents, blinding, held-out status or the honesty of cost records. Review those independently before claiming benefit.
