# DuoDiscover field guide for BoxWeave

Use this offline when deciding **what to measure, which edits deserve a full run, and when to stop**. The [skill](../SKILL.md) governs invocation. Reading this guide starts no round and grants no authority. For the worked decision procedure, jump to [BoxWeave practice](#boxweave-practice).

Source record — Shubham Agarwal et al., *DuoDiscover: Scaling Autonomous Discovery Beyond the Evaluation Bottleneck*, arXiv:2610.17184v1, 12 October 2026. [Record](https://arxiv.org/abs/2610.17184v1) · [fixed PDF](https://arxiv.org/pdf/2610.17184v1) · [HTML](https://arxiv.org/html/2610.17184v1) · [source license](https://creativecommons.org/licenses/by-nc-nd/4.0/).

[Offline original PDF](duodiscover-original.pdf) — unmodified arXiv v1 by the authors credited above, distributed under [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/). The paper retains its own license. SHA-256 `7e2f3b23b12b5673ed51eebc105672b0e9ebc661e6c39293b764b0a55c6bc80b`.

This is an independent engineering guide with a visual index and selected data. Consult the fixed PDF for exact language, full data and bibliography. Page numbers are one-based. The index follows **physical PDF placement**, including floats that precede their discussion. All illustrations are described in text. Results belong to the authors' experiments. None are BoxWeave performance claims.

## Reading map

| PDF pages | Look here for | Review question |
| --- | --- | --- |
| 1–4 | [Search design](#search-design) | What can the worker change and who decides whether it helped? |
| 5–11 | [Experiments](#experiments) | Which denominator, budget and population produced this number? |
| 12–20 | [Methods and comparisons](#methods-and-comparisons) | Is the ranking trustworthy? |
| 21–28 | [Workloads and cases](#workloads-and-cases) | What did the aggregate hide? |
| 29–35 | [Scaling and reliability](#scaling-and-reliability) | Is another worker or another measurement worth its cost? |

## Search design

### Page 1 · Abstract and overview

**Figure 1 (p. 1)** — Three panels, left to right.

- A worker trades edits for cheap scores inside the upper loop. Below it, a full run feeds a test that can switch the cheap measure on or off. Read the return arrow as permission to keep using that measure.
- The two staircases plot improvement against hours on vLLM. Blue ends at 1.92× and red at 1.07×. Flat spans show no new best result. They reveal nothing about how many edits failed.
- Five horizontal bars partition 235 kernels by finishing place. Blue, green, orange and gray mean first, second, third and lower. In the first row, 121 + 61 + 30 = 212 top-three finishes. The remaining 23 matter when choosing a particular kernel.

### Pages 2–4 · §§1–2.4

In a slow test environment, candidate production can outrun the ability to score candidates. Separate four decisions before selecting tools.

| Quantity | Meaning | BoxWeave review question |
| --- | --- | --- |
| x₀, x | Initial and proposed program states | Can another reviewer reconstruct both exactly? |
| f | Full objective with an invalid outcome for unacceptable states | What observable result would justify shipping? |
| T, w | Editable region and estimated contribution | Would eliminating all its cost move the user metric appreciably? |
| g, r | Local ranking signal and full cost divided by local cost | Does it order nearby edits correctly and save enough time? |

**Figure 2 (p. 3)** — The left edge separates source from the full evaluator. At center, A and C contribute to D, B is crossed out and E receives guidance. The magnified worker at right pairs a region with a measuring script. Edits circulate through the upper path in seconds. The lower path takes hours in the illustration and sends evidence back to the ranking check. Only confirmed changes reach the code at far right.

A practical reading of §§2.1–2.4 follows. Hold the outcome fixed while investigating implementation regions. Different regions can warrant different measuring scripts. A worker can discard a local idea cheaply. A coordinator can stop redundant exploration, share a confirmed starting state or combine two promising changes. Recheck the combination because both changes may remove the same work. A single worker can use this discipline sequentially.

## Experiments

### Pages 5–8 · §§3–3.2

**Table 1 (p. 6)** — Six score columns use different units. FormulaCode and SWE-fficiency report 2.156× and 15.02×. SOL-Exec reports 79.74% of a hardware ceiling. FA4 reports an 11.97% improvement. JAXBench and TPU-Inference report 4.62× and 2.68× against different reference implementations. Never average this row. Check the longer budgets for long FormulaCode tasks and TPU-Inference before comparing cost.

**Figure 3 (p. 7)** — Four time plots share a speedup axis concept. Thick blue and red steps compare the methods. Thin dashed traces separate individual objectives where present.

| Panel | Hours shown | Blue / red endpoints | What to inspect |
| --- | ---: | --- | --- |
| vLLM | 20 | 1.92× / 1.07× | Latency and throughput move by very different amounts. |
| FreeToken | 20 | 1.44× / 1.05× | Batch 8 separates early from batch 1. |
| SQLite | 10 | 1.38× / 1.12× | Several successive gains contribute. |
| zstd | 10 | 1.16× / 1.05× | The gain measures an instruction ratio. |

**Table 2 (p. 8)** — DPC4 separates full bandwidth, limited bandwidth and multicore mixes. Overall gains of 6.31%, 3.82% and 3.52% correspond to DuoDiscover, ArchAgent v2 and BertiGO. The ratio 6.31 / 3.82 compares improvements. It is not a 1.65× processor speedup.

### Pages 8–11 · §§4–6

**Table 3 (p. 9)** — For repository tasks the reported full/local times are 15 min / 40 s. For kernels they are 14 min / 16 s. The corresponding rank statistics are 0.66 and 0.76. A fast timer can still favor the wrong patch.

**Figure 4 (p. 9)** — Three blue/red stair plots show the best mean hardware utilization on 50 kernels. The horizontal guide sits at the red endpoint of 69.12%. The intersections describe the same milestone in three currencies, 2.8 hours, about 0.93 million generated tokens and 13 full evaluations. The blue endpoint is 80.80%. The last two horizontal scales are logarithmic. Do not substitute this subset for the 235-kernel leaderboard.

**Table 4 (p. 10)** — In the incremental comparison, untested local measures bring the repository score down from 12.71× to 10.33×. Adding a fidelity check brings it to 13.25×. Joint selection and coordination take it to 13.76× and 14.93×. This is a reason to test the ranking before spending a whole budget following it.

**Table 5 (p. 10)** — Removing combination gives 76.38% on the kernel subset. Removing transfer gives 13.92× on the repository subset. These are separate removals from the full system. Their effects cannot be summed.

**Table 6 (p. 10)** — The comparison repeats across two agent backbones. When evaluating a BoxWeave workflow change, keep model, context, time and access constant first. Change the model in a separate comparison.

The related-work discussion on pp. 10–11 places the method alongside code search and alternative evaluation strategies. The closing limitations on p. 11 are a useful stop rule. Calibration can consume the entire benefit on short runs. Direct measurement remains available. Acknowledgments follow on p. 11. References occupy pp. 12–16.

## Methods and comparisons

### Pages 17–18 · Appendix A

**Table 7 (p. 17)** — The notation connects state, target, full and local scores, cost and rank agreement. Keep score direction explicit. Lower latency and higher throughput point in opposite directions.

**Table 8 (p. 18)** — This table appears before the end of A.1. Read it with Appendix B. A true vLLM evaluation takes roughly 85 minutes in this setup, compared with about 10 minutes for SQLite. These times describe the authors' tasks, not the cost of running a BoxWeave test.

#### A.1 · How to audit a ranking

1. Group repeats by identical program content. The paper estimates relative noise from within-state log-score residuals, using a 95% upper confidence bound on their standard deviation. No repeated state means unknown noise.
2. For positive true scores a and b, compare their separation to their own mean. Use the larger of 1% and twice the estimated relative noise as the relative threshold. Exclude unresolved pairs and local ties.
3. Count agreeing and disagreeing orderings C and D. Compute τ = (C − D) / (C + D). An empty denominator is inconclusive. Shuffle local scores across states and repeat the restricted calculation for a one-sided significance test.
4. Look for at least six distinct resolved states, τ ≥ 0.5 and significance at α = 0.05. Six pairs can come from only four states. Do not count those as six states.
5. Reassess as full results arrive. With sufficient evidence, a rank statistic below the threshold invalidates the measure. Significant reversal calls for a different measure. Discard unsupported predictions and keep independently verified results.

**Worked audit, invented numbers.** With 2% estimated noise, the threshold is 4%. For 100 and 103 ms the gap is 3 ms and the threshold is 4.06 ms. Exclude that comparison. For 100 and 110 ms the gap is 10 ms and the threshold is 4.2 ms. Include it if the proxy does not tie. This single comparison cannot validate a proxy. An implementation using one absolute cutoff for all pairs can disagree at both ends of the range.

### Pages 18–20 · Appendices B and C.1–C.2

**Table 9 (p. 19)** — Check which comparator actually ran on each workload and which configuration it used. An absent entry supplies no evidence of a loss.

**Table 10 (p. 20)** — FormulaCode's 25 rows separate task-level outcomes. A geometric mean across workloads can conceal a loss in a frequently used case. For BoxWeave, identify required scenarios before comparing aggregates. The following SWE-fficiency discussion also makes a useful distinction between checking repository correctness and timing the selected workload.

## Workloads and cases

### Pages 21–23 · Appendix C.3–C.6

**Figure 5 (p. 21)** — The expanded leaderboard adds mean SOL to the right of the stacked placements from Figure 1. In row order the means are 79.74%, 78.95%, 76.59%, 74.01% and 76.01%. The last two rows show why placement counts and mean utilization can disagree.

**Table 11 (p. 21)** — The aggregate for Flash Attention 4 covers 24 configurations. Use the next plot to check whether the aggregate represents the particular shape you care about.

**Figure 6 (p. 22)** — A two-by-three grid. Read columns as MHA, GQA4 and GQA8. The top row disables causal masking and the bottom enables it. Each group moves through 4K, 8K, 16K and 32K sequence lengths. The black zero line is FA4. Red, orange, green, cyan and dark blue denote cuDNN, AVO, KDA, Claude Code and DuoDiscover. Some red bars dip below zero. The tallest dark blue bar is at 4K in causal GQA4. Green exceeds dark blue at 8K in noncausal MHA. One overall winner need not win every shape.

**Figure 7 (p. 23)** — Seven grouped bar charts, read across and then down. The upper row covers MLA, its sliding-window variant and sparse MLA. The middle row covers masked dense MLA and two stream-index top-k kernels. Kimi Delta Attention sits at lower left. Red, orange, green and blue represent OpenEvolve, PerfAgent, Claude Code and DuoDiscover. The horizontal reference is 1× Pallas. Read each vertical scale separately. In the center panel, configuration 4 towers over its neighbors. At middle right, the orange bar leads on configuration 8.

### Pages 23–28 · Appendix D

**Figure 8 (p. 24)** — The enlarged vLLM and FreeToken histories annotate discovery with triangles, qualification with diamonds, confirmed gains with circles, rejected edits with crosses and combinations with stars. At left, first-token, p99, power and throughput factors finish at 3.61×, 2.94×, 1.27× and 1.01×. At right, the batch factors finish at 1.76× and 1.17×. Rejections visible on plateaus are evidence of attempted work. Record them even when the best line is flat.

**Table 12 (p. 25)** — Separate follow-up measurements isolate vLLM behavior under different loads. For example, power at matched throughput and latency under contention answer different questions. Do not multiply these rows to reconstruct the plot.

**Table 13 (p. 26)** — FreeToken decode rates in tokens per second move from 6.75 to 7.9 at batch 1 and 10.10 to 17.8 at batch 8. Comparing a baseline at one batch with a candidate at the other would conflate batching and implementation.

**Figure 9 (p. 27)** — The event symbols return on SQLite at left and zstd at right. Against the same ten-hour horizontal extent, the vertical scales differ. SQLite accumulates multiple early steps and later combines edits. The final zstd step bears a star. Compare the ratios in Figure 3 rather than the visual height of the stairs.

Use the five case studies as prompts for independent review.

| Section | Case | Question to ask about a new experiment |
| --- | --- | --- |
| D.1 | vLLM | Did a scheduling change help one client by delaying another? |
| D.2 | FreeToken | Is output preserved across batch sizes and dispatch paths? |
| D.3 | SQLite | Does a local query still represent the broader workload and its semantics? |
| D.4 | zstd | If exact output matters, did we compare the bytes as well as elapsed time? |
| D.5 | Prefetching | Would a small trace sample miss contention when several cores compete? |

## Scaling and reliability

### Pages 29–30 · Appendix E

**Table 14 (p. 29)** — The per-target and single-evaluator strategies have different validation denominators. The kernel scores are 80.80% and 71.36%. A reduced workload can reorder the cost shares of two regions. Use the full task to compare changes across regions.

**Figure 10 (p. 29)** — Four curves show 8 and 16 workers for each method over eight hours. The dotted levels are each method's own four-worker result. Open circles mark crossing times. Blue and cyan reach 80.80% in 3.4 and 5.0 hours. Red and orange reach 69.12% in 5.4 and 5.9 hours. These are two different thresholds.

**Figure 11 (p. 30)** — The horizontal positions double from 1 to 16 agents. At a fixed eight hours, the blue line rises from 70.26% to 85.96%, the red from 66.47% to 72.20%. The last blue segment flattens. Equal wall time says little about equal total cost.

### Pages 30–35 · Appendix F

**Figure 12 (p. 31)** — Two scatterplots on a 15-kernel subset. Left, full minutes against proxy seconds with diagonal 1×, 10× and 100× guides. Lower points at the same horizontal position are cheaper. Right, normalized true and local ranks. Tight clustering around the ascending diagonal means better agreement. Blue profiling, orange reduced inputs, green selected tests and red static models show τ values of 0.82, 0.78, 0.69 and 0.54 respectively. The red scatter illustrates the risk of buying speed with lost discrimination.

**Table 15 (p. 32)** — Distinguish frequency of use, time savings and validation rates by kind. A common proxy in one population may be rare in another.

**Table 16 (p. 32)** — On the analysis subsets the authors report 358 scored candidates and 59 true runs per repository task on average, versus 285 and 54 per kernel. Count screened ideas and verified gains separately.

**Table 17 (p. 33)** — The example API totals of $375 and $309 include generation, cache reads and cache writes. Evaluation hardware is excluded. Use actual contemporary costs for planning.

F.4 on pp. 33–34 moves through a mixture-of-experts forward pass, rotary grouped-query attention, matrix multiplication and a SciPy FFT. For a local analogue, ask which input shapes, sparsity regimes or size boundaries change the branch being executed. Include at least one such boundary when it matters.

**Table 18 (p. 35)** — F.5 examines missing or misleading proxies, measurement noise, significance settings and repeated seeds. The recurrence figures of 78% for kernels and 81% for repository tasks mean the gain appeared in at least two of three runs. They are not a probability that a new patch is correct.

## BoxWeave practice

The remainder is local engineering guidance. The paper assumes an objective. A bare BoxWeave request delegates an earlier choice to the agent. The agent must explain why a particular user outcome deserves attention. A repair may have a binary outcome. Neither autonomous repository triage nor a repair verdict follows from a kernel leaderboard.

### Decide before editing

1. Read the current revision and previous handoff. Check whether evidence is still relevant, whether another PR already covers the lead and whether the required environment is available. Compare a few opportunities by impact, recurrence, risk and cost to verify. State why the strongest alternative lost.
2. Define one observable result. For a durable operation, distinguish admission latency from time to the requested state. For a bug, identify the exact wrong behavior. Preserve unknown and refusal outcomes. Use only the evidence tier you can actually support.
3. Freeze the input distribution, expected output, allowed files, evaluator identity, budget, stop conditions and regression limits. Preserve the evaluator outside candidate control. If the metric needs revision, restart the comparison and explain why.
4. Measure the baseline. If a region accounts for 5% of end-to-end latency, even removing its cost entirely gives at most 1 / 0.95 ≈ 1.053× under the serial, fixed-work assumption. Check overlap and waiting before applying this bound to concurrent work.

### Choose the least expensive credible experiment

| Situation | Useful next action | What would disqualify the result? |
| --- | --- | --- |
| Deterministic defect | Reproduce the specific failure and replay the same check on the patch. | Baseline failed to build, the test selected nothing, or the intended assertion never ran. |
| Cheap full measurement | Measure the operation directly on clean baseline and candidate states. | A test package timer substitutes for the operation, or correctness fails. |
| Expensive full measurement | Profile, choose a region, build a local check and compare rankings against full runs. | The sample drops the slow path, the proxy drifts or a different patch was confirmed. |
| Required lab unavailable | Record the missing prerequisite. Consider an independent feasible opportunity before freezing. | Reporting a source result as installed behavior. |

**Example budget, not a default.** Suppose a true run costs 90 seconds and a local check costs 5 seconds. With 600 seconds left, holding back 180 seconds for a fresh final pair leaves 420. Six new true runs alone would cost 540. A proxy that needs six new states cannot qualify in that budget. Reuse comparable recorded states only when their identities and conditions match. Otherwise use direct checks or stop with an explicit limitation.

### Search, confirm and hand off

- Start with a falsifiable prediction. If the first edit fails, explain whether the hypothesis, implementation or measurement was wrong. Try a materially different idea when evidence and budget support it. An unavailable lab and a rejected patch are different outcomes.
- Keep the full evaluator responsible for measured results. Link a local score to the same actual program state as the full result. A patch label or a copied summary alone cannot establish that link.
- On a performance path require correct behavior on both sides. Retest the nominated diff and a fresh baseline under comparable conditions. A regression, a result indistinguishable from noise and an invalid run need separate explanations. On a repair path verify the intended failure disappears without weakening surrounding checks.
- If a change makes a local metric look better, ask what disappeared. For example, deleting a post-I/O consistency read can make a benchmark faster while hiding an intervening state change. Exercise that interleaving before considering a win. This example does not select a default optimization target.
- Save enough evidence to reproduce the decision. Another round should learn what would change the conclusion. A new identifier by itself adds no knowledge.

### Minimal handoff example

This is a fictional rejected experiment, not evidence about the current tree.

| Field | Example |
| --- | --- |
| Problem and tier | Source reconciliation repeatedly visits an unchanged list. |
| Hypothesis | A per-call index could remove repeated scans. |
| Frozen check | Compare full output including ambiguous ownership, missing entries and ordering. |
| Observation | The index kept only the last duplicate. The reference reported ambiguity. |
| Decision | Reject regardless of speed. Do not promote or reuse its timing as a correct state. |
| Next lead | Preserve duplicate groups, then profile the allocation cost on small inputs. |

In an actual handoff add the baseline SHA, evaluator and patch identities, exact commands, raw observations, budget spent, evidence location and conditions for retry. Follow the current [repository instructions](../../../../AGENTS.md) and [skill](../SKILL.md) for permissions and workflow.

## Verification record

The visual index uses PDF v1 pages 1, 3, 7, 9, 21, 22, 23, 24, 27, 29, 30 and 31 for Figures 1–12 respectively. Each was checked against the rendered page. The 12 figure and 18 table entries follow PDF caption order. Values in the index are selected labels or reported results. Unlabeled points were not digitized. The worked arithmetic and hypothetical handoff are local examples. No benchmark was rerun to reproduce the paper.
