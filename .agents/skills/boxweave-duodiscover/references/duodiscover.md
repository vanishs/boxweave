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

## Word-level concordance

The explanations are editorial. Use the source locations to read the actual text. Each location is one-based and resets at each page. For example, `P01.B02-02.W002-009` identifies the eight title words on page 1. B means PDF text block and W means extracted word position. The full-page rows include headers, footers, references, labels and captions. Figure spans include their captions. For plots, PDF extraction order can differ from the visual left-to-right order.

From this directory, with Python and PyMuPDF 1.26.6 available, run the optional [local reader](source_reader.py). It reads only the adjacent PDF and this guide. No network, installation or execution is part of a normal optimization round.

```sh
python3 source_reader.py
python3 source_reader.py --paired
python3 source_reader.py P01.B02-02.W002-009
python3 source_reader.py P01.B02-02.W002-009 --word 2
```

The first command audits the map. The second emits a full local Markdown reading view with the source text of all 35 pages, labeled blocks and separate image and table notes at each page end. Keep it local with the licensed PDF. The third prints just the selected passage. The fourth locates one word and prints its PDF bounding box in points from the top left. Copy any location below to select a different passage. If a viewer ignores page fragments, open the local PDF at the stated page.

**Reading exceptions.** A word position is a PDF extraction unit, so line-end hyphenation, ligatures and detached math symbols can affect counts. At P17 B15 the opening and closing braces appear as \x08 and \t in the extracted text. The reader prints them as visible escapes. The word API skips the first code and treats the second as whitespace. Use the typeset equation below for the corresponding symbols. On pp. 29–30 the plotted worker count is N and on p. 31 the correlation is τ, regardless of font encoding. The small loop inside Figure 1 contains raster lettering. Its arrows and meanings are described separately. Pixel-only marks have no word IDs.

### Complete page map

| PDF | Source span | Contents in page order |
| ---: | --- | --- |
| [1](duodiscover-original.pdf#page=1) | `P01.B01-37.W001-498` | Title, authors, abstract and Figure 1 |
| [2](duodiscover-original.pdf#page=2) | `P02.B01-07.W001-609` | §1 · Motivation and overview |
| [3](duodiscover-original.pdf#page=3) | `P03.B01-36.W001-540` | Figure 2 and §§2.1–2.2 · Objective and target |
| [4](duodiscover-original.pdf#page=4) | `P04.B01-11.W001-716` | §§2.2–2.4 · Cost, coordination and fidelity |
| [5](duodiscover-original.pdf#page=5) | `P05.B01-12.W001-606` | §2.4 closes, §3 setup and §3.1 FormulaCode |
| [6](duodiscover-original.pdf#page=6) | `P06.B01-13.W001-611` | Table 1 and suite results |
| [7](duodiscover-original.pdf#page=7) | `P07.B01-41.W001-525` | Figure 3 and start of §3.2 |
| [8](duodiscover-original.pdf#page=8) | `P08.B01-12.W001-588` | Systems, Table 2, architecture and §4 |
| [9](duodiscover-original.pdf#page=9) | `P09.B01-39.W001-555` | Table 3, Figure 4 and analysis |
| [10](duodiscover-original.pdf#page=10) | `P10.B01-18.W001-517` | Tables 4–6 and §5 |
| [11](duodiscover-original.pdf#page=11) | `P11.B01-11.W001-523` | End of §5, §6, limitations and acknowledgments |
| [12](duodiscover-original.pdf#page=12) | `P12.B01-04.W001-541` | References · first page |
| [13](duodiscover-original.pdf#page=13) | `P13.B01-03.W001-499` | References · continuation |
| [14](duodiscover-original.pdf#page=14) | `P14.B01-03.W001-559` | References · continuation |
| [15](duodiscover-original.pdf#page=15) | `P15.B01-03.W001-482` | References · continuation |
| [16](duodiscover-original.pdf#page=16) | `P16.B01-03.W001-362` | References · final page |
| [17](duodiscover-original.pdf#page=17) | `P17.B01-19.W001-557` | A, Table 7, A.1 and equation (1) |
| [18](duodiscover-original.pdf#page=18) | `P18.B01-12.W001-644` | Table 8, end of A.1, B and B.1 |
| [19](duodiscover-original.pdf#page=19) | `P19.B01-17.W001-556` | Table 9, budgets and B.2 |
| [20](duodiscover-original.pdf#page=20) | `P20.B01-12.W001-355` | Table 10 and C.1–C.2 |
| [21](duodiscover-original.pdf#page=21) | `P21.B01-37.W001-355` | Figure 5, Table 11 and C.3–C.5 |
| [22](duodiscover-original.pdf#page=22) | `P22.B01-28.W001-378` | Figure 6, end of C.5 and C.6 |
| [23](duodiscover-original.pdf#page=23) | `P23.B01-50.W001-314` | Figure 7, end of C.6, D and D.1 |
| [24](duodiscover-original.pdf#page=24) | `P24.B01-29.W001-597` | Figure 8 and D.1 search |
| [25](duodiscover-original.pdf#page=25) | `P25.B01-10.W001-675` | Table 12, D.1 solution and D.2 |
| [26](duodiscover-original.pdf#page=26) | `P26.B01-08.W001-678` | Table 13, D.2 and D.3 |
| [27](duodiscover-original.pdf#page=27) | `P27.B01-22.W001-543` | Figure 9 and D.3 results |
| [28](duodiscover-original.pdf#page=28) | `P28.B01-06.W001-697` | D.4 and D.5 |
| [29](duodiscover-original.pdf#page=29) | `P29.B01-22.W001-531` | Table 14, Figure 10, end of D.5, E and E.1 |
| [30](duodiscover-original.pdf#page=30) | `P30.B01-18.W001-574` | E.1–E.3, Figure 11, F and F.1 |
| [31](duodiscover-original.pdf#page=31) | `P31.B01-28.W001-542` | Figure 12, F.1 and F.2 |
| [32](duodiscover-original.pdf#page=32) | `P32.B01-16.W001-604` | Tables 15–16 and F.2 |
| [33](duodiscover-original.pdf#page=33) | `P33.B01-15.W001-566` | Table 17, F.2–F.4 |
| [34](duodiscover-original.pdf#page=34) | `P34.B01-09.W001-548` | F.4 · Four examples |
| [35](duodiscover-original.pdf#page=35) | `P35.B01-10.W001-408` | Table 18 and F.5 |

- **Abstract** · `P01.B05-05.W073-361`
- **Motivation** · `P02.B02-06.W009-608`
- **State and true objective** · `P03.B31-32.W208-361`
- **Worker and target** · `P03.B33-35.W362-539`
- **Cost and target share** · `P04.B02-04.W009-314`
- **Two loops and coordination** · `P04.B05-07.W315-568`
- **Fidelity, first part** · `P04.B08-10.W569-715`
- **Fidelity, continuation** · `P05.B02-02.W009-101`
- **Experimental setup** · `P05.B03-07.W102-447`
- **Search efficiency and ablation discussion** · `P09.B35-38.W160-554`
- **Limitations** · `P11.B08-08.W440-496`
- **Pair selection and noise** · `P17.B12-18.W266-556`
- **Permutation test and invalidation** · `P18.B05-06.W267-514`
- **vLLM search** · `P24.B28-28.W203-596`
- **FreeToken results** · `P26.B05-05.W053-647`
- **SQLite continuation** · `P27.B21-21.W137-542`
- **zstd** · `P28.B02-03.W009-397`
- **Prefetching setup** · `P28.B04-05.W398-696`
- **Prefetching continuation** · `P29.B17-17.W133-439`
- **Fleet sizes and crossing times** · `P30.B11-13.W164-446`
- **Selection effects** · `P31.B23-24.W131-336`
- **Search behavior** · `P32.B12-15.W276-603`
- **API cost discussion** · `P33.B08-10.W167-401`
- **Worked kernel and FFT cases** · `P34.B02-08.W009-547`
- **Robustness** · `P35.B05-09.W165-407`

## Search design

### Page 1 · Abstract and overview

**Figure 1 (p. 1)** — **Original image** · Caption B35 · [PDF p. 1](duodiscover-original.pdf#page=1) · `P01.B06-35.W362-487`

**Bottom, below the abstract.** Three panels run left to right. Panel (a) contains raster lettering. Panel (b) plots gain over the base against 0–20 hours of search. Panel (c) groups the same 235 SOL-Exec B200 kernels by placement for each method.

- **(a) The DuoDiscover loop.** In the orange fast inner loop (seconds), the worker sends an edit right to the cheap yardstick and receives a score back. In the green orchestrator-driven slow outer loop (hours), the worker sends a gain down for confirmation. True evaluation sends the true score right to the fidelity test. The arrow back up can validate or invalidate the yardstick.
- **(b) vLLM speedup.** Both curves start at 1×. The blue DuoDiscover trace briefly steps down before ending at 1.92×. The red Claude Code trace ends at 1.07×. A flat stretch tells us only that the displayed gain did not change.
- **(c) SOL-Exec B200 kernels.** Read the four segments in finish order, from blue through green and orange to gray. The first row has 121 + 61 + 30 = 212 top-three finishes and 23 outside the top three. The [shared counts](#placement-counts) below cover this panel and Figure 5. Only the latter prints mean SOL.

### Pages 2–4 · §§1–2.4

In a slow test environment, candidate production can outrun the ability to score candidates. Separate four decisions before selecting tools.

| Quantity | Meaning | BoxWeave review question |
| --- | --- | --- |
| x₀, x | Initial and proposed program states | Can another reviewer reconstruct both exactly? |
| f | Full objective with an invalid outcome for unacceptable states | What observable result would justify shipping? |
| T, w | Editable region and estimated contribution | Would eliminating all its cost move the user metric appreciably? |
| g, r | Local ranking signal and full cost divided by local cost | Does it order nearby edits correctly and save enough time? |

**Figure 2 (p. 3)** — **Original image** · Caption B28 · [PDF p. 3](duodiscover-original.pdf#page=3) · `P03.B02-28.W009-143`

**Top, immediately before §2.** The left edge shows Codebase above, a person icon, and True Evaluation below. Agents A, B and C each hold a copy of the codebase. The orchestrator marks B with a red cross under (a) Terminates, forms Agent D under (b) Combines A and C, and briefs Agent E under (c) Briefs. Follow the enlargement from C to the right. The green exit arrow marked confirmed gains reaches Optimized Code.

Inside the enlarged worker, a copy of the code leads to a target and a yardstick. In the fast inner loop (seconds) edits move right and scores return left. The slow outer loop (hours) sends a proposed gain down for true evaluation, then the true score right to the fidelity test. Its upward arrow can validate or invalidate the local measure.

A practical reading of §§2.1–2.4 follows. Hold the outcome fixed while investigating implementation regions. Different regions can warrant different measuring scripts. A worker can discard a local idea cheaply. A coordinator can stop redundant exploration, share a confirmed starting state or combine two promising changes. Recheck the combination because both changes may remove the same work. A single worker can use this discipline sequentially.

## Experiments

### Pages 5–8 · §§3–3.2

**Table 1 (p. 6)** — **Original table** · Caption B02 · [PDF p. 6](duodiscover-original.pdf#page=6) · `P06.B02-06.W009-129`

Six score columns use different units. FormulaCode and SWE-fficiency report 2.156× and 15.02×. SOL-Exec reports 79.74% of a hardware ceiling. FA4 reports an 11.97% improvement. JAXBench and TPU-Inference report 4.62× and 2.68× against different reference implementations. Never average this row. Check the longer budgets for long FormulaCode tasks and TPU-Inference before comparing cost.

**Figure 3 (p. 7)** — **Original image** · Caption B34 · [PDF p. 7](duodiscover-original.pdf#page=7) · `P07.B02-34.W009-120`

**Top, before the remaining §3.1 results.** The legend is above the panels: DuoDiscover in solid blue, Claude Code in solid red, and DuoDiscover single objective as a dashed line. The first two clocks step by four hours and the last two by two hours. The solid traces are aggregate histories. Dashed lines decompose the first two workloads. SQLite measures time and zstd counts instructions. The vertical ticks differ: vLLM shows 1, 2 and 3; FreeToken shows 1.0, 1.4 and 1.8; SQLite shows 1.0, 1.2 and 1.4; zstd shows 1.0, 1.1 and 1.2.

Four time plots share a speedup axis concept. Thick blue and red steps compare the methods. Thin dashed traces separate individual objectives where present. Figure 3 labels those dashed series and does not print their endpoints. Figure 8 later prints them.

| Panel | Hours shown | Blue / red endpoints | What to inspect |
| --- | ---: | --- | --- |
| vLLM | 20 | 1.92× / 1.07× | Dashed labels are First token, P99 decode, Power and Throughput. First token rises highest, then P99 decode. Power and Throughput stay near 1×. |
| FreeToken | 20 | 1.44× / 1.05× | Dashed labels are Batch 8 and Batch 1. Batch 8 separates early and stays higher. |
| SQLite | 10 | 1.38× / 1.12× | Several successive gains contribute. |
| zstd | 10 | 1.16× / 1.05× | The gain measures an instruction ratio. |

**Table 2 (p. 8)** — **Original table** · Caption B04 · [PDF p. 8](duodiscover-original.pdf#page=8) · `P08.B04-07.W257-319`

DPC4 separates full bandwidth, limited bandwidth and multicore mixes. Overall gains of 6.31%, 3.82% and 3.52% correspond to DuoDiscover, ArchAgent v2 and BertiGO. The ratio 6.31 / 3.82 compares improvements. It is not a 1.65× processor speedup.

### Pages 8–11 · §§4–6

**Table 3 (p. 9)** — **Original table** · Caption B02 · [PDF p. 9](duodiscover-original.pdf#page=9) · `P09.B02-04.W009-076`

For repository tasks the reported full/local times are 15 min / 40 s. For kernels they are 14 min / 16 s. The corresponding rank statistics are 0.66 and 0.76. A fast timer can still favor the wrong patch.

**Figure 4 (p. 9)** — **Original image** · Caption B34 · [PDF p. 9](duodiscover-original.pdf#page=9) · `P09.B05-34.W077-159`

**Upper middle, below Table 3.** The left axis is percent SOL. Filled black circles and vertical dashed lines mark the first crossing of the horizontal comparison level. The printed token marker rounds to 0.9M. The caption gives 0.93M. These refer to the same crossing.

Three blue/red stair plots show the best-so-far mean SOL score on 50 kernels. The traces share a starting level. Red leads briefly in panels (a) and (b) before blue overtakes it. The horizontal guide sits at the red endpoint of 69.12%. The intersections describe the same milestone in three currencies, 2.8 hours, about 0.93 million generated tokens and 13 full evaluations. The blue endpoint is 80.80%. The last two horizontal scales are logarithmic. Do not substitute this subset for the 235-kernel leaderboard.

**Table 4 (p. 10)** — **Original table** · Caption B02 · [PDF p. 10](duodiscover-original.pdf#page=10) · `P10.B02-04.W009-059`

In the incremental comparison, untested local measures bring the repository score down from 12.71× to 10.33×. Adding a fidelity check brings it to 13.25×. Joint selection and coordination take it to 13.76× and 14.93×. This is a reason to test the ranking before spending a whole budget following it.

**Table 5 (p. 10)** — **Original table** · Caption B05 · [PDF p. 10](duodiscover-original.pdf#page=10) · `P10.B05-07.W060-101`

Removing combination gives 76.38% on the kernel subset. Removing transfer gives 13.92× on the repository subset. These are separate removals from the full system. Their effects cannot be summed.

**Table 6 (p. 10)** — **Original table** · Caption B08 · [PDF p. 10](duodiscover-original.pdf#page=10) · `P10.B08-11.W102-134`

The comparison repeats across two agent backbones. When evaluating a BoxWeave workflow change, keep model, context, time and access constant first. Change the model in a separate comparison.

The related-work discussion on pp. 10–11 places the method alongside code search and alternative evaluation strategies. The closing limitations on p. 11 are a useful stop rule. Calibration can consume the entire benefit on short runs. Direct measurement remains available. Acknowledgments follow on p. 11. References occupy pp. 12–16.

## Methods and comparisons

### Pages 17–18 · Appendix A

**Equation (1), p. 17** · `P17.B15-17.W358-433` · The printed braces enclose the resolved pair set. The numerator is concordant minus discordant pairs and the denominator is their sum. The printed inequality is strict. The 1% minimum appears in the following noise paragraph. Read the display as

$
P_{\hat{\sigma}}(S)=\{(i,j) : |f(x_i)-f(x_j)|>2\hat{\sigma}\,\bar f_{ij}\},\qquad \tau(g_T,f)=\frac{n_c-n_d}{n_c+n_d}.
$

**Table 7 (p. 17)** — **Original table** · Caption B05 · [PDF p. 17](duodiscover-original.pdf#page=17) · `P17.B05-11.W112-265`

The notation connects state, target, full and local scores, cost and rank agreement. Keep score direction explicit. Lower latency and higher throughput point in opposite directions.

**Table 8 (p. 18)** — **Original table** · Caption B02 · [PDF p. 18](duodiscover-original.pdf#page=18) · `P18.B02-04.W009-266`

This table appears before the end of A.1. Read it with Appendix B. A true vLLM evaluation takes roughly 85 minutes in this setup, compared with about 10 minutes for SQLite. These times describe the authors' tasks, not the cost of running a BoxWeave test.

#### A.1 · How to audit a ranking

1. Group repeats by identical program content. The paper estimates relative noise from within-state log-score residuals, using a 95% upper confidence bound on their standard deviation. No repeated state means unknown noise.
2. For positive true scores a and b, compare their separation to their own mean. Use the larger of 1% and twice the estimated relative noise as the relative threshold. Exclude unresolved pairs and local ties.
3. Count agreeing and disagreeing orderings C and D. Compute τ = (C − D) / (C + D). An empty denominator is inconclusive. Shuffle local scores across states and repeat the restricted calculation for a one-sided significance test.
4. Look for at least six distinct resolved states, τ ≥ 0.5 and significance at α = 0.05. Six pairs can come from only four states. Do not count those as six states.
5. Reassess as full results arrive. With sufficient evidence, a rank statistic below the threshold invalidates the measure. Significant reversal calls for a different measure. Discard unsupported predictions and keep independently verified results.

**Worked audit, invented numbers.** With 2% estimated noise, the threshold is 4%. For 100 and 103 ms the gap is 3 ms and the threshold is 4.06 ms. Exclude that comparison. For 100 and 110 ms the gap is 10 ms and the threshold is 4.2 ms. Include it if the proxy does not tie. This single comparison cannot validate a proxy. An implementation using one absolute cutoff for all pairs can disagree at both ends of the range.

### Pages 18–20 · Appendices B and C.1–C.2

**Table 9 (p. 19)** — **Original table** · Caption B02 · [PDF p. 19](duodiscover-original.pdf#page=19) · `P19.B02-12.W009-253`

Check which comparator actually ran on each workload and which configuration it used. An absent entry supplies no evidence of a loss.

**Table 10 (p. 20)** — **Original table** · Caption B02 · [PDF p. 20](duodiscover-original.pdf#page=20) · `P20.B02-05.W009-194`

FormulaCode's 25 rows separate task-level outcomes. A geometric mean across workloads can conceal a loss in a frequently used case. For BoxWeave, identify required scenarios before comparing aggregates. The following SWE-fficiency discussion also makes a useful distinction between checking repository correctness and timing the selected workload.

## Workloads and cases

### Pages 21–23 · Appendix C.3–C.6

**Figure 5 (p. 21)** — **Original image** · Caption B27 · [PDF p. 21](duodiscover-original.pdf#page=21) · `P21.B02-27.W009-065`

**Top, above Table 11.** The bar lengths encode placement counts. The separate column on the right reports the mean percentage of the hardware speed limit (SOL).

#### Placement counts

Figures 1(c) and 5 print the same counts. An em dash means the segment has no printed number. It does not mean zero. The mean column comes only from Figure 5.

| Method | First (blue) | Second (green) | Third (orange) | Fourth or lower (gray) | Mean SOL |
| --- | ---: | ---: | ---: | ---: | ---: |
| DuoDiscover | 121 | 61 | 30 | 23 | 79.74% |
| SF Tensor | 41 | 65 | 63 | 66 | 78.95% |
| Geometric | — | 25 | 42 | 156 | 76.59% |
| Hyra | — | — | — | 199 | 74.01% |
| ac4k | — | — | — | 206 | 76.01% |

ac4k has more fourth-or-lower finishes than Hyra but a higher mean SOL. The two columns answer different questions.

**Table 11 (p. 21)** — **Original table** · Caption B28 · [PDF p. 21](duodiscover-original.pdf#page=21) · `P21.B28-30.W066-121`

The aggregate for Flash Attention 4 covers 24 configurations. Use the next plot to check whether the aggregate represents the particular shape you care about.

**Figure 6 (p. 22)** — **Original image** · Caption B24 · [PDF p. 22](duodiscover-original.pdf#page=22) · `P22.B02-24.W009-077`

**Top half, before the continuation of C.5.** The horizontal zero line means equal speed. The vertical axis is Speedup (%) with ticks at 0, 5, 10, 15 and 20. Bars in a sequence group follow the legend colors described below. Negative red bars show regressions. The dark blue bar for causal GQA4 at 4K exceeds the 20% tick. No bar prints a numeric value.

The columns are MHA, GQA4 and GQA8. The upper row disables causal masking and the lower row enables it. Each group compares cuDNN (red), AVO (orange), KDA (green), Claude Code (cyan) and DuoDiscover (dark blue) against FA4 (black line). In the upper row red dips below zero at every length for MHA and GQA8, and at 4K and 8K for GQA4.

**Reading the next two tables.** Each cell names the tallest drawn bar. The comparison uses the top edges of the PDF rectangles within one group. A dagger (†) flags a gap under 0.25 PDF point between the two highest edges. This is a display caution chosen for this guide. It carries no statistical meaning. Neither plot prints individual bar values.

| Figure 6 panel | 4K | 8K | 16K | 32K |
| --- | --- | --- | --- | --- |
| Noncausal MHA | DuoDiscover | KDA | DuoDiscover | DuoDiscover |
| Noncausal GQA4 | DuoDiscover | DuoDiscover | DuoDiscover | DuoDiscover |
| Noncausal GQA8 | DuoDiscover | DuoDiscover | DuoDiscover | DuoDiscover |
| Causal MHA | DuoDiscover | DuoDiscover | DuoDiscover | DuoDiscover |
| Causal GQA4 | DuoDiscover | DuoDiscover | DuoDiscover | DuoDiscover |
| Causal GQA8 | DuoDiscover | KDA† | DuoDiscover | DuoDiscover |

Dark blue leads in 22 of 24 groups by drawn height. Both exceptions occur at 8K. In causal GQA8 the green and dark blue tops can look level at ordinary zoom.

**Figure 7 (p. 23)** — **Original image** · Caption B44 · [PDF p. 23](duodiscover-original.pdf#page=23) · `P23.B02-44.W009-144`

**Upper half, before the end of C.6.** Panel configuration counts in reading order are 6, 6, 6, 3, 6, 9 and 4. The first five panels are DeepSeek-v4, the sixth GLM-5.2 and the last Kimi. The middle-center blue spike reaches above the 60× tick, and the green bar beside it stays below that tick. The black baseline means parity, including in panels where it almost coincides with the axis. No bar prints a numeric value.

Seven grouped bar charts, read across and then down. The upper row covers MLA, its sliding-window variant and sparse MLA. The middle row covers masked dense MLA and two stream-index top-k kernels. Kimi Delta Attention sits at lower left. Red, orange, green and blue represent OpenEvolve, PerfAgent, Claude Code and DuoDiscover. The horizontal reference is 1× Pallas. Read each vertical scale separately.

Configuration numbers restart in each panel. Read each list from configuration 0. The dagger has the same geometric meaning as in Figure 6. A short gap on a compressed axis can hide a substantial ratio.

| Figure 7 panel | Configs | Tallest drawn bar in configuration order |
| --- | --- | --- |
| DeepSeek-v4 MLA | 0–5 | PerfAgent, Claude Code†, PerfAgent, Claude Code†, Claude Code, PerfAgent† |
| DeepSeek-v4 MLA SWA | 0–5 | DuoDiscover, Claude Code, Claude Code, DuoDiscover, DuoDiscover, DuoDiscover |
| DeepSeek-v4 Sparse MLA | 0–5 | DuoDiscover, DuoDiscover, DuoDiscover, DuoDiscover, DuoDiscover†, Claude Code |
| DeepSeek-v4 Masked Dense MLA | 0–2 | DuoDiscover, OpenEvolve, DuoDiscover |
| DeepSeek-v4 Stream Index Top-k | 0–5 | DuoDiscover†, DuoDiscover†, PerfAgent†, PerfAgent†, DuoDiscover, DuoDiscover† |
| GLM-5.2 Stream Index Top-k | 0–8 | DuoDiscover, DuoDiscover, DuoDiscover, DuoDiscover, PerfAgent, PerfAgent, DuoDiscover, DuoDiscover, PerfAgent |
| Kimi Delta Attention | 0–3 | DuoDiscover, DuoDiscover†, DuoDiscover, DuoDiscover |

MLA SWA has a highest labeled tick of 1.5×, with several bars extending above it. Sparse MLA’s first two blue bars exceed the 15× tick. In the two stream-index panels, the dominant spikes occur at configuration 4 (DeepSeek) and 8 (GLM). In GLM configuration 8, orange exceeds blue, which exceeds green.

**Kernel-level result from the paragraph below the chart** · `P23.B45-45.W145-171`. The authors report DuoDiscover first for five kernels, PerfAgent ahead for MLA and Claude Code ahead for MLA SWA. Counting configuration wins would answer a different question.

### Pages 23–28 · Appendix D

**Figure 8 (p. 24)** — **Original image** · Caption B27 · [PDF p. 24](duodiscover-original.pdf#page=24) · `P24.B02-27.W009-202`

**Top, before the continuation of D.1.** The left panel uses an 8×B200 node and the right a 48 GB L40S. With 20 hours per method, the panel notes count 7 versus 12 full evaluations for vLLM and 6 versus 14 for FreeToken, DuoDiscover first. The corresponding evaluation hours are 9.9 versus 16.8 and 6.9 versus 16.3. Event symbols refer to the thick curves. Only gains are marked for the red comparator.

The enlarged vLLM and FreeToken histories annotate discovery with triangles, qualification with diamonds, confirmed gains with circles, rejected edits with crosses and combinations with stars. The figure does not print the hour of each marker. At left, the thick lines finish at 1.92× and 1.07×, and the dashed first-token, p99, power and throughput factors finish at 3.61×, 2.94×, 1.27× and 1.01×. At right, the thick lines finish at 1.44× and 1.05×, and batch 8 finishes at 1.76× and batch 1 at 1.17×. Rejections visible on plateaus are evidence of attempted work. Record them even when the best line is flat.

**Table 12 (p. 25)** — **Original table** · Caption B02 · [PDF p. 25](duodiscover-original.pdf#page=25) · `P25.B02-06.W009-142`

Separate follow-up measurements isolate vLLM behavior under different loads. For example, power at matched throughput and latency under contention answer different questions. Do not multiply these rows to reconstruct the plot.

**Table 13 (p. 26)** — **Original table** · Caption B02 · [PDF p. 26](duodiscover-original.pdf#page=26) · `P26.B02-04.W009-052`

FreeToken decode rates in tokens per second move from 6.75 to 7.9 at batch 1 and 10.10 to 17.8 at batch 8. Comparing a baseline at one batch with a candidate at the other would conflate batching and implementation.

**Figure 9 (p. 27)** — **Original image** · Caption B20 · [PDF p. 27](duodiscover-original.pdf#page=27) · `P27.B02-20.W009-136`

**Top, before the continuation of D.3.** Both clocks run from 0 to 10 hours. The panel footers distinguish wall time from instruction count. For SQLite the two methods used 17 and 45 evaluations, taking 2.8 and 7.5 hours. For zstd they used 7 and 21, taking 2.4 and 7.3 hours. The upper legend repeats the five event symbols from Figure 8.

The event symbols return on SQLite at left and zstd at right. Against the same ten-hour horizontal extent, the vertical scales differ: the highest labeled ticks are 1.4× for SQLite and 1.2× for zstd. SQLite finishes at 1.38× and 1.12× with a star on the last blue increase and a rejection cross on the subsequent plateau. zstd finishes at 1.16× and 1.05×, and the final zstd step bears a star. Compare these ratios rather than the visual height of the stairs.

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

**Table 14 (p. 29)** — **Original table** · Caption B04 · [PDF p. 29](duodiscover-original.pdf#page=29) · `P29.B02-04.W009-069`

The per-target and single-evaluator strategies have different validation denominators. The kernel scores are 80.80% and 71.36%. A reduced workload can reorder the cost shares of two regions. Use the full task to compare changes across regions.

**Figure 10 (p. 29)** — **Original image** · Caption B16 · [PDF p. 29](duodiscover-original.pdf#page=29) · `P29.B05-16.W070-132`

**Upper right, beside Table 14, before the end of D.5.** Blue and cyan denote 16 and 8 workers for DuoDiscover. Red and orange denote 16 and 8 for the comparator. The printed crossing factors are 2.2×, 1.5×, 1.3× and 1.2×. The two dotted guides both say N = 4. Read N as worker count.

**Timing from p. 30, E.3** · `P30.B13-13.W289-446`. The curves start near 26%. Open circles mark time to each method’s own four-worker score. The plot labels the factors. The paragraph gives the times and scores. The authors used unrounded times for the factors.

| Method | Four-worker score | Four workers | Eight workers | Sixteen workers |
| --- | ---: | ---: | ---: | ---: |
| DuoDiscover | 80.80% | 7.6 h | 5.0 h (1.5×) | 3.4 h (2.2×) |
| Claude Code | 69.12% | 6.8 h | 5.9 h (1.2×) | 5.4 h (1.3×) |

At eight hours the blue and cyan endpoints are close together above their guide. The red and orange endpoints are also close together above their own guide.

**Figure 11 (p. 30)** — **Original image** · Caption B10 · [PDF p. 30](duodiscover-original.pdf#page=30) · `P30.B04-10.W133-163`

**Right side of E.2, beside its first paragraph.** The horizontal labels are 1, 2, 4, 8 and 16, equally spaced on the page. The vertical scale starts above zero. The apparent gap should be read in SOL percentage points. The adjacent paragraph in E.2 (`P30.B11-11.W164-283`) gives 84.41% for the blue point at 8.

The horizontal positions double from 1 to 16 agents. Blue stays above red at every plotted N, and the gap widens. At a fixed eight hours, the blue line rises from 70.26% to 85.96%, the red from 66.47% to 72.20%. Those point values are printed in the adjacent paragraph, not on the plot. The last blue segment flattens. Equal wall time says little about equal total cost.

### Pages 30–35 · Appendix F

**Figure 12 (p. 31)** — **Original image** · Caption B22 · [PDF p. 31](duodiscover-original.pdf#page=31) · `P31.B02-22.W009-130`

**Top, before the continuation of F.1.** Left panel axes use logarithmic spacing. Each point represents a target. On the right, each point represents a candidate measured on the full task. The four colored τ labels are ordered blue, orange, green and red. The rendered Greek symbol identifies the statistic even if the PDF character map returns a different glyph.

Two scatterplots on a 15-kernel subset. Left, full evaluation minutes on the horizontal axis and proxy seconds on the vertical axis with diagonal 1×, 10× and 100× guides. Lower points at the same horizontal position are cheaper. Blue profiling points sit higher, closer to the slower guides. Orange, green and red clusters tend to sit lower, with overlap and outliers. A guide indicates a speed ratio, independent of rank quality. Right, normalized true and local ranks. True rank runs horizontally and proxy rank vertically. Clustering around an imaginary rising diagonal means better agreement. Blue profiling, orange reduced inputs, green selected tests and red static models show τ values of 0.82, 0.78, 0.69 and 0.54 respectively. The red scatter illustrates the risk of buying speed with lost discrimination.

**Table 15 (p. 32)** — **Original table** · Caption B02 · [PDF p. 32](duodiscover-original.pdf#page=32) · `P32.B02-05.W009-122`

Distinguish frequency of use, time savings and validation rates by kind. A common proxy in one population may be rare in another.

**Table 16 (p. 32)** — **Original table** · Caption B06 · [PDF p. 32](duodiscover-original.pdf#page=32) · `P32.B06-11.W123-275`

On the analysis subsets the authors report 358 scored candidates and 59 true runs per repository task on average, versus 285 and 54 per kernel. Count screened ideas and verified gains separately.

**Table 17 (p. 33)** — **Original table** · Caption B02 · [PDF p. 33](duodiscover-original.pdf#page=33) · `P33.B02-06.W009-087`

The example API totals of $375 and $309 include generation, cache reads and cache writes. Evaluation hardware is excluded. Use actual contemporary costs for planning.

F.4 on pp. 33–34 moves through a mixture-of-experts forward pass, rotary grouped-query attention, matrix multiplication and a SciPy FFT. For a local analogue, ask which input shapes, sparsity regimes or size boundaries change the branch being executed. Include at least one such boundary when it matters.

**Table 18 (p. 35)** — **Original table** · Caption B02 · [PDF p. 35](duodiscover-original.pdf#page=35) · `P35.B02-04.W009-164`

F.5 examines missing or misleading proxies, measurement noise, significance settings and repeated seeds. The recurrence figures of 78% for kernels and 81% for repository tasks mean the gain appeared in at least two of three runs. They are not a probability that a new patch is correct.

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

The fixed PDF has 35 pages. The reader checks 621 text blocks, 18,853 extracted word positions and the caption sequence against the guide. It compares the concatenated block text with the page-text call, then compares the ordered word strings against the non-whitespace characters of every block, accounting for the one skipped control code in equation (1). That tests extraction coverage, not the correctness of PDF font mappings. Image descriptions were checked visually against the rendered figures. Word spans refer to source material only. Commentary and local examples are editorial.

The two configuration tables use the PDF vector geometry only for ordering and display cautions. The visual index uses PDF v1 pages 1, 3, 7, 9, 21, 22, 23, 24, 27, 29, 30 and 31 for Figures 1–12 respectively. Each was checked against the rendered page. The 12 figure and 18 table entries follow PDF caption order. Figure notes record printed labels, printed counts and the visible ranking where a bar prints no value. Unlabeled points and bar heights were not digitized into invented percentages. The worked arithmetic and hypothetical handoff are local examples. No benchmark was rerun to reproduce the paper.
