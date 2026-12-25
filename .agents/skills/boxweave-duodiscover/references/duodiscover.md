# DuoDiscover

**Scaling Autonomous Discovery Beyond the Evaluation Bottleneck**

Shubham Agarwal et al. · 12 October 2026 · [PDF v1, p. 1](duodiscover-original.pdf#page=1) · [arXiv](https://arxiv.org/abs/2610.17184v1) · [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/)

This file is the paper in reading order. Wrapped lines are joined, tables are set in columns, and each figure is described in text. The authors’ caption stays with the figure or table. Table captions sit above the table, as in the PDF. Figure captions stay below the reading. A reference such as [§2.1](#sec-2-1), [Figure 2](#figure-2), [Table 8](#table-8) or [Appendix D.1](#sec-d-1) jumps inside this file, as it does in the PDF. The pinned PDF remains beside this guide for the original pages. Page furniture that repeats on every sheet is the running title, the page number, and on page 1 the Google mark, the date 2026-10-12, the arXiv stamp and “© 2026 Google. All rights reserved.”

**Image description** is a reading of the drawing: printed labels, axis ticks, printed numbers, and bar order where a bar prints no value. Unlabeled heights are not turned into percentages.

## Contents

The paper follows the PDF order. A section number, figure, table, appendix or citation jumps to that place in this file. Each PDF link includes the page number.

- [Authors](#authors) · [PDF p. 1](duodiscover-original.pdf#page=1)
- [Abstract](#abstract) · [PDF p. 1](duodiscover-original.pdf#page=1)
- [1. Introduction](#sec-1)
- [2. DuoDiscover: Co-discovering targets and yardsticks](#sec-2)
  - [2.1. Problem: Optimization under expensive true evaluation](#sec-2-1)
  - [2.2. Co-discovery: Targets and their yardsticks](#sec-2-2)
  - [2.3. Bottom-up search and coordination](#sec-2-3)
  - [2.4. Fidelity testing: Validating yardsticks](#sec-2-4)
- [3. Results](#sec-3)
  - [3.1. Benchmark results](#sec-3-1)
  - [3.2. Real-world case studies](#sec-3-2)
- [4. Analysis](#sec-4)
- [5. Related work](#sec-5)
- [6. Conclusion](#sec-6)
- [Appendix](#appendix) · [PDF p. 17](duodiscover-original.pdf#page=17)
- [A. Method details](#sec-a)
  - [A.1. Fidelity test details](#sec-a-1)
- [B. Benchmark and baseline details](#sec-b)
  - [B.1. Benchmarks](#sec-b-1)
  - [B.2. Baselines](#sec-b-2)
- [C. Extended main results](#sec-c)
  - [C.1. FormulaCode](#sec-c-1)
  - [C.2. SWE-fficiency](#sec-c-2)
  - [C.3. SOL-Exec](#sec-c-3)
  - [C.4. FA4](#sec-c-4)
  - [C.5. JAXBench](#sec-c-5)
  - [C.6. TPU-Inference](#sec-c-6)
- [D. Case study details](#sec-d)
  - [D.1. vLLM](#sec-d-1)
  - [D.2. FreeToken](#sec-d-2)
  - [D.3. SQLite](#sec-d-3)
  - [D.4. zstd](#sec-d-4)
  - [D.5. Data-prefetcher design](#sec-d-5)
- [E. Ablation and scaling details](#sec-e)
  - [E.1. Per-target yardsticks against a single task evaluator](#sec-e-1)
  - [E.2. Fleet scaling](#sec-e-2)
  - [E.3. Fleet scaling over time](#sec-e-3)
- [F. Yardstick and search analysis](#sec-f)
  - [F.1. Yardstick quality](#sec-f-1)
  - [F.2. Search behavior](#sec-f-2)
  - [F.3. Cost of a run](#sec-f-3)
  - [F.4. Examples of discovered targets and yardsticks](#sec-f-4)
  - [F.5. Robustness](#sec-f-5)
- [Acknowledgments](#acknowledgments) · [PDF p. 11](duodiscover-original.pdf#page=11)
- [References](#references) · [PDF pp. 12–16](duodiscover-original.pdf#page=12)

**Figures.** [1](#figure-1) · [2](#figure-2) · [3](#figure-3) · [4](#figure-4) · [5](#figure-5) · [6](#figure-6) · [7](#figure-7) · [8](#figure-8) · [9](#figure-9) · [10](#figure-10) · [11](#figure-11) · [12](#figure-12)

**Tables.** [1](#table-1) · [2](#table-2) · [3](#table-3) · [4](#table-4) · [5](#table-5) · [6](#table-6) · [7](#table-7) · [8](#table-8) · [9](#table-9) · [10](#table-10) · [11](#table-11) · [12](#table-12) · [13](#table-13) · [14](#table-14) · [15](#table-15) · [16](#table-16) · [17](#table-17) · [18](#table-18)

**Also.** [Equation (1)](#eq-1) · [Footnote 1](#fn-1) · [Footnote 2](#fn-2) · [Footnote 3](#fn-3) · [Footnote 4](#fn-4) · [Footnote 5](#fn-5)

**PDF pages.** [1](duodiscover-original.pdf#page=1) · [2](duodiscover-original.pdf#page=2) · [3](duodiscover-original.pdf#page=3) · [4](duodiscover-original.pdf#page=4) · [5](duodiscover-original.pdf#page=5) · [6](duodiscover-original.pdf#page=6) · [7](duodiscover-original.pdf#page=7) · [8](duodiscover-original.pdf#page=8) · [9](duodiscover-original.pdf#page=9) · [10](duodiscover-original.pdf#page=10) · [11](duodiscover-original.pdf#page=11) · [12](duodiscover-original.pdf#page=12) · [13](duodiscover-original.pdf#page=13) · [14](duodiscover-original.pdf#page=14) · [15](duodiscover-original.pdf#page=15) · [16](duodiscover-original.pdf#page=16) · [17](duodiscover-original.pdf#page=17) · [18](duodiscover-original.pdf#page=18) · [19](duodiscover-original.pdf#page=19) · [20](duodiscover-original.pdf#page=20) · [21](duodiscover-original.pdf#page=21) · [22](duodiscover-original.pdf#page=22) · [23](duodiscover-original.pdf#page=23) · [24](duodiscover-original.pdf#page=24) · [25](duodiscover-original.pdf#page=25) · [26](duodiscover-original.pdf#page=26) · [27](duodiscover-original.pdf#page=27) · [28](duodiscover-original.pdf#page=28) · [29](duodiscover-original.pdf#page=29) · [30](duodiscover-original.pdf#page=30) · [31](duodiscover-original.pdf#page=31) · [32](duodiscover-original.pdf#page=32) · [33](duodiscover-original.pdf#page=33) · [34](duodiscover-original.pdf#page=34) · [35](duodiscover-original.pdf#page=35)

Local notes, not part of the paper: [BoxWeave practice](#boxweave-practice) · [Verification](#verification-record)

<a id="authors"></a>

## Authors

Shubham Agarwal\*¹˒², Akshat Gupta\*¹˒², Mike Heddes\*¹, Dilara Soylu\*¹˒³, Rui Meng¹, Patrick Tser Jern Kon¹, Jiefeng Chen¹, Mert Cemri¹˒², Shu Liu², Abe Gonzalez¹, Akanksha Jain¹, Bhavana Dalvi Mishra¹, Linfeng Song¹, Vilobh Meshram¹, Xiangru Tang¹, Jinsung Yoon¹, Aditya Parameswaran², Ion Stoica², Vahab Mirrokni¹, Burak Gokturk¹, Parthasarathy Ranganathan¹, Tomas Pfister¹, Nanyun Peng†¹ and Chun-Liang Li†¹

¹ Google · ² UC Berkeley · ³ Stanford University

\*Equal contribution, ordered alphabetically. †Co-last authors.

<a id="abstract"></a>

## Abstract

Source · [PDF p. 1](duodiscover-original.pdf#page=1)

Evaluation has been central to advances in AI, and it is equally critical to autonomous discovery. Yet scaling autonomous discovery to real-world engineering challenges faces a fundamental bottleneck: the cost of evaluating progress. In real settings, a single true evaluation, such as a full benchmark or serving trace, can take hours, so a search can afford only a handful of true evaluations.

We present DuoDiscover, a search system that jointly discovers what to optimize and how to evaluate progress efficiently, through three mechanisms. First, each worker in a fleet of coding agents co-discovers an optimization target and a fast, tailored proxy evaluator, which we call a yardstick. The agent then hill-climbs the yardstick rather than the true evaluation. Second, since search can exploit gaps between a yardstick and the true objective, fidelity tests continually recheck each yardstick’s ranking and invalidate any that drift.

Third, the fleet is bottom-up, with no central decomposition of the problem. A lightweight orchestrator spawns and terminates agents, briefs running ones, and seeds new agents with others’ confirmed work. DuoDiscover enables autonomous optimization from software to chip architecture. We demonstrate DuoDiscover on two repository-level benchmarks and four GPU and TPU kernel suites covering hundreds of kernels.

On SWE-fficiency, it doubles the average speedup of human experts. On SOL-Exec, it ranks first on 121 of 235 kernels and in the top three on 212. On the heavily optimized vLLM and SQLite engines, DuoDiscover achieves 1.92× and 1.38× gains over the base code. On a CPU microarchitecture optimization task with evaluations of up to 28 hours, DuoDiscover surpasses both AlphaEvolve-based ArchAgent v2 and the best human design, with 1.65× ArchAgent v2’s gain in 16.7 days versus more than 40 days, advancing the frontier of autonomous chip design.

<a id="figure-1"></a>

#### Figure 1 · Two feedback loops and two outcomes

**Image description** · [PDF p. 1](duodiscover-original.pdf#page=1)

Read the three panels left to right. The lettering inside panel (a) is part of the drawing.

**(a) The DuoDiscover loop.** The orange region is labeled Fast Inner Loop (seconds). Inside it the Worker Agent sends an edit right to the Cheap Yardstick and receives a score back. The green region is labeled Slow Outer Loop (hours) and is marked orchestrator driven. A confirm arrow goes down to True Evaluation. True Evaluation sends the true score right to the Fidelity Test. The return arrow is labeled validated / invalidated.

**(b) vLLM speedup.** The horizontal axis is Search time (hours), with ticks 0, 4, 8, 12, 16 and 20. The vertical axis is Gain over base (x), with ticks 1.0, 1.5 and 2.0. Both staircases start at 1×. The blue DuoDiscover trace ends at the printed label 1.92x. The red Claude Code trace ends at 1.07x. The blue trace briefly steps down before its final rise.

**(c) SOL-Exec B200 kernels.** The horizontal axis is Kernels (of 235), with ticks 0, 50, 100, 150, 200 and 235. The legend reads 1st, 2nd, 3rd and 4th+. Rows from top to bottom are DuoDiscover, SF Tensor, Geometric, Hyra and ac4k. Printed segment counts are DuoDiscover 121, 61, 30, 23; SF Tensor 41, 65, 63, 66; Geometric 25, 42, 156; Hyra 199; ac4k 206. Geometric’s blue first-place segment prints no number. Hyra and ac4k each draw short blue, green and orange segments with no printed numbers, then the gray counts 199 and 206. A short colored segment with no printed number is still a finish count, not a zero. [Figure 5](#figure-5) repeats these counts and prints mean SOL.

**Caption.** DuoDiscover at a glance. (a) A worker agent hill-climbs a cheap yardstick in an inner loop (seconds per edit), while an outer loop of true evaluations (hours each) confirms gains and runs the fidelity test. (b) On vLLM, DuoDiscover reaches 1.92× on a four-objective geometric mean, against Claude Code’s 1.07×. (c) On NVIDIA’s SOL-Exec leaderboard, DuoDiscover takes first place.


<a id="sec-1"></a>

## 1. Introduction

Source · [PDF p. 2](duodiscover-original.pdf#page=2)

Search-based discovery systems that couple large language models (LLMs) with iterative search and evaluator feedback have achieved strong results across mathematics ([Romera-Paredes et al., 2024](#ref-52)), algorithms ([Novikov et al., 2025](#ref-50)), and systems optimization ([Cheng et al., 2025](#ref-15)). Evaluation has long driven progress in AI, yet most prior work on autonomous discovery focuses on refining the search harness itself ([Cemri et al., 2026](#ref-9); [Lange et al., 2026](#ref-39)), largely treating the evaluator as given and fixed.

On real engineering systems, however, that assumption breaks down: evaluating progress becomes the bottleneck. For instance, optimizing vLLM for multi-objective serving requires 85 minutes per true evaluation, limiting even frontier coding agents to a dozen evaluations within a 20-hour search budget. Overcoming this bottleneck is key to scaling autonomous discovery across science and real-world engineering.

A natural solution is to guide search with cheap proxy evaluators instead of expensive true evaluations. This works because large speedups often come from focused edits to a few small regions of code, which we call targets, whose progress can be measured much more cheaply than the entire true evaluation. However, proxy evaluators are usually target-specific, making it impractical to design one by hand for every target.

Moreover, effective proxy-guided search requires jointly identifying promising targets and cheap, faithful proxies: optimizing the wrong target yields little benefit, while an inaccurate proxy can misguide search. Even faithful proxies can become unreliable as search exploits discrepancies between the proxy and the true objective, improving proxy scores without real gains.

We propose DuoDiscover, a search system that jointly discovers what to optimize and how to evaluate progress when evaluation becomes the bottleneck. Each worker agent co-discovers a promising optimization target and a cheap proxy evaluator, called a yardstick, then hill-climbs on the yardstick to find better solutions. Beyond co-discovery, DuoDiscover addresses two further challenges.

The first is maintaining evaluation fidelity. A yardstick that initially ranks edits like the true objective can drift as the agent adapts to it. DuoDiscover continually runs fidelity tests to invalidate drifting yardsticks and requires a true evaluation to confirm every gain before it is accepted. The second is target selection, choosing which regions to optimize among many candidate targets with unpredictable payoffs.

Rather than decomposing the problem centrally, DuoDiscover deploys a bottom-up fleet of independent worker agents for co-discovery. Because worker agents are cheap but true evaluations are expensive, a lightweight orchestrator manages only the true evaluations: it steers them toward agents making progress, terminates stalled agents, and combines compatible gains.

DuoDiscover delivers autonomous optimization at every level of the computing stack, from software to chip architecture. We demonstrate it on two repository benchmarks, four GPU/TPU kernel suites, and real-world systems. On repositories, DuoDiscover doubles the human-expert speedup on SWE-fficiency and beats all baselines on FormulaCode, by 21% over the strongest. For GPU kernels, DuoDiscover achieves a 14% higher speed-of-light (SOL) score than the best baseline, ranking first on SOL-Exec for 121 of 235 kernels and in the top three for 212 at the time of submission.

On TPU-Inference kernels, DuoDiscover attains a 2.68× speedup over optimized Pallas kernels, ahead of the best baseline at 2.38×. On JAXBench, DuoDiscover achieves a 4.62× speedup over XLA. On highly optimized systems (vLLM and SQLite), DuoDiscover finds up to a 1.92× speedup. Finally, on an expensive CPU microarchitecture design task, whose evaluation takes up to 28 hours, it surpasses both the AlphaEvolve-based ArchAgent v2 and the best human design, with 1.65× ArchAgent v2’s gain using about 8,000 candidates over 16.7 days, against over 12,000 candidates and more than 40 days for ArchAgent v2, advancing the frontier of autonomous chip design.

<a id="figure-2"></a>

#### Figure 2 · How workers share confirmed changes

**Image description** · [PDF p. 3](duodiscover-original.pdf#page=3)

**Left · Coordination.** At the far left the drawing shows Codebase above a person icon and True Evaluation below. Agents A, B and C each hold a copy of the codebase and connect to the Orchestrator. A red cross covers Agent B under the label (a) Terminates. Agent D appears under (b) Combines A and C. Agent E appears under (c) Briefs. A callout enlarges Agent C.

**Right · Evaluation.** The enlarged worker is split into two labeled loops. Fast Inner Loop (seconds) contains Target, Yardstick and Worker Agent, with an edit arrow one way and a score arrow the other. Slow Outer Loop (hours) contains True Evaluation and Fidelity Test. The arrows are labeled confirm, true score, and validated / invalidated. A green arrow labeled confirmed gains leaves the worker and reaches Optimized Code. Only that confirmed path reaches the optimized code.

**Caption.** Overview of DuoDiscover. Left: a fleet of worker agents, each on its own copy of the codebase, coordinated by an orchestrator that terminates agents (a), spawns new ones, here one combining A and C (b), and briefs running ones (c). Right: inside one agent, a fast loop co-discovers a target and yardstick and climbs it on cheap scores, while a slow loop confirms gains with true evaluations and runs the fidelity test that validates or invalidates the yardstick.


<a id="sec-2"></a>

## 2. DuoDiscover: Co-discovering targets and yardsticks

Source · [PDF p. 3](duodiscover-original.pdf#page=3)

DuoDiscover treats code optimization under an expensive true objective as a search that must also decide what to optimize and how to measure progress cheaply. It runs a fleet of coding agents, each co-discovering a target and a fast yardstick to climb, coordinated by a lightweight orchestrator that also runs fidelity tests against the true evaluation ([Figure 2](#figure-2)).

<a id="sec-2-1"></a>

### 2.1. Problem: Optimization under expensive true evaluation

Source · [PDF p. 3](duodiscover-original.pdf#page=3)

Let X be the space of program states, from a single file (e.g., kernel code) to an entire codebase, and let 𝑥₀ ∈ X be the initial program state. An edit by an agent turns one state into another (e.g., updating files in a codebase). The expensive true objective 𝑓: X → ℝ ∪ {⊥} maps a state to a scalar score, where higher is better, or to ⊥ (a failure value) if any correctness check fails.

We denote the cost of one call to 𝑓 by c<sub>f</sub> (e.g., the time it takes vLLM to serve a benchmark workload end to end). Within a run, 𝑁 agents work under one shared wall-clock budget and evaluation resources. For our experiments, c<sub>f</sub> ranges from minutes to hours ([Table 8](#table-8)), so each agent gets only tens of true evaluations in total. The goal of a run is to find a state that scores as high as possible under 𝑓.

<a id="sec-2-2"></a>

### 2.2. Co-discovery: Targets and their yardsticks

Source · PDF pp. 3–4 · [PDF p. 3](duodiscover-original.pdf#page=3) · [PDF p. 4](duodiscover-original.pdf#page=4)

The building block of DuoDiscover is the worker agent, an off-the-shelf LLM coding agent, following recent agentic optimizers ([Agarwal et al., 2026](#ref-2); [Deng et al., 2026](#ref-17); [Liao et al., 2026](#ref-42); [Luo et al., 2026](#ref-46)). Each agent co-discovers a target and a yardstick for it and then climbs the yardstick to find solutions. The optimization steps (profiling, choosing a target, building a yardstick, and making edits) are all performed by the agent, while the orchestrator adds measurement and coordination.

We denote a target by 𝑇, which is a region of code (e.g., a single function in a kernel, or a module in a large codebase). The set X<sub>T</sub> ⊆ X denotes the program states that can be reached by changing code only inside 𝑇. Each agent comes up with its own target given the task and the initial program state 𝑥₀. This is in contrast to AlphaEvolve ([Novikov et al., 2025](#ref-50)), where the user marks the code to be evolved for the system with explicit begin and end markers in the source.

In DuoDiscover, the agent also writes down a rough guess, w<sub>T</sub> ∈ [0, 1], of what share of the true score the target region might be responsible for. This is useful to know because, by Amdahl’s law ([Amdahl, 1967](#ref-4)), even if the target code region became infinitely fast, the overall score could improve by at most a factor of 1/(1 − w<sub>T</sub>) (i.e., a region that is responsible for 20% of the score cannot buy more than 1.25×).

We denote a yardstick for 𝑇 by g<sub>T</sub>: X<sub>T</sub> → ℝ ∪ {⊥}, a scorer that is much cheaper to run than the true evaluation, c<sub>g</sub> ≪ c<sub>f</sub>. The agent writes this as a script that returns a score and a correctness flag. Each agent builds its own yardstick for its chosen target, and what it computes is up to the agent (e.g., a representative subset of cases, or a cost model).

The orchestrator measures how cheap a yardstick is as the ratio 𝑟 = c<sub>f</sub>/c<sub>g</sub> of the two costs, and passes it back to the agent, which decides whether to keep it. The absolute value of a yardstick does not need to track 𝑓, only the order it puts edits in, since the yardstick is used only to decide which edits to pursue. For two edits 𝑥, 𝑥′ ∈ X<sub>T</sub>, we want sign(g<sub>T</sub>(𝑥) − g<sub>T</sub>(𝑥′)) = sign(𝑓(𝑥) − 𝑓(𝑥′)).

By co-discovery we mean that the target and the yardstick are chosen together. A concrete example of this co-discovery process is shared in [Appendix D.1](#sec-d-1). When optimizing vLLM for performance, one agent targeted the scheduler’s prefill batching and wrote a yardstick that was a simple model of decode-step time, which runs in seconds while the true evaluation takes 85 minutes. Co-discovery is needed since a target is only valuable if a cheap yardstick that correlates with 𝑓 can be built for it, while a yardstick is only valuable for a target that can actually change 𝑓.

<a id="sec-2-3"></a>

### 2.3. Bottom-up search and coordination

Source · [PDF p. 4](duodiscover-original.pdf#page=4)

Within a target, an agent runs two loops ([Figure 2](#figure-2), right): a fast one, in which it edits and scores with its yardstick, and a slow one, in which a true evaluation confirms a gain in score that the yardstick reports. In the fast loop, where it spends most of its time, it edits its target region, scores each edit with its yardstick g<sub>T</sub>, keeps the edit if the score improves, and reverts it otherwise.

The search is bottom-up, in that each agent picks its own target without an a priori decomposition of the problem, so the orchestrator’s role is coordination rather than planning. Periodically, the orchestrator reads a short summary of every agent’s progress and coordinates them through three actions. It terminates agents that are not making progress, spawns new ones on promising or uncovered targets, and briefs running ones with a short message about what the rest of the fleet has found. A spawned agent (i) starts fresh, (ii) is seeded with the confirmed state of the best agent (a transfer), or (iii) re-implements the confirmed changes of several agents in one place, keeping each only if a true evaluation confirms it (a combine).

For example, over the course of the vLLM run, the orchestrator terminated one agent, briefed the other three to leave throughput and explore, and later spawned a fourth on a new target with a transferred solution. A run ends when the budget is exhausted, a target score is reached, or the fleet empties.

<a id="sec-2-4"></a>

### 2.4. Fidelity testing: Validating yardsticks

Source · PDF pp. 4–5 · [PDF p. 4](duodiscover-original.pdf#page=4) · [PDF p. 5](duodiscover-original.pdf#page=5)

The fidelity test measures whether a yardstick ranks states in the same order as 𝑓, using Kendall’s 𝜏 rank correlation ([Kendall, 1938](#ref-36)), a standard tool in nonparametric statistics ([Hollander et al., 2013](#ref-31)). We compute the correlation only on pairs of states whose true scores differ by more than the evaluation noise, which avoids giving credit for distinctions that the true evaluation itself cannot resolve. A yardstick counts as correlated with 𝑓 when τ ≥ 0.5 over these pairs.

Since the search optimizes against its yardstick, it can be rewarded for edits that exploit the gap between the yardstick and 𝑓, a form of reward hacking ([Gao et al., 2023](#ref-23); [Karwowski et al., 2024](#ref-35); [Skalse et al., 2022](#ref-61)). Consequently, a yardstick that initially tracks 𝑓 may fail to do so for the specific edits targeted during search. For this reason, the orchestrator re-tests every yardstick after every true evaluation. A new yardstick has not been tested yet, which does not stop the agent from climbing it.

Once enough states have been scored by both g<sub>T</sub> and 𝑓 and the correlation clears the bar, the yardstick is validated. If the correlation later drops, it is invalidated, and the agent either rebuilds it or moves on to a new target. In the vLLM case, a yardstick built from a short load sweep was validated, later invalidated when higher load reversed its ranking, and validated again once rebuilt. [Appendix A.1](#sec-a-1) gives the noise estimation and thresholds.

<a id="sec-3"></a>

## 3. Results

Source · [PDF p. 5](duodiscover-original.pdf#page=5)

We detail the setup, then report benchmark results ([§3.1](#sec-3-1)) and five real-world case studies ([§3.2](#sec-3-2)).

**Benchmarks.** We evaluate DuoDiscover on tasks across two repository optimization benchmarks (FormulaCode and SWE-fficiency; [Ma et al., 2025](#ref-47); [Sehgal et al., 2026](#ref-55)) and four GPU and TPU kernel suites (SOL-Exec, JAXBench, TPU-Inference, and FA4; [Chen et al., 2026a](#ref-12); [Lin et al., 2026a](#ref-43); [Tschand et al., 2026](#ref-64); [vLLM Project, 2025](#ref-65)). Each task requires speeding up the source code while maintaining functional correctness. Unlike algorithmic benchmarks ([Novikov et al., 2025](#ref-50)), where evaluation finishes in seconds, a single true evaluation here can take minutes to hours ([Table 8](#table-8)).

**Scoring.** All methods are evaluated under the same wall-clock time and number of agents. Repositories are scored by end-to-end execution speedup while checking for correctness. Kernels are scored by speedup over reference code or as a percentage of theoretical peak hardware throughput (speed-of-light or SOL score; [Lin et al., 2026a](#ref-43)). The reported score of a run is the median of several re-evaluations of its final candidate, chosen by lower confidence bound, with a Student-𝑡 interval.

The best score seen during the run is never reported, and a candidate that fails the correctness check is reported as no result. Search statistics and the analyses of [§4](#sec-4) use a stratified sample of 20 SWE-fficiency tasks and 50 SOL-Exec kernels that covers every task type and evaluation time.

**Baselines.** We compare DuoDiscover against agentic (Claude Code; [Anthropic, 2025](#ref-5)), evolutionary (OpenEvolve; [Sharma, 2025](#ref-57); its agentic variant on the repository benchmarks), and domain-specific baselines, namely AVO ([Chen et al., 2026a](#ref-12)), KDA ([Zou et al., 2026](#ref-75)), and a profiler-guided approach modeled on PerfAgent ([Deng et al., 2026](#ref-17)) ([Appendix B.2](#sec-b-2)). Unless noted, all runs execute for 8 hours on identical hardware with 𝑁= 4 parallel agents driven by Claude Code v2.1 on claude-opus-5, with claude-sonnet-5 as the harness’s small fast helper model, for DuoDiscover and for every Claude Code-based baseline.

In [§4](#sec-4), we evaluate another backbone, Antigravity with Gemini 3.8 Flash ([Google, 2026](#ref-28)). Main results are single-run, and [§4](#sec-4) reports variance across three runs on 50 SOL-Exec kernels and 20 SWE-fficiency tasks.

<a id="sec-3-1"></a>

### 3.1. Benchmark results

Source · PDF pp. 5–7 · [PDF p. 5](duodiscover-original.pdf#page=5) · [PDF p. 6](duodiscover-original.pdf#page=6) · [PDF p. 7](duodiscover-original.pdf#page=7)

Under the same wall-clock budget, DuoDiscover scores above every baseline on every repository and kernel benchmark ([Table 1](#table-1)). The rest of this section dives deeper into each of the benchmarks.

**FormulaCode.** FormulaCode ([Sehgal et al., 2026](#ref-55)) is a repository-level benchmark of real-world performance optimization tasks mined from merged, performance-improving pull requests across scientific Python projects. We evaluate on a 25-task subset of FormulaCode-V, the human-checked 108-task suite. Human expert PRs give a 1.048× geometric-mean speedup over the base code, and the goal is to exceed the human patch while maintaining functional correctness. Selected tasks have evaluation times from 7 minutes to 6.8 hours, and all baselines share the same budget, 8 hours for tasks under 2 hours and 24 hours for tasks over 2 hours.

On these tasks ([Table 1](#table-1)), OpenEvolve barely clears the human bar at 1.161×, while the agentic baselines average 1.78×. DuoDiscover achieves 2.16×, ahead of all baselines and the human PRs, a 21% gain over the strongest agentic baseline. It also makes broader repository-level changes, modifying on average 22 files, 51 functions, and 1,800 lines per task, against more localized edits from PerfAgent (14 files, 800 lines) and OpenEvolve (2 files, 250 lines).

<a id="table-1"></a>

#### Table 1 · Benchmark results

[PDF p. 6](duodiscover-original.pdf#page=6)

**Caption.** Benchmark results under an 8-hour, four-agent budget (24 hours on the long FormulaCode tasks, 10 hours on TPU-Inference), higher is better. Numbers are speedups over the base code, except FA4 (% over Flash Attention 4), JAXBench (over XLA), TPU-Inference (over tuned Pallas kernels), and SOL-Exec, the mean % of speed-of-light over 235 leaderboard kernels. Dashes mark benchmarks a method does not target.

Column groups on the PDF: Repositories (FormulaCode, SWE-fficiency), GPU Kernels (SOL-Exec, FA4), TPU Kernels (JAXBench, TPU-Inference). The DuoDiscover row is bold.

| Method | FormulaCode (×) | SWE-fficiency (×) | SOL-Exec (% SOL) | FA4 (%) | JAXBench (×) | TPU-Inference (×) |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Code | 1.778 | 12.81 | 67.31 | 7.05 | 3.82 | 2.38 |
| OpenEvolve | 1.161 | 3.76 | 52.36 | 1.48 | 2.66 | 1.14 |
| PerfAgent | 1.774 | 12.27 | 64.10 | 6.86 | 4.08 | 2.14 |
| KDA | – | – | 70.22 | 8.93 | – | – |
| **DuoDiscover (ours)** | **2.156** | **15.02** | **79.74** | **11.97** | **4.62** | **2.68** |


**SWE-fficiency.** We evaluate DuoDiscover on the 100 SWE-fficiency-Lite ([Ma et al., 2025](#ref-47)) tasks, which require agents to speed up pull-request workloads in major Python libraries like NumPy and pandas without breaking tests.

Unlike FormulaCode, SWE-fficiency targets a single workload per task. DuoDiscover gives a 15.02× geometric-mean speedup, above the expert patches (6.90×) and all baselines: Claude Code (12.81×), PerfAgent (12.27×), and OpenEvolve (3.76×). The tasks are difficult because locating bottlenecks in large codebases is hard, and slow true evaluations (15 minutes on median, up to 93 minutes) strictly cap candidate testing within an 8-hour budget.

DuoDiscover succeeds through search efficiency ([Table 16](#table-16)). On the 20-task sample, Claude Code crowds onto 2 to 4 targets per task and runs true evaluations on roughly 72 candidates to land 6 confirmed gains, while DuoDiscover isolates about 9 targets per task and builds a fast yardstick for each (5 of which pass the fidelity test). Because a yardstick runs in just 40 seconds on median, 22× faster than a true evaluation, agents test 358 candidates on it and send only 59 to true evaluation.

This doubles confirmed gains to roughly 12 per task, for a 16% higher geometric mean (14.93× against 12.85×), and passes Claude Code’s 8-hour score after 2.5 hours (median over 20 tasks).

**GPU and TPU kernels.** Finally, we extend our evaluation to kernel optimization tasks across GPUs and TPUs. Unlike multi-file repository tasks, a kernel is a single file, but it still has several stages, such as expert routing, gating, projections, and memory dispatch in a mixture-of-experts model, and a true evaluation runs the whole kernel every time (14 minutes on median, up to an hour on SOL-Exec).

DuoDiscover takes each stage as a target, builds a fast yardstick timing only that component, and hill-climbs on it before confirming gains on the complete kernel. Similar to repository optimization on SWE-fficiency, DuoDiscover searches more broadly with cheap yardsticks while using fewer true evaluations, leading to more confirmed gains and faster progress on SOL-Exec ([Table 16](#table-16)).

For GPU kernels, we evaluate on SOL-ExecBench (SOL-Exec) ([Lin et al., 2026a](#ref-43)), a recent GPU kernel benchmark of 235 kernels spanning emerging models and suites (e.g., FlashInfer-Bench; [Xing et al., 2026](#ref-70)). It scores implementations by the fraction of hardware speed of light (SOL) attained, and its public leaderboard enables direct comparison with external and proprietary submissions. At the time of submission[¹](#fn-1), DuoDiscover ranks first for 121 of the 235 kernels, second for 61, and third for 30 ([Figure 5](#figure-5), [Appendix C.3](#sec-c-3)), with an average SOL score of 79.74%, ahead of several proprietary entries.

<a id="fn-1"></a>

**1.** Our rankings are based on the SOL-ExecBench leaderboard state on September 10, 2026.


<a id="figure-3"></a>

#### Figure 3 · Four searches over time

**Image description** · [PDF p. 7](duodiscover-original.pdf#page=7)

The legend above the panels reads DuoDiscover, Claude Code and DuoDiscover single objective. Solid blue and red steps are the aggregate result. Dashed curves are the single-objective series. Those dashed curves print their names and do not print endpoint numbers. Each panel prints the solid endpoints.

Axes: every panel labels Search time (hours) and Gain over base (x). vLLM and FreeToken tick the clock at 0, 4, 8, 12, 16 and 20. SQLite and zstd tick it at 0, 2, 4, 6, 8 and 10. Vertical ticks are vLLM 1, 2, 3; FreeToken 1.0, 1.4, 1.8; SQLite 1.0, 1.2, 1.4; zstd 1.0, 1.1, 1.2.

| Panel | Printed solid endpoints | Printed dashed names |
| --- | --- | --- |
| (a) vLLM | 1.92x and 1.07x | First token, P99 decode, Power, Throughput. First token finishes highest, then P99 decode. Power and Throughput stay near 1×. |
| (b) FreeToken | 1.44x and 1.05x | Batch 8 and Batch 1. Batch 8 separates early and stays higher. |
| (c) SQLite | 1.38x and 1.12x | No dashed series. Several blue steps contribute. |
| (d) zstd | 1.16x and 1.05x | No dashed series. The axis is still labeled gain over base. |

**Caption.** Gain over the base code across search time. Thick lines: geometric mean over the objectives (DuoDiscover blue, Claude Code red). Dashed lines: individual DuoDiscover objectives.


We also tested strong baselines, including KDA (70.22% SOL, top-ranked in [MLSys 2026 Competition (2026)](#ref-48)). We further evaluate on Flash Attention 4 (FA4), designed for Blackwell GPUs ([Zadouri et al., 2026](#ref-74)) and not yet included in SOL-Exec. Across 24 B200 configurations, DuoDiscover achieves an 11.97% geometric-mean speedup over the FA4 reference, ahead of KDA (8.93%), NVIDIA’s AVO ([Chen et al., 2026a](#ref-12)) (4.11%), and cuDNN attention (1.30%).

Moving beyond GPUs, we first evaluate on JAXBench, covering 17 priority JAX/TPU kernels. DuoDiscover achieves a 4.62× geometric-mean speedup over the XLA baseline, ahead of PerfAgent (4.08×), Claude Code (3.82×), and OpenEvolve (2.66×). We further evaluate on the TPU-Inference suite ([vLLM Project, 2025](#ref-65)), which includes kernels from recent frontier models such as GLM-5.2 and Kimi K3, with reference implementations optimized by expert performance engineers.

Speedups here are measured against those optimized production Pallas kernels. DuoDiscover attains a 2.68× speedup, against 2.38× for Claude Code, 2.14× for PerfAgent, and 1.14× for OpenEvolve.

<a id="sec-3-2"></a>

### 3.2. Real-world case studies

Source · PDF pp. 7–8 · [PDF p. 7](duodiscover-original.pdf#page=7) · [PDF p. 8](duodiscover-original.pdf#page=8)

In this section, we investigate whether DuoDiscover can find performance headroom in heavily optimized real systems and competitions like vLLM ([Kwon et al., 2023](#ref-38), LLM serving), FreeToken ([Yang et al., 2026](#ref-72), on-device inference), SQLite[²](#fn-2) (embedded database), zstd[³](#fn-3) (compression), and data-prefetcher design for CPU microarchitectures ([Bera et al., 2026](#ref-7)), each of which has its own budget and baselines; all methods use four agents under the same budget, 20 hours for vLLM and FreeToken and 10 hours for SQLite and zstd.

Every confirmed edit passes the system’s or competition’s full test suite and correctness checks. Maintainers of vLLM and FreeToken helped with initial reviews of our results, checking correctness and ruling out obvious reward hacking, and part of the FreeToken solution is already merged upstream. Search and solution details are in [Appendix D](#sec-d).

**vLLM: Multi-Objective Serving under SLOs.** The task is to serve GLM-5.2 in NVFP4, NVIDIA’s 4-bit floating-point format, on an 8×B200 node under four competing service-level objectives (SLOs), namely 99th-percentile (p99) decode latency, first-token latency, GPU power, and throughput, scored by an 85-minute true evaluation. On this heavily tuned stack, four Claude Code agents improve neither p99 decode latency nor power and end at a 1.07× geometric mean after 12 true evaluations.

DuoDiscover advances all four ([Figure 3(a)](#figure-3)) and after 7 true evaluations lands a roughly 500-line, purely system-level solution at 1.92× geometric mean, with 2.94× lower p99 decode latency, 3.61× lower first-token latency, 21% lower power, and unchanged throughput.

<a id="fn-2"></a>

**2.** [https://www.sqlite.org](https://www.sqlite.org)


<a id="fn-3"></a>

**3.** [https://github.com/facebook/zstd](https://github.com/facebook/zstd)


**FreeToken: On-Device LLM Inference.** FreeToken is an open-source engine that serves mixture-of-experts (MoE) models on a single GPU by keeping most weights in host memory ([Yang et al., 2026](#ref-72)). The task is to serve GLM-5.2-NVFP4 (a 753B-parameter MoE model with 433 GB of weights) on a single 48 GB L40S GPU, scored by a 70-minute true evaluation of decode throughput at batch sizes 1 and 8.

Bound by CPU expert execution and PCIe transfers, Claude Code ends at 1.05× after 14 true evaluations. DuoDiscover finds complementary optimizations across the CPU expert path, GPU kernels, expert scheduling, and caching, and after 6 true evaluations ends at 1.17× at batch 1 and 1.76× at batch 8, a 1.44× geometric mean ([Figure 3(b)](#figure-3)).[⁴](#fn-4)

**SQLite and zstd.** Both are mature, heavily tuned C codebases, and zstd is the Zstandard lossless compression library. For SQLite, the task uses its own speedtest1 workload, and each 10-minute true evaluation rebuilds the engine, runs the 13,249-test suite twice, and checks hidden result hashes on unseen seeds and query shapes. DuoDiscover speeds up the bytecode engine, sorter, recursive-query path, and decimal conversion, ending at 1.38× against 1.12× for Claude Code, with 17 true evaluations against 45 ([Figure 3(c)](#figure-3)).

For zstd, each 15- to 25-minute true evaluation counts instructions across 16 workload configurations and requires byte-identical compressed output. DuoDiscover improves the optimal parser, match finder, and match compare, ending at a 1.16× instruction ratio against 1.05× for Claude Code, with 7 true evaluations against 21 ([Figure 3(d)](#figure-3)).

<a id="table-2"></a>

#### Table 2 · Prefetcher performance

[PDF p. 8](duodiscover-original.pdf#page=8)

**Caption.** Official DPC4 scores, geometric-mean performance gain over the reference core (610 traces for FullBW and LimitBW, 484 mixes for Multi-Core). BertiGO (the best human design) and ArchAgent v2 are as reported in the ArchAgent v2 paper ([Gonzalez et al., 2026](#ref-26)).

| Design | FullBW | LimitBW | Multi-Core | Overall |
| --- | --- | --- | --- | --- |
| BertiGO | +5.16% | +2.57% | +2.85% | +3.52% |
| ArchAgent v2 | +5.61% | +4.56% | +1.33% | +3.82% |
| DuoDiscover | +9.08% | +5.93% | +3.93% | +6.31% |


**Computer Architecture Design.** Following recent advances in autonomous chip design ([Goldie and Mirhoseini, 2024](#ref-25); [OpenAI, 2026](#ref-51); [Sankaralingam, 2026](#ref-54); [Team et al., 2026](#ref-63)), we evaluate DuoDiscover on data-prefetcher optimization, a CPU microarchitecture design problem. The task comes from DPC4 ([Bera et al., 2026](#ref-7)) ([Table 2](#table-2)), a well-established competition in which prefetchers are scored on a common simulator, workload traces, and storage budget. A single true evaluation takes up to 28 hours running over 1,700 simulations.

Performance is measured against the competition’s reference CPU, which already runs the best prior published prefetchers. Compared to ArchAgent v2 ([Gonzalez et al., 2026](#ref-26)), the previous best system on this task (built on AlphaEvolve), which evaluated over 12,000 prefetcher candidates over 40 days in the first of its five search stages, DuoDiscover delivers a 6.3% performance gain over the reference core (geometric mean across all three configurations), outperforming both it (+3.8%) and the best human design (+3.5%) while evaluating fewer candidates (8,000) over fewer days (16.7).

For scale, single-processor performance now improves by ≈3.5%/year ([Hennessy and Patterson, 2019](#ref-30)) and requires enormous investment[⁵](#fn-5). On multi-core workloads, DuoDiscover delivers a +3.9% gain, ahead of the best human design (+2.9%) and ArchAgent v2 (+1.3%). To our knowledge, DuoDiscover is the first autonomous system to outperform the human best on these multi-core cases, a step toward autonomous chip design ([Appendix D.5](#sec-d-5)).

<a id="sec-4"></a>

## 4. Analysis

Source · PDF pp. 8–10 · [PDF p. 8](duodiscover-original.pdf#page=8) · [PDF p. 9](duodiscover-original.pdf#page=9) · [PDF p. 10](duodiscover-original.pdf#page=10)

We evaluate DuoDiscover on 20 SWE-fficiency tasks and 50 SOL-Exec kernels, examining yardstick quality, search efficiency, variance, component ablations, and backbone generalization.

<a id="fn-4"></a>

**4.** Part of this solution is merged into FreeToken: [https://github.com/FlashML-org/FreeToken/pull/619](https://github.com/FlashML-org/FreeToken/pull/619).


<a id="fn-5"></a>

**5.** Designing a 5nm chip in 2020 cost over $540M ([Semiconductor Industry Association, 2022](#ref-56)).


<a id="table-3"></a>

#### Table 3 · Proxy speed and fidelity

[PDF p. 9](duodiscover-original.pdf#page=9)

**Caption.** Yardstick speed and fidelity across SWE-fficiency tasks and SOL-Exec kernels. Here Validated: targets whose yardstick passes the fidelity test. Invalidated: percentage invalidated later for drift. 𝜏: median rank correlation with the true evaluation.

| Workload | True evaluation | Yardstick | Faster by | Validated | Invalidated | τ |
| --- | --- | --- | --- | --- | --- | --- |
| SWE-fficiency tasks | 15 min | 40 s | 22× | 5.3 of 9.2 | 41% | 0.66 |
| SOL-Exec kernels | 14 min | 16 s | 53× | 11 of 15 | 45% | 0.76 |


<a id="figure-4"></a>

#### Figure 4 · Cost to reach a common score

**Image description** · [PDF p. 9](duodiscover-original.pdf#page=9)

Three panels share the vertical axis SOL score (%), with ticks 20, 40, 60 and 80. The legend in panel (a) reads Claude Code and DuoDiscover. Each panel prints the blue endpoint 80.80 and the red endpoint 69.12. A filled black dot and a vertical dashed line mark where the blue curve first reaches the red endpoint.

| Panel | Printed horizontal axis | Printed crossing label |
| --- | --- | --- |
| (a) | Search time (hours), ticks 0, 2, 4, 6, 8 | 2.8 h |
| (b) | Generated tokens (millions), log ticks 10^−1, 10^0, 10^1 | 0.9M |
| (c) | True evaluations, log ticks 10^0, 10^1, 10^2 | 13 |

The caption gives the token crossing as 0.93M. The plot rounds that same crossing to 0.9M. Red leads briefly at the start of panels (a) and (b). These 50 kernels are not the 235-kernel leaderboard in [Figure 5](#figure-5).

**Caption.** Best-so-far SOL (mean) over 50 kernels vs. (a) time, (b) tokens, and (c) true evaluations. DuoDiscover attains Claude Code’s score (69.12%) in 2.8 hours, 0.93M tokens and 13 true evaluations.


**Yardstick Quality.** Yardsticks score candidate edits 22× faster on repositories (40 s vs. 15 min) and 53× faster on kernels (16 s vs. 14 min) than true evaluations ([Table 3](#table-3)). Each measures only what its target affects, such as a shrunken input or a profiled hot loop, rather than the full workload. Yardsticks are validated on 5.3 of 9.2 repository targets and 11 of 15 kernel targets per task, and their rankings correlate closely with the true evaluation (median Kendall 𝜏 of 0.66 and 0.76).

As code evolves, rank drift invalidates 41% of repository yardsticks and 45% of kernel yardsticks. This wastes budget but never counts a false gain, since every reported gain is confirmed by a true evaluation. [Appendix F](#sec-f) reports yardstick quality by kind ([Table 15](#table-15)) and per-candidate fidelity ([Figure 12](#figure-12)).

**Search Efficiency.** DuoDiscover builds yardsticks in its first hour, then pulls ahead of Claude Code ([Figure 4](#figure-4)). On kernels, DuoDiscover equals Claude Code’s final 69.12% score in 2.8 hours using 74% fewer tokens (0.93M vs. 3.6M) and 83% fewer true evaluations (13 vs. 76), cutting run cost from $309 to $79.60 ([Appendix F.3](#sec-f-3)). While faster loops let agents generate more tokens per hour, DuoDiscover turns them into real gains, ending at 80.80% (4.4M tokens, 54 true evaluations) and leading on 41 of 50 kernels. On repositories, it passes Claude Code’s score in a median of 2.5 hours.

**Variance across Discovery Runs.** Across three seeds per task, DuoDiscover shows low run-to-run variance with final scores staying within ±1.12% of its per-kernel mean and ±1.8% of its per-task mean, against ±3.27% and ±5.21% for Claude Code. Most gains reproduce across seeds, with 78% on kernels and 81% on repositories.

**Component Ablations.** We add components incrementally ([Table 4](#table-4)) and remove orchestrator actions one by one ([Table 5](#table-5)). Target selection alone changes little, as true evaluations still bottleneck candidate testing. Untested yardsticks hurt because rank drift misguides search. The fidelity test recovers this loss (13.25×, 72.57%), co-discovery adds more (13.76×, 74.43%), and the orchestrator adds +1.17× and +6.37 SOL points, the largest single step on kernels, to the full DuoDiscover (14.93×, 80.80%).

Removing any single action costs 0.63 to 1.01× in repository speedup and 2.3 to 4.4 kernel points, hitting transfer hardest on repositories and candidate combination on kernels. The removal losses sum to more than the orchestrator’s net gain, so its actions depend on one another.

<a id="table-4"></a>

#### Table 4 · Adding components

[PDF p. 10](duodiscover-original.pdf#page=10)

**Caption.** Adding one component at a time, up to the full DuoDiscover (shaded).

| Configuration | SWE-fficiency (×) | SOL-Exec (% SOL) |
| --- | --- | --- |
| Claude Code (𝑁= 4) | 12.85 | 69.12 |
| + target | 12.71 | 69.68 |
| + yardstick (no fidelity test) | 10.33 | 66.91 |
| + fidelity test | 13.25 | 72.57 |
| + co-discovery | 13.76 | 74.43 |
| + orchestrator (DuoDiscover) | **14.93** | **80.80** |


<a id="table-5"></a>

#### Table 5 · Removing components

[PDF p. 10](duodiscover-original.pdf#page=10)

**Caption.** Removing one mechanism at a time from the full DuoDiscover (shaded).

| Configuration | SWE-fficiency (×) | SOL-Exec (% SOL) |
| --- | --- | --- |
| DuoDiscover (full) | **14.93** | **80.80** |
| −spawn and terminate | 14.10 | 77.93 |
| −allocate by progress | 14.30 | 78.23 |
| −brief | 14.28 | 78.49 |
| −transfer | 13.92 | 77.46 |
| −combine | 14.03 | 76.38 |


<a id="table-6"></a>

#### Table 6 · Agent backbones

[PDF p. 10](duodiscover-original.pdf#page=10)

**Caption.** Generalization across coding-agent backbones under the 8-hour, 4-agent budget.

| Configuration | SWE-fficiency (×) | SOL-Exec (% SOL) |
| --- | --- | --- |
| Claude Code/Opus 5 | 12.85 | 69.12 |
| +DuoDiscover | **14.93** | **80.80** |
| Antigravity/Gemini 3.8 Flash | 9.72 | 58.79 |
| +DuoDiscover | **12.66** | **73.26** |


**Backbone Coding-Agent Generalization.** We also run DuoDiscover on Antigravity/Gemini 3.8 Flash, a different coding-agent backbone, under the same 8-hour, 4-agent budget ([Table 6](#table-6)). With Antigravity, DuoDiscover raises repository speedup from 9.72× to 12.66× and kernel SOL score from 58.79% to 73.26%, corresponding to 1.30× and 1.25× gains, larger than the 1.16× and 1.17× gains with Claude Code/Opus 5.

DuoDiscover largely closes the gap between the two agents. With DuoDiscover, Antigravity/Gemini 3.8 Flash nearly matches Claude Code/Opus 5 on repositories (12.66× vs. 12.85×) and surpasses it on kernels (73.26% vs. 69.12%). As expected for the faster model, Gemini 3.8 Flash generates 32% more tokens, but its 6.7× lower per-token API cost makes the overall run 5.1× cheaper than Claude Code/Opus 5 ([Appendix F.3](#sec-f-3)).

The appendix extends this analysis. [Appendix E](#sec-e) scales the fleet from 1 to 16 agents and compares per-target yardsticks with a single task-wide evaluator, and [Appendix F](#sec-f) reports yardstick quality by kind, search behavior, the cost of a run, examples of discovered targets and yardsticks, and robustness to missing or unreliable yardsticks and noisy evaluations.

<a id="sec-5"></a>

## 5. Related work

Source · PDF pp. 10–11 · [PDF p. 10](duodiscover-original.pdf#page=10) · [PDF p. 11](duodiscover-original.pdf#page=11)

In this section, we describe three lines of related research: LLM-driven coding and discovery agents, LLM-generated tests and evaluators, and multi-fidelity optimization methods.

**Coding and discovery agents.** LLMs are increasingly used as operators for search and optimization, transforming automated code generation into an engine for scientific and algorithmic discovery. FunSearch ([Romera-Paredes et al., 2024](#ref-52)) was among the first methods of this kind and found new best-known constructions for combinatorics problems. AlphaEvolve ([Novikov et al., 2025](#ref-50)) scaled this into an autonomous pipeline that evolves a population of programs from programmatic feedback.

Subsequent work has extended this evolutionary approach along several axes: improving efficiency ([Jiang et al., 2026](#ref-33); [Lange et al., 2026](#ref-39)), dynamically adapting mutation strategies ([Cemri et al., 2026](#ref-9); [Liu et al., 2026](#ref-45)), optimizing the model weights with test-time reinforcement learning ([Wang et al., 2026b](#ref-67); [Yuksekgonul et al., 2026](#ref-73)), and overcoming local minima ([Yan et al., 2026](#ref-71)).

Discovery agents have been proposed for a variety of tasks, including repository-level runtime optimization ([Deng et al., 2026](#ref-17); [Lin et al., 2026b](#ref-44)), low-level kernel acceleration ([Chen et al., 2026a](#ref-12); [Dai et al., 2026](#ref-16); [Liao et al., 2026](#ref-42); [Luo et al., 2026](#ref-46); [Wang et al., 2026a](#ref-66); [Wei et al., 2025](#ref-68); [Zou et al., 2026](#ref-75)), and computer architecture discovery ([Blasberg et al., 2026](#ref-8); [Gonzalez et al., 2026](#ref-26); [Gupta et al., 2026](#ref-29)).

For some tasks, the cost of evaluations can be a major bottleneck for optimization. To mitigate this bottleneck, SIFT ([Fu et al., 2026](#ref-22)) uses the expensive evaluations only for the most promising solutions. While prior methods like AlphaEvolve allow users to specify cheaper checks ahead of the full evaluation, DuoDiscover is the first discovery agent that finds both the solution and cheap evaluators which are validated or invalidated during the discovery process.

**LLM-generated tests and evaluators.** Prior work has also used LLMs to synthesize test cases and evaluators to guide code search. Generated unit tests are used to rank candidate implementations ([Chen et al., 2023](#ref-10)) and to drive iterative refinement ([Chen et al., 2024](#ref-13); [Ehrlich et al., 2025](#ref-18); [Huang et al., 2023](#ref-32); [Ruan et al., 2025](#ref-53); [Shinn et al., 2023](#ref-59)). Alternatively, ExecCritic ([Tao et al., 2026](#ref-62)) freezes generated tests before changing the implementation so unverified checks cannot misguide revisions ([Chen et al., 2026b](#ref-14)).

While these works use LLMs and coding agents to construct software correctness tests, DuoDiscover extends this idea beyond correctness testing to discover cheap, target-specific yardsticks for fast optimization.

**Multi-fidelity optimization (MFO).** MFO methods balance cheap, approximate evaluations and expensive, accurate ones by spending most of the budget on a low-cost proxy and querying the expensive objective sparingly ([Li and Li, 2026](#ref-40)). There are two common approaches. The first is to fit a cheap surrogate model that predicts the objective and is corrected as real measurements arrive ([Chen et al., 2018](#ref-11); [Fernández-Godino et al., 2019](#ref-20); [Forrester et al., 2007](#ref-21); [Kandasamy et al., 2016](#ref-34); [Kennedy and O’Hagan, 2000](#ref-37)).

The second is adaptive resource allocation, which evaluates many candidates cheaply, then progressively concentrates budget on the promising ones and discards the rest ([Falkner et al., 2018](#ref-19); [Li et al., 2018](#ref-41)). Uniquely, our method uses agents to synthesize cheap proxy evaluators and validate or invalidate them during search.

<a id="sec-6"></a>

## 6. Conclusion

Source · [PDF p. 11](duodiscover-original.pdf#page=11)

Scaling autonomous discovery requires not only finding better solutions, but also discovering how to evaluate them efficiently. In this work, we have argued that search in this regime must discover both what to optimize (target) and a cheaper way to measure progress on it (yardstick). We present DuoDiscover, a bottom-up search system that builds on this idea for evaluation-bottlenecked settings.

Across two repository benchmarks, four kernel suites, and five real-world case studies, DuoDiscover demonstrates autonomous optimization across the computing stack, from software to chip architecture. More broadly, co-discovery, enabling agents to find their own targets and yardsticks, opens a path toward scaling autonomous discovery across science and engineering.

**Limitations.** While DuoDiscover accelerates optimization across diverse domains, it has two primary limitations. First, when no faithful yardstick can be constructed for a target, DuoDiscover falls back to standard search over the expensive true objective. Second, constructing yardsticks and running initial fidelity tests incurs an upfront warmup overhead, making DuoDiscover less advantageous under extremely short evaluation budgets.

<a id="acknowledgments"></a>

### Acknowledgments

Source · [PDF p. 11](duodiscover-original.pdf#page=11)

We thank our colleagues at Google Systems Research Group, Cloud AI Research, and across the broader AI and Infrastructure organization for valuable feedback and discussions.

<a id="references"></a>

## References

Source · PDF pp. 12–16 · [PDF p. 12](duodiscover-original.pdf#page=12) · [PDF p. 13](duodiscover-original.pdf#page=13) · [PDF p. 14](duodiscover-original.pdf#page=14) · [PDF p. 15](duodiscover-original.pdf#page=15) · [PDF p. 16](duodiscover-original.pdf#page=16)

<a id="ref-1"></a>

- M. S. Abdelfattah, A. Mehrotra, Ł. Dudziak, and N. D. Lane. Zero-cost proxies for lightweight NAS. In International Conference on Learning Representations, 2021. URL [https://openreview.net/forum?id=0cmMMy8J5q](https://openreview.net/forum?id=0cmMMy8J5q).

<a id="ref-2"></a>

- S. Agarwal, A. Krentsel, S. Liu, M. Cemri, A. Cheng, R. Meng, T. Pfister, C.-L. Li, S. Ratnasamy, A. Parameswaran, M. Zaharia, I. Stoica, and M. Lesani. Inductive deductive synthesis: Enabling ai to generate formally verified systems. arXiv preprint arXiv:2605.23109, 2026.

<a id="ref-3"></a>

- Y. Akhauri, J. P. Munoz, N. Jain, and R. Iyer. EZNAS: Evolving zero-cost proxies for neural architecture scoring. In Advances in Neural Information Processing Systems, 2022. URL [https://openreview.net/forum?id=lSqaDG4dvdt](https://openreview.net/forum?id=lSqaDG4dvdt).

<a id="ref-4"></a>

- G. M. Amdahl. Validity of the single processor approach to achieving large scale computing capabilities. In Proceedings of the April 18–20, 1967, Spring Joint Computer Conference (AFIPS), pages 483–485, 1967. doi: 10.1145/1465482.1465560.

<a id="ref-5"></a>

- Anthropic. Claude code. Computer software, 2025. URL [https://claude.com/product/claude-code](https://claude.com/product/claude-code). Terminal-based agentic coding tool. Accessed 2026-09.

<a id="ref-6"></a>

- R. Bera, K. Kanellopoulos, A. Nori, T. Shahroodi, S. Subramoney, and O. Mutlu. Pythia: A customizable hardware prefetching framework using online reinforcement learning. In MICRO-54: 54th Annual IEEE/ACM International Symposium on Microarchitecture, pages 1121–1137, 2021.

<a id="ref-7"></a>

- R. Bera, K. Kanellopoulos, and O. Mutlu. Dpc4 2026. [https://sites.google.com/view/dpc4-2026/home,](https://sites.google.com/view/dpc4-2026/home,) 2026.

<a id="ref-8"></a>

- A. Blasberg, V. Kypriotis, and D. Skarlatos. Agentic architect: An agentic ai framework for architecture design exploration and optimization. arXiv preprint arXiv:2604.25083, 2026.

<a id="ref-9"></a>

- M. Cemri, S. Agrawal, A. Gupta, S. Liu, A. Cheng, Q. Mang, A. Naren, L. E. Erdogan, K. Sen, M. Zaharia, A. Dimakis, and I. Stoica. AdaEvolve: Adaptive LLM driven zeroth-order optimization. arXiv preprint arXiv:2602.20133, 2026.

<a id="ref-10"></a>

- B. Chen, F. Zhang, A. Nguyen, D. Zan, Z. Lin, J.-G. Lou, and W. Chen. CodeT: Code generation with generated tests. In International Conference on Learning Representations, 2023.

<a id="ref-11"></a>

- T. Chen, T. Moreau, Z. Jiang, L. Zheng, E. Yan, M. Cowan, H. Shen, L. Wang, Y. Hu, L. Ceze, C. Guestrin, and A. Krishnamurthy. TVM: An automated end-to-end optimizing compiler for deep learning. In 13th USENIX symposium on operating systems design and implementation (OSDI 18), pages 578–594, 2018.

<a id="ref-12"></a>

- T. Chen, Z. Ye, B. Xu, Z. Ye, T. Liu, A. Hassani, T. Chen, A. Kerr, H. Wu, Y. Xu, Y.-J. Chen, H. Chen, A. Kane, R. Krashinsky, M.-Y. Liu, V. Grover, L. Ceze, R. Bringmann, J. Tran, W. Liu, F. Xie, M. Lightstone, and H. Shi. AVO: Agentic variation operators for autonomous evolutionary search. arXiv preprint arXiv:2603.24517, 2026a.

<a id="ref-13"></a>

- X. Chen, M. Lin, N. Schärli, and D. Zhou. Teaching large language models to self-debug. In International Conference on Learning Representations, 2024.

<a id="ref-14"></a>

- Z. Chen, Z. Sun, Y. Shi, C. Peng, X. Gu, D. Lo, and L. Jiang. Rethinking the value of agent-generated tests for LLM-based software engineering agents. arXiv preprint arXiv:2602.07900, 2026b.

<a id="ref-15"></a>

- A. Cheng, S. Liu, M. Pan, Z. Li, B. Wang, A. Krentsel, T. Xia, M. Cemri, J. Park, S. Yang, J. Chen, L. Agrawal, A. Desai, J. Xing, K. Sen, M. Zaharia, and I. Stoica. Barbarians at the gate: How AI is upending systems research. arXiv preprint arXiv:2510.06189, 2025.

<a id="ref-16"></a>

- W. Dai, H. Wu, Q. Yu, H.-a. Gao, J. Li, C. Jiang, W. Lou, Y. Song, H. Yu, J. Chen, W.-Y. Ma, Y.-Q. Zhang, J. Liu, M. Wang, X. Liu, and H. Zhou. CUDA agent: Large-scale agentic RL for high-performance CUDA kernel generation. arXiv preprint arXiv:2602.24286, 2026.

<a id="ref-17"></a>

- R. Deng, Y. Liu, B. Lipka, Y. Ma, X. Chen, T. Kaler, and J. Ganhotra. PerfAgent: Profiler-guided iterative refinement for repository-level code optimization. arXiv preprint arXiv:2607.19653, 2026.

<a id="ref-18"></a>

- R. Ehrlich, B. Brown, J. Juravsky, R. Clark, C. Ré, and A. Mirhoseini. CodeMonkeys: Scaling test-time compute for software engineering. arXiv preprint arXiv:2501.14723, 2025.

<a id="ref-19"></a>

- S. Falkner, A. Klein, and F. Hutter. BOHB: Robust and efficient hyperparameter optimization at scale. In Proceedings of the 35th International Conference on Machine Learning, volume 80 of Proceedings of Machine Learning Research, pages 1437–1446. PMLR, 10–15 Jul 2018. URL [https://proceedings.mlr.press/v80/falkner18a.html](https://proceedings.mlr.press/v80/falkner18a.html).

<a id="ref-20"></a>

- M. G. Fernández-Godino, C. Park, N. H. Kim, and R. T. Haftka. Issues in deciding whether to use multifidelity surrogates. AIAA Journal, 57(5):2039–2054, 2019. doi: 10.2514/1.J057750. URL [https://doi.org/10.2514/1.J057750](https://doi.org/10.2514/1.J057750).

<a id="ref-21"></a>

- A. I. J. Forrester, A. Sóbester, and A. J. Keane. Multi-fidelity optimization via surrogate modelling. Proceedings: Mathematical, Physical and Engineering Sciences, 463(2088):3251–3269, 2007. ISSN 13645021. doi: 10.1098/rspa.2007.1900. URL [http://www.jstor.org/stable/20209374](http://www.jstor.org/stable/20209374).

<a id="ref-22"></a>

- X. Fu, A. Kulanthaivelu, and Y. Yamada. Self improvement via fast tree-search. arXiv preprint arXiv:2609.19526, 2026.

<a id="ref-23"></a>

- L. Gao, J. Schulman, and J. Hilton. Scaling laws for reward model overoptimization. In International Conference on Machine Learning (ICML), pages 10835–10866, 2023.

<a id="ref-24"></a>

- N. Gober, G. Chacon, L. Wang, P. V. Gratz, D. A. Jimenez, E. Teran, S. Pugsley, and J. Kim. The championship simulator: Architectural simulation for education and competition. arXiv preprint arXiv:2210.14324, 2022.

<a id="ref-25"></a>

- A. Goldie and A. Mirhoseini. How alphachip transformed computer chip design. Google DeepMind Blog, 2024.

<a id="ref-26"></a>

- A. Gonzalez, R. Gupta, A. Jain, H. Alam, A. Novikov, P.-S. Huang, M. Balog, M. Eisenberger, S. Shirobokov, N. Vũ, H. Levy, B. Nikolić, S. Karandikar, M. Dixon, and P. Ranganathan. Archagent v2: A case study with the data prefetching championship. arXiv preprint arXiv:2608.09874, 2026.

<a id="ref-27"></a>

- Google. Google workload traces version 2. [https://console.cloud.google.com/storage/browser/external-traces-v2,](https://console.cloud.google.com/storage/browser/external-traces-v2,) 2025. Accessed: 2025-11-13.

<a id="ref-28"></a>

- Google. Gemini 3.8 flash: Model card. Google DeepMind Model Card, 2026. URL [https://deepmind.google/models/model-cards/gemini-3-8-flash/](https://deepmind.google/models/model-cards/gemini-3-8-flash/). Accessed: 2026-09-19.

<a id="ref-29"></a>

- R. Gupta, A. Jain, A. Gonzalez, A. Novikov, P.-S. Huang, M. Balog, M. Eisenberger, S. Shirobokov, N. Vũ, M. Dixon, B. Nikolić, P. Ranganathan, and S. Karandikar. Archagent: Agentic AI-driven computer architecture discovery. arXiv preprint arXiv:2602.22425, 2026.

<a id="ref-30"></a>

- J. L. Hennessy and D. A. Patterson. A new golden age for computer architecture. Communications of the ACM, 62(2):48–60, 2019.

<a id="ref-31"></a>

- M. Hollander, D. A. Wolfe, and E. Chicken. Nonparametric statistical methods. John Wiley & Sons, 2013.

<a id="ref-32"></a>

- D. Huang, J. M. Zhang, M. Luck, Q. Bu, Y. Qing, and H. Cui. AgentCoder: Multi-agent-based code generation with iterative testing and optimisation. arXiv preprint arXiv:2312.13010, 2023.

<a id="ref-33"></a>

- J. Jiang, T. Ding, and Z. Zhu. Deltaevolve: Accelerating scientific discovery through momentum-driven evolution. In Forty-third International Conference on Machine Learning, 2026. URL [https://openreview.net/forum?id=ownPRHrXMx](https://openreview.net/forum?id=ownPRHrXMx).

<a id="ref-34"></a>

- K. Kandasamy, G. Dasarathy, J. B. Oliva, J. Schneider, and B. Poczos. Gaussian process bandit optimisation with multi-fidelity evaluations. In Advances in Neural Information Processing Systems, volume 29. Curran Associates, Inc., 2016.

<a id="ref-35"></a>

- J. Karwowski, O. Hayman, X. Bai, K. Kiendlhofer, C. Griffin, and J. Skalse. Goodhart’s law in reinforcement learning. In International Conference on Learning Representations (ICLR), 2024.

<a id="ref-36"></a>

- M. G. Kendall. A new measure of rank correlation. Biometrika, 30(1–2):81–93, 1938. doi: 10.1093/biomet/30.1-2.81.

<a id="ref-37"></a>

- M. C. Kennedy and A. O’Hagan. Predicting the output from a complex computer code when fast approximations are available. Biometrika, 87(1):1–13, 2000. doi: 10.1093/biomet/87.1.1.

<a id="ref-38"></a>

- W. Kwon, Z. Li, S. Zhuang, Y. Sheng, L. Zheng, C. H. Yu, J. E. Gonzalez, H. Zhang, and I. Stoica. Efficient memory management for large language model serving with pagedattention. In Proceedings of the ACM SIGOPS 29th Symposium on Operating Systems Principles, 2023.

<a id="ref-39"></a>

- R. Lange, Y. Imajuku, and E. Cetin. Shinkaevolve: Towards open-ended and sample-efficient program evolution. In International Conference on Learning Representations, volume 2026, pages 74026–74078, 2026. URL [https://proceedings.iclr.cc/paper_files/paper/2026/file/7886b9bafe76c52fd568db10ff9772df-Paper-Conference.pdf](https://proceedings.iclr.cc/paper_files/paper/2026/file/7886b9bafe76c52fd568db10ff9772df-Paper-Conference.pdf).

<a id="ref-40"></a>

- K. Li and F. Li. Multi-fidelity methods for optimization: A survey. ACM Comput. Surv., 58(12), May 2026. ISSN 0360-0300. doi: 10.1145/3801959. URL [https://doi.org/10.1145/3801959](https://doi.org/10.1145/3801959).

<a id="ref-41"></a>

- L. Li, K. Jamieson, G. DeSalvo, A. Rostamizadeh, and A. Talwalkar. Hyperband: A novel bandit-based approach to hyperparameter optimization. Journal of Machine Learning Research, 18(185):1–52, 2018. URL [http://jmlr.org/papers/v18/16-558.html](http://jmlr.org/papers/v18/16-558.html).

<a id="ref-42"></a>

- G. Liao, H. Qin, Y. Wang, A. Golden, M. Kuchnik, Y. Yetim, R. Xiao, J. J. Ang, C. Fu, Y. He, S. Hsia, Z. Jiang, R. Levenstein, D. Li, L. Li, A. Mathews, V. Puvvada, F. Shi, N. Yan, X. Yu, U. Pashkevich, M. Steiner, C.-J. Wu, and G. Liu. KernelEvolve: Scaling agentic kernel coding for heterogeneous AI accelerators at Meta. In 2026 ACM/IEEE 53rd Annual International Symposium on Computer Architecture (ISCA), pages 733–747. IEEE, 2026. doi: 10.1109/ISCA66397.2026.00063.

<a id="ref-43"></a>

- E. Lin, S. Modi, S. K. S. Hari, Q. Huang, Z. Ye, N. Qin, F. Zhou, Y. Zhang, J. Wang, S. Damani, D. Peri, O. Xie, A. Kane, M. Maor, M. Behar, T. Cao, R. Mehta, V. Singh, V. S. Mailthody, T. Chen, Z. Ye, H. Chen, T. Chen, V. Grover, W. Chen, W. Liu, E. Chung, L. Ceze, R. Bringmann, C. Zeller, M. Lightstone, C. Kozyrakis, and H. Shi. SOL-ExecBench: Speed-of-light benchmarking for real-world GPU kernels against hardware limits. arXiv preprint arXiv:2603.19173, 2026a.

<a id="ref-44"></a>

- H. Lin, M. Maas, M. Roquemore, A. Hasanzadeh, F. Lewis, Y. Simonson, A. Shringi, H. Dai, P. Musau, T.-W. Yang, A. Yazdanbakhsh, D. Altınbüken, F. Papa, M. N. Edmonds, A. Patil, D. Schwarz, S. Chandra, C. Kennelly, M. Hashemi, and P. Ranganathan. ECO: An AI-Driven code efficiency optimizer for warehouse scale computers (operational systems). In 20th USENIX Symposium on Operating Systems Design and Implementation (OSDI 26), pages 589–625, Seattle, WA, July 2026b. USENIX Association. ISBN 978-1-939133-55-7. URL [https://www.usenix.org/conference/osdi26/presentation/lin-hannah](https://www.usenix.org/conference/osdi26/presentation/lin-hannah).

<a id="ref-45"></a>

- S. Liu, S. Agarwal, M. Maheswaran, M. Cemri, Z. Li, Q. Mang, A. Naren, E. Boneh, A. Cheng, M. Z. Pan, A. Du, K. Keutzer, A. Cheung, A. G. Dimakis, K. Sen, M. Zaharia, and I. Stoica. EvoX: Meta-evolution for automated discovery. arXiv preprint arXiv:2602.23413, 2026.

<a id="ref-46"></a>

- M. Luo, H. Li, F. Lin, H. Yi, and Z. Huang. Agentic kernel optimization: Generating state-of-the-art gpu kernels without hand-written cuda. arXiv preprint arXiv:2608.14560, 2026.

<a id="ref-47"></a>

- J. J. Ma, M. Hashemi, A. Yazdanbakhsh, K. Swersky, O. Press, E. Li, V. J. Reddi, and P. Ranganathan. SWE-fficiency: Can language models optimize real-world repositories on real workloads? arXiv preprint arXiv:2511.06090, 2025.

<a id="ref-48"></a>

- MLSys 2026 Competition. MLSys 2026 FlashInfer AI Kernel Generation Contest, 2026. URL [https://mlsys26.flashinfer.ai](https://mlsys26.flashinfer.ai).

<a id="ref-49"></a>

- A. Navarro-Torres, B. Panda, J. Alastruey-Benedé, P. Ibáñez, V. Viñals-Yúfera, and A. Ros. Berti: an accurate local-delta data prefetcher. In 2022 55th IEEE/ACM International Symposium on Microarchitecture (MICRO), pages 975–991. IEEE, 2022.

<a id="ref-50"></a>

- A. Novikov, N. Vũ, M. Eisenberger, E. Dupont, P.-S. Huang, A. Z. Wagner, S. Shirobokov, B. Kozlovskii, F. J. R. Ruiz, A. Mehrabian, M. P. Kumar, A. See, S. Chaudhuri, G. Holland, A. Davies, S. Nowozin, P. Kohli, and M. Balog. AlphaEvolve: A coding agent for scientific and algorithmic discovery. arXiv preprint arXiv:2506.13131, 2025.

<a id="ref-51"></a>

- OpenAI. Jalapeño’s first results show industry-leading speed and efficiency in ai inference, 2026. URL [https://openai.com/index/jalapeno-first-results/](https://openai.com/index/jalapeno-first-results/).

<a id="ref-52"></a>

- B. Romera-Paredes, M. Barekatain, A. Novikov, M. Balog, M. P. Kumar, E. Dupont, F. J. R. Ruiz, J. S. Ellenberg, P. Wang, O. Fawzi, P. Kohli, and A. Fawzi. Mathematical discoveries from program search with large language models. Nature, 625(7995):468–475, 2024. doi: 10.1038/s41586-023-06924-6.

<a id="ref-53"></a>

- H. Ruan, Y. Zhang, and A. Roychoudhury. SpecRover: Code intent extraction via LLMs. In IEEE/ACM International Conference on Software Engineering, 2025.

<a id="ref-54"></a>

- K. Sankaralingam. Computer architecture’s alphazero moment: Automated discovery in an encircled world. arXiv preprint arXiv:2604.03312, 2026.

<a id="ref-55"></a>

- A. Sehgal, J. Hou, A. Sarkar, I. Mantripragada, S. Chaudhuri, J. J. Sun, and Y. Yue. Formulacode: Evaluating agentic optimization on large codebases. arXiv preprint arXiv:2603.16011, 2026.

<a id="ref-56"></a>

- Semiconductor Industry Association. The growing challenge of semiconductor design leadership, 2022. URL [https://www.semiconductors.org/wp-content/uploads/2022/11/2022_The-Growing-Challenge-of-Semiconductor-Design-Leadership_FINAL.pdf](https://www.semiconductors.org/wp-content/uploads/2022/11/2022_The-Growing-Challenge-of-Semiconductor-Design-Leadership_FINAL.pdf).

<a id="ref-57"></a>

- A. Sharma. Openevolve: an open-source evolutionary coding agent, 2025. URL [https://github.com/algorithmicsuperintelligence/openevolve](https://github.com/algorithmicsuperintelligence/openevolve). GitHub repository.

<a id="ref-58"></a>

- Y. Shen, Y. Li, J. Zheng, W. Zhang, P. Yao, J. Li, S. Yang, J. Liu, and B. Cui. ProxyBO: Accelerating neural architecture search via Bayesian optimization with zero-cost proxies. In Proceedings of the AAAI conference on artificial intelligence, volume 37, pages 9792–9801, 2023. doi: 10.1609/aaai.v37i8.26169.

<a id="ref-59"></a>

- N. Shinn, F. Cassano, E. Berman, A. Gopinath, K. Narasimhan, and S. Yao. Reflexion: Language agents with verbal reinforcement learning. In Advances in Neural Information Processing Systems, volume 36, 2023.

<a id="ref-60"></a>

- S. Singh, A. Torres, and A. Ros. Pushing the limits of the berti prefetcher. 4th Data Prefetching Championship (DPC4), 2026.

<a id="ref-61"></a>

- J. Skalse, N. H. R. Howe, D. Krasheninnikov, and D. Krueger. Defining and characterizing reward gaming. In Advances in Neural Information Processing Systems (NeurIPS), volume 35, pages 9460–9471, 2022.

<a id="ref-62"></a>

- L. Tao, B. Peng, H. Wang, H. Wang, H. Cheng, W. Yao, Q. Wu, T. Ge, S. Li, and J. Gao. ExecCritic: Learn to test, test to improve for coding agents. arXiv preprint arXiv:2609.09133, 2026.

<a id="ref-63"></a>

- T. V. Team, R. Krishna, S. Krishna, and D. Chin. Design conductor 2.0: An agent builds a turboquant inference accelerator in 80 hours. arXiv preprint arXiv:2605.05170, 2026.

<a id="ref-64"></a>

- A. Tschand, C. Hong, J. Walker, N. Cai, S. Wang, S. Subramanian, S. Dev, V. J. Reddi, A. Yazdanbakhsh, and S. Sankaran. JAXBench: Benchmarking autonomous TPU kernel optimization. arXiv preprint arXiv:2607.20466, 2026.

<a id="ref-65"></a>

- vLLM Project. tpu-inference: Tpu inference for vllm, with unified jax and pytorch support, 2025. URL [https://github.com/vllm-project/tpu-inference](https://github.com/vllm-project/tpu-inference). GitHub repository. Accessed 2026-09-21.

<a id="ref-66"></a>

- S. Wang, N. Cai, C. Hoong, J. Walker, G. Kroiz, G. Vanica, D. Patil, A. Gavrilescu, H. Sipra, and S. Sankaran. MaxKernel: Agentic kernel generation for TPUs. arXiv preprint arXiv:2609.04523, 2026a.

<a id="ref-67"></a>

- Y. Wang, S.-R. Su, Z. Zeng, E. Xu, L. Ren, X. Yang, Z. Huang, X. He, L. Ma, B. Peng, H. Cheng, P. He, W. Chen, S. Wang, S. S. Du, and Y. Shen. Thetaevolve: Test-time learning on open problems. In Forty-third International Conference on Machine Learning, 2026b. URL [https://openreview.net/forum?id=XHP568OuIl](https://openreview.net/forum?id=XHP568OuIl).

<a id="ref-68"></a>

- A. Wei, T. Sun, Y. Seenichamy, H. Song, A. Ouyang, A. Mirhoseini, K. Wang, and A. Aiken. Astra: A multi-agent system for GPU kernel performance optimization. In NeurIPS 2025 Fourth Workshop on Deep Learning for Code, 2025. URL [https://openreview.net/forum?id=IZKZIcPaHz](https://openreview.net/forum?id=IZKZIcPaHz).

<a id="ref-69"></a>

- C. White, A. Zela, R. Ru, Y. Liu, and F. Hutter. How powerful are performance predictors in neural architecture search? In Advances in Neural Information Processing Systems, volume 34, pages 28454–28469. Curran Associates, Inc., 2021.

<a id="ref-70"></a>

- S. Xing, Y. Zhai, A. Jiang, Y. Dong, Y. Wu, Z. Ye, C. Ruan, Y. Huang, Y. Zhang, L. Yin, A. Bayyapu, L. Ceze, and T. Chen. FlashInfer-Bench: Building the virtuous cycle for AI-driven LLM systems. In Proceedings of Machine Learning and Systems, volume 8, pages 2016–2064. MLSys, 2026.

<a id="ref-71"></a>

- M. Yan, B. Peng, B. Coleman, Z. Chen, Z. Xie, S. Chen, Z. He, N. Sachdeva, I. Ye, W. Wang, C. Wang, E. H. Chi, F. Pereira, W.-C. Kang, D. Z. Cheng, and B. Wang. PACEvolve: Enabling long-horizon progress-aware consistent evolution. In ICLR 2026 Workshop on Lifelong Agents: Learning, Aligning, Evolving, 2026.

<a id="ref-72"></a>

- S. Yang, X. Fan, M. Pan, H. Xi, Z. Wang, S. Sun, K. Keutzer, S. Han, M. Zaharia, C. Xu, and I. Stoica. Freetoken: Efficient edge-native moe serving with bandwidth-adaptive execution. arXiv preprint arXiv:2608.16157, 2026.

<a id="ref-73"></a>

- M. Yuksekgonul, D. Koceja, X. Li, F. Bianchi, J. McCaleb, X. Wang, J. Kautz, Y. Choi, J. Zou, C. Guestrin, and Y. Sun. Learning to discover at test time. In Forty-third International Conference on Machine Learning, 2026. URL [https://openreview.net/forum?id=96zNuQrH9Y](https://openreview.net/forum?id=96zNuQrH9Y).

<a id="ref-74"></a>

- T. Zadouri, M. Hoehnerbach, J. Shah, V. Thakkar, and T. Dao. FlashAttention-4: Algorithm and kernel pipelining co-design for asymmetric hardware scaling. In Proceedings of Machine Learning and Systems, volume 8, pages 912–926. MLSys, 2026.

<a id="ref-75"></a>

- D. Zou, L. Zhu, and Y. Dong. KDA: Kernel design agents for high-performance cuda kernels, 2026. URL [https://github.com/NVlabs/kda](https://github.com/NVlabs/kda). GitHub repository.

<a id="appendix"></a>

## Appendix

Source · [PDF p. 17](duodiscover-original.pdf#page=17)

<a id="sec-a"></a>

## A. Method details

Source · [PDF p. 17](duodiscover-original.pdf#page=17)

This appendix expands [§2](#sec-2), and the notation dictionary is given in [Table 7](#table-7). A target is what an agent optimizes, a region of the code, and a yardstick is the cheap scorer the agent builds for it ([§2.2](#sec-2-2)); choosing the two together is co-discovery. The fidelity test is the orchestrator’s rank-correlation test of a yardstick against 𝑓, repeated after every true evaluation. A yardstick that has passed it is validated, and one that fails it after having passed is invalidated ([§2.4](#sec-2-4)). The orchestrator is an LLM, with supporting code, that coordinates the agents and runs the fidelity test ([§2](#sec-2)).

<a id="table-7"></a>

#### Table 7 · Notation

[PDF p. 17](duodiscover-original.pdf#page=17)

**Caption.** Notation of [§2](#sec-2), in the order it is introduced.

| Symbol | Meaning | Defined in |
| --- | --- | --- |
| 𝑥, X | a program state (a version of the code); the set of all states | [§2.1](#sec-2-1) |
| 𝑥₀ | the initial program | [§2.1](#sec-2-1) |
| 𝑓 | the true evaluation, 𝑓: X → ℝ ∪ {⊥}, higher is better; ⊥ means the state fails the task’s correctness check | [§2.1](#sec-2-1) |
| c<sub>f</sub> | the cost of one call to 𝑓, measured as its running time | [§2.1](#sec-2-1) |
| 𝑁 | the number of agents in a run | [§2.1](#sec-2-1) |
| 𝑇, X<sub>T</sub> | a target (a region of the code); the states reachable by editing only inside 𝑇 | [§2.2](#sec-2-2) |
| w<sub>T</sub> | the agent’s rough guess of the share of the true score that 𝑇 accounts for | [§2.2](#sec-2-2) |
| g<sub>T</sub> | the yardstick for 𝑇, g<sub>T</sub>: X<sub>T</sub> → ℝ ∪ {⊥} | [§2.2](#sec-2-2) |
| c<sub>g</sub>, 𝑟 = c<sub>f</sub>/c<sub>g</sub> | the cost of one yardstick run; how many yardstick runs fit in one true evaluation | [§2.2](#sec-2-2) |
| 𝜏 | Kendall’s rank correlation between g<sub>T</sub> and 𝑓 over the resolved pairs ([Eq. 1](#eq-1)) | [§2.4](#sec-2-4) |


<a id="sec-a-1"></a>

### A.1. Fidelity test details

Source · PDF pp. 17–18 · [PDF p. 17](duodiscover-original.pdf#page=17) · [PDF p. 18](duodiscover-original.pdf#page=18)

This section gives the details of the fidelity test of [§2.4](#sec-2-4): how the noise floor is measured, which statistic and significance test we use, and when a yardstick is validated or invalidated and what follows.

Let 𝑆 = {𝑥₁, …, 𝑥ₙ} be the states scored by both 𝑓 and the current yardstick, pooled across all agents that share the yardstick, and let σ̂ be the relative evaluation noise, estimated from repeated true evaluations of the same state. Only pairs that the true evaluation itself can resolve are counted:

<a id="eq-1"></a>

**Equation (1)**

$$
P_{\hat{\sigma}}(S)=\{(i,j) : |f(x_i)-f(x_j)|>2\hat{\sigma}\,\bar f_{ij}\},\qquad \tau(g_T,f)=\frac{n_c-n_d}{n_c+n_d}.
$$

where f̄<sub>ij</sub> is the mean score of the pair, and n<sub>c</sub> and n<sub>d</sub> count the pairs in 𝑃σ̂ (𝑆) that g<sub>T</sub> orders the same way as 𝑓 and the opposite way, respectively (pairs tied under the yardstick are excluded). Two states within noise of each other can therefore neither add to nor subtract from the correlation. Throughout this appendix, 𝜏 means this restricted statistic.

**Noise floor.** The relative evaluation noise σ̂ is measured from the run itself. Whenever the same snapshot (identified by a content hash of its source files) has been evaluated more than once, the residuals of log 𝑓 across those evaluations are pooled over all such snapshots, and σ̂ is the 95% upper confidence bound on their standard deviation, so that a lucky low sample cannot understate the noise.

Until at least one snapshot has been evaluated twice, the noise is unmeasured and no yardstick is validated. A minimum separation of 1% applies in any case, so that sub-percent jitter never counts as a resolved difference. A pair of states is resolved when its true scores differ by more than 2σ̂ times their mean ([Eq. 1](#eq-1)).

<a id="table-8"></a>

#### Table 8 · Task and evaluation budgets

[PDF p. 18](duodiscover-original.pdf#page=18)

**Caption.** The benchmarks, with their task type, score, comparison baseline, task count 𝑛, budget, and true-evaluation time. On each benchmark, every method we run shares the same hardware, budget, agent count (four), and concurrency limit (four concurrent true evaluations on the benchmarks, one on the case studies). A true evaluation is one sequential run of the full workload, so adding machines cannot shorten it. The data-prefetcher study is the exception. It uses three agents, runs its traces in parallel, and takes its baselines as reported rather than rerun.

| Benchmark | Task | Score | Compares against | 𝑛 | Budget | Eval time |
| --- | --- | --- | --- | --- | --- | --- |
| FormulaCode | repo runtime | speedup (×) | base code | 25 | 8 h / 24 h | 7 min - 6.8 h |
| SWE-fficiency | repo runtime | speedup (×) | base code | 100 | 8 h | 15 min (3 to 93) |
| SOL-Exec | GPU kernel | % of SOL | hardware peak | 235 | 8 h | 14 min (2 to 60) |
| JAXBench | kernel | speedup (×) | XLA baseline | 17 | 8 h | 17 min (7 to 32) |
| TPU-Inference | kernel | speedup (×) | optimized Pallas kernel | 7 | 10 h | 3 min (1 to 8) |
| FA4 | kernel | % over FA4 | Flash Attention 4 | 1 | 8 h | 4 min |
| vLLM | open-source | geomean gain (×) | tuned, unmodified vLLM | 1 | 20 h | about 85 min |
| FreeToken | open-source | geomean gain (×) | unmodified FreeToken | 1 | 20 h | about 70 min |
| SQLite | open-source | speedup (×) | base code | 1 | 10 h | about 10 min |
| zstd | open-source | instruction ratio (×) | base code | 1 | 10 h | 15 to 25 min |
| Data prefetcher | hardware design | speedup (×) | reference core | 1 | 16.7 d | up to 28 h |


**Statistic and significance test.** Rank correlation between a proxy and the objective is a commonly used test ([Abdelfattah et al., 2021](#ref-1); [Akhauri et al., 2022](#ref-3); [Shen et al., 2023](#ref-58); [White et al., 2021](#ref-69)). All runs in this paper use Kendall’s 𝜏 ([Kendall, 1938](#ref-36)) over the resolved pairs, with yardstick ties excluded, and a one-sided permutation test in each direction. The test permutes the yardstick scores across states and recomputes the restricted 𝜏 under each permutation; the 𝑝-value is the share of permutations at or beyond the observed value.

**When a yardstick is validated or invalidated.** A yardstick is *validated* when the noise has been measured, at least 𝑚 = 6 distinct states resolve beyond it, 𝜏 ≥ 𝜏_min = 0.5, and the permutation test rejects independence at level 𝛼 = 0.05. Until then the yardstick is simply *untested*, and the agent is told what evidence would settle the question, typically more confirmed states that are far apart. A yardstick is *invalidated* when it has that much evidence yet 𝜏 < 𝜏_min. A significantly negative 𝜏 also forces a switch to a different kind of yardstick at once.

After an invalidation, the orchestrator stops spending true evaluations on confirming states climbed under that yardstick, and the agent either rebuilds the yardstick or moves on to a new target. The agent sees the measured 𝜏 and the ratio 𝑟 whenever it is launched, and it may rebuild on its own before the test has reached a conclusion. If no yardstick for the target validates, the agent scores candidates with 𝑓 alone.

<a id="sec-b"></a>

## B. Benchmark and baseline details

Source · [PDF p. 18](duodiscover-original.pdf#page=18)

This appendix expands the setup of [§3](#sec-3). It lists the benchmarks ([Table 8](#table-8)) and how each baseline was run ([Table 9](#table-9)).

<a id="sec-b-1"></a>

### B.1. Benchmarks

Source · PDF pp. 18–19 · [PDF p. 18](duodiscover-original.pdf#page=18) · [PDF p. 19](duodiscover-original.pdf#page=19)

We report every benchmark in [Table 8](#table-8): its score, reference, task count, budget, and true-evaluation time. On SOL-Exec, the unmodified reference code averages 26% of SOL over the 235 kernels.

**Hardware.** SOL-Exec and FA4 kernels run and are evaluated on NVIDIA B200 GPUs, one GPU per kernel. TPU-Inference and JAXBench kernels run on TPU v6e. Repository tasks are timed one per machine, on 16-vCPU, 32 GB nodes for SWE-fficiency and 2-vCPU, 4 GB nodes for FormulaCode. The case studies use an 8×B200 node for vLLM, one 48 GB L40S, with the model’s 433 GB of weights in host memory, for FreeToken, and a 44-vCPU node for SQLite and zstd ([Appendix D](#sec-d)).

The data-prefetcher study runs on the ChampSim simulator ([Gober et al., 2022](#ref-24)) on a 3000-vCPU cluster in three configurations, one core at full bandwidth, one bandwidth-limited, and four cores sharing memory. Every method we run on a benchmark uses the same hardware, and the true-evaluation times in [Table 8](#table-8) are measured on it.

<a id="table-9"></a>

#### Table 9 · Comparison methods

[PDF p. 19](duodiscover-original.pdf#page=19)

**Caption.** Summary of baseline methods, benchmark coverage, and execution configurations.

| Baseline | Benchmarks | Setup |
| --- | --- | --- |
| Claude Code | all | Four independent agents on Opus 5, same prompt as DuoDiscover, each on its own copy of the code. Every candidate scored by a true evaluation. Best of four reported. |
| OpenEvolve | all | On FormulaCode and SWE-fficiency we run OpenEvolve-Agentic, with the mutation operator replaced by a coding agent so it can edit whole codebases. On the kernel suites, unmodified OpenEvolve. Both run on Opus 5 under the same budget and true-evaluation setup as the other baselines. True evaluation as fitness, best of four independent runs reported. |
| PerfAgent | all | Our reimplementation on Opus 5, four agents. Each profiles with the task’s profiler, edits the hottest region, re-profiles. Every candidate scored by a true evaluation. |
| KDA | SOL-Exec, FA4 | Run by us, 8-hour budget, same hardware. Same model and agents as DuoDiscover, run as KDA kernel agents. |
| AVO | FA4 | As reported in the AVO paper. |
| cuDNN | FA4 | NVIDIA’s attention kernels, no search. As reported in the AVO paper. |
| Antigravity | SWE-fficiency, SOL-Exec | Antigravity harness on Gemini 3.8 Flash, run as Claude Code above, on the 20-task and 50-kernel sample ([§4](#sec-4)). |
| ArchAgent v2 | data prefetcher | AlphaEvolve-based system; its first of five search stages alone ran over 40 days and evaluated 12,000+ candidates. Numbers as reported ([Gonzalez et al., 2026](#ref-26)). |
| BertiGO | data prefetcher | Best human-designed prefetcher, no search ([Singh et al., 2026](#ref-60)). Numbers as reported in the ArchAgent v2 paper ([Gonzalez et al., 2026](#ref-26)). |


**Budget.** On the benchmarks every method gets 8 hours (24 hours on the FormulaCode tasks whose true evaluation exceeds 2 hours, and 10 hours on TPU-Inference), four agents, and at most four concurrent true evaluations. The other four case studies run true evaluations one at a time, since each uses a single machine (the 8-GPU node for vLLM, the L40S for FreeToken, and one node for SQLite and zstd).

The data-prefetcher study instead runs true evaluations in parallel on a cluster, each fanning its 610 traces and 484 mixes across cores, so we report both its wall-clock time and its total CPU-hours ([Appendix D.5](#sec-d-5)). The orchestrator also manages the agent and evaluation budget, directing more agents and true evaluations toward the targets that are making progress; the “allocate by progress” ablation in [Table 5](#table-5) removes this.

<a id="sec-b-2"></a>

### B.2. Baselines

Source · [PDF p. 19](duodiscover-original.pdf#page=19)

[Table 9](#table-9) details each evaluated baseline alongside its execution setup. Every baseline executed within our benchmark suite shares DuoDiscover’s hardware setup, budget (8 hours on the benchmarks and 20 or 10 hours on the case studies, with per-benchmark exceptions in [Table 8](#table-8)), agent count, base code, task prompts, and true-evaluation procedures. Every method we run is evaluated on the full set of each benchmark it targets, all 100 SWE-fficiency tasks or all 235 SOL-Exec kernels, except Antigravity, which runs on the 20-task and 50-kernel sample. The FA4 numbers for AVO and cuDNN are adopted directly from the AVO paper.

<a id="table-10"></a>

#### Table 10 · FormulaCode tasks

[PDF p. 20](duodiscover-original.pdf#page=20)

**Caption.** Speedup comparison across 25 tasks for FormulaCode. Entries report geometric mean speedups (higher is better). The best result in each row is bold. Mean Speedup is the arithmetic mean of the task scores, and Wins counts first-place finishes.

| Task | OpenEvolve | Claude Code | PerfAgent | DuoDiscover |
| --- | --- | --- | --- | --- |
| TileDB-Py_2206 | 1.175 | 1.627 | 1.461 | **1.730** |
| uxarray_1249 | 1.116 | 3.207 | 4.093 | **6.076** |
| networkx_6879 | 1.430 | 3.349 | 2.310 | **3.554** |
| networkx_7181 | 1.056 | 1.652 | 1.566 | **2.627** |
| networkx_7249 | 1.420 | 2.137 | 1.984 | **3.666** |
| networkx_7595 | 1.015 | 1.607 | 2.237 | **2.616** |
| networkx_7971 | 1.008 | **2.557** | 1.647 | 2.182 |
| networkx_8077 | 1.098 | 1.815 | 1.990 | **2.218** |
| networkx_8206 | 1.001 | 1.341 | **1.404** | 1.305 |
| PyBOP_301 | 1.707 | **2.748** | 2.557 | 2.108 |
| bottleneck_329 | 1.038 | **1.478** | 1.385 | 1.193 |
| pymc_6711 | 1.742 | 2.682 | 2.913 | **3.947** |
| pymc_7578 | 1.585 | **2.527** | 2.334 | 2.399 |
| shapely_2283 | 1.068 | 2.034 | 1.078 | **2.097** |
| flox_300 | 1.049 | 1.145 | **3.292** | 2.064 |
| flox_360 | 1.075 | **2.416** | 1.004 | 2.344 |
| flox_415 | 1.052 | 1.005 | 2.067 | **2.281** |
| xdsl_4909 | 1.357 | 1.826 | 1.776 | **1.971** |
| pandas_51344 | 1.015 | 1.023 | 1.031 | **1.039** |
| pandas_53397 | 1.006 | 1.045 | 1.036 | **1.089** |
| pandas_55104 | 1.016 | 0.993 | **1.068** | 1.041 |
| pandas_57651 | 1.002 | 1.020 | 1.027 | **1.061** |
| pandas_59647 | 1.001 | 1.024 | 1.029 | **1.131** |
| pandas_60461 | 1.004 | **1.132** | 1.028 | 1.052 |
| pandas_62623 | 0.999 | 1.071 | 1.028 | **1.100** |
| Mean Speedup | 1.161 | 1.778 | 1.774 | **2.156** |
| Wins (out of 25) | 0 | 6 | 3 | **16** |


<a id="sec-c"></a>

## C. Extended main results

Source · [PDF p. 20](duodiscover-original.pdf#page=20)

This appendix expands [§3.1](#sec-3-1), one subsection per benchmark in the order of [Table 1](#table-1).

<a id="sec-c-1"></a>

### C.1. FormulaCode

Source · [PDF p. 20](duodiscover-original.pdf#page=20)

Per-task scores for every method on the 25 FormulaCode tasks can be seen in [Table 10](#table-10). Each task provides a snapshot of the repository just before the human expert PR, the original issue and discussion context, correctness tests, and a suite of community-maintained Airspeed Velocity (ASV) performance benchmarks. FormulaCode exposes an average of 264 performance workloads per task and scores a solution by its geometric-mean speedup across these workloads. DuoDiscover beats the other baselines in 16 out of 25 tasks, with 21% higher mean speedup across the selected tasks.

<a id="sec-c-2"></a>

### C.2. SWE-fficiency

Source · [PDF p. 20](duodiscover-original.pdf#page=20)

A true evaluation runs the repository’s own tests that cover the changed code and times the task’s workload. A candidate that fails a test scores base speed, and a score of 1.00 means no gain over the base code. DuoDiscover’s final patch passes the tests on all 100 tasks.

<a id="figure-5"></a>

#### Figure 5 · Placements across 235 kernels

**Image description** · [PDF p. 21](duodiscover-original.pdf#page=21)

The legend reads 1st, 2nd, 3rd, 4th+ and Mean SOL, in blue, green, orange and gray. The horizontal axis is Kernels (of 235), with ticks 0, 50, 100, 150, 200 and 235. Read across each row. A dash in the table below means the chart draws the segment but prints no number. Mean SOL is printed at the right of each bar.

| Method | First (blue) | Second (green) | Third (orange) | Fourth or lower (gray) | Mean SOL |
| --- | ---: | ---: | ---: | ---: | ---: |
| DuoDiscover | 121 | 61 | 30 | 23 | 79.74% |
| SF Tensor | 41 | 65 | 63 | 66 | 78.95% |
| Geometric | — | 25 | 42 | 156 | 76.59% |
| Hyra | — | — | — | 199 | 74.01% |
| ac4k | — | — | — | 206 | 76.01% |

Hyra has fewer finishes outside the top three than ac4k, yet ac4k has a higher mean SOL.

**Caption.** Per-kernel finishing position of the top five SOL-Exec entries, with mean SOL at the bar.


<a id="table-11"></a>

#### Table 11 · Flash Attention 4

[PDF p. 21](duodiscover-original.pdf#page=21)

**Caption.** Geometric-mean speedup over Flash Attention 4 across the 24 FA4 configurations. cuDNN and AVO are as reported in the AVO paper ([Chen et al., 2026a](#ref-12)). The rest are our runs.

| Method | Speedup over FA4 (%) |
| --- | --- |
| FA4 | 0.00 |
| cuDNN | 1.30 |
| AVO | 4.11 |
| KDA | 8.93 |
| Claude Code | 7.05 |
| PerfAgent | 6.86 |
| OpenEvolve | 1.48 |
| DuoDiscover (ours) | 11.97 |


<a id="sec-c-3"></a>

### C.3. SOL-Exec

Source · [PDF p. 21](duodiscover-original.pdf#page=21)

On September 10, 2026, DuoDiscover held first place on the public SOL-Exec leaderboard ([Figure 5](#figure-5)), with a mean SOL score of 79.74% over all 235 kernels against 78.95% for the second entry. The entry is our single 8-hour, four-agent run per kernel from [Table 1](#table-1), submitted once. Every method’s SOL scores are computed by the same public leaderboard. The lead comes from breadth rather than a few kernels ([Figure 5](#figure-5)).

DuoDiscover ranks in the top three on 212 of the 235 kernels, the second entry on 169, and it holds first place on 121 kernels against the runner-up’s 41. Across the leaderboard’s four collections it is first on L1, L2 and FlashInfer and second on Quant.

<a id="sec-c-4"></a>

### C.4. FA4

Source · [PDF p. 21](duodiscover-original.pdf#page=21)

We compare every method on the 24 FA4 configurations, each scored as a speedup over Flash Attention 4, and present the geometric mean in [Table 11](#table-11) and the per-configuration speedups in [Figure 6](#figure-6). DuoDiscover is 11.97% faster than Flash Attention 4, ahead of KDA at 8.93%, Claude Code at 7.05%, PerfAgent at 6.86%, OpenEvolve at 1.48%, and the two entries reported in the AVO paper, AVO at 4.11% and cuDNN at 1.30%.

<a id="sec-c-5"></a>

### C.5. JAXBench

Source · PDF pp. 21–22 · [PDF p. 21](duodiscover-original.pdf#page=21) · [PDF p. 22](duodiscover-original.pdf#page=22)

We evaluate every method on all 17 priority kernels of JAXBench ([Tschand et al., 2026](#ref-64)), a suite of production JAX/TPU operators drawn from models such as Llama-3.1, DeepSeek-V3, Mixtral-8x7B, Mamba-2, and RetNet (attention variants, mixture-of-experts, general matrix multiplication (GEMM), normalization, and more). Each kernel is evaluated on 13 input shapes taken from production use, with random seeds that the agent never sees.

The correctness gate adopts SOL-Exec’s setup ([Lin et al., 2026a](#ref-43)): a candidate passes only if at least 98% of its output elements lie within a tolerance, set per data type, of the XLA baseline’s output. Its score is the geometric-mean speedup over that baseline across the 13 shapes (XLA = 1.00×). The per-method geometric means are in [Table 1](#table-1).

<a id="figure-6"></a>

#### Figure 6 · Attention speed by sequence length

**Image description** · [PDF p. 22](duodiscover-original.pdf#page=22)

The legend reads FA4 as a black line, cuDNN in red, AVO in orange, KDA in green, Claude Code in cyan and DuoDiscover in dark blue. Columns are config = MHA, config = GQA4 and config = GQA8. The upper row is labeled causal = False and the lower row causal = True. Each panel labels Speedup (%) with ticks 0, 5, 10, 15 and 20, and Sequence length with 4K, 8K, 16K and 32K. The zero line is Flash Attention 4. No bar prints a numeric value.

| [Figure 6](#figure-6) panel | 4K | 8K | 16K | 32K |
| --- | --- | --- | --- | --- |
| Noncausal MHA | DuoDiscover | KDA | DuoDiscover | DuoDiscover |
| Noncausal GQA4 | DuoDiscover | DuoDiscover | DuoDiscover | DuoDiscover |
| Noncausal GQA8 | DuoDiscover | DuoDiscover | DuoDiscover | DuoDiscover |
| Causal MHA | DuoDiscover | DuoDiscover | DuoDiscover | DuoDiscover |
| Causal GQA4 | DuoDiscover | DuoDiscover | DuoDiscover | DuoDiscover |
| Causal GQA8 | DuoDiscover | KDA† | DuoDiscover | DuoDiscover |

The two exceptions to the dark blue lead both occur at 8K. The red cuDNN bars fall below zero in several noncausal groups. The tallest dark blue bar, causal GQA4 at 4K, clears the 20% tick.

† The leading bars differ by less than 0.25 PDF point in height. This flag describes the drawing only. The chart prints no individual bar values.

**Caption.** Speedup over Flash Attention 4 on each of the 24 FA4 configurations.


<a id="sec-c-6"></a>

### C.6. TPU-Inference

Source · PDF pp. 22–23 · [PDF p. 22](duodiscover-original.pdf#page=22) · [PDF p. 23](duodiscover-original.pdf#page=23)

The TPU-Inference results cover 7 production TPU kernels provided by the vLLM TPU-inference project ([vLLM Project, 2025](#ref-65)), including DeepSeek-V4 multi-head latent attention (MLA) variants, DeepSeek-V4 and GLM-5.2 stream-index top-𝑘, and Kimi Delta Attention (KDA). The speedup obtained on each configuration of every kernel is plotted in [Figure 7](#figure-7). The configurations include representative prefill and decode inference settings.

These kernels were chosen after correspondence with the vLLM TPU-inference team because they cover a variety of important kernels from recent open frontier models and have mature testing and benchmarking scripts available. Note that, at the time of writing, the KDA kernel is not part of the public TPU-inference GitHub repository yet. The kernel was provided to us through correspondence with the vLLM TPU-inference team.

The reference implementation for each kernel is the optimized production Pallas kernel, so a speedup of 1.00× means no improvement over already-tuned code; unlike JAXBench, the denominator is not XLA, and the two suites should not be compared. Every method ran with a 10-hour budget and four agents (for DuoDiscover, three explorers and one control). Each kernel is scored by the geometric mean over its configurations, and the reported score is the geometric mean over the 7 kernels, the same convention as JAXBench: 2.68× for DuoDiscover, 2.38× for Claude Code, 2.14× for PerfAgent, and 1.14× for OpenEvolve ([Table 1](#table-1)).

DuoDiscover is first on 5 of the 7 kernels. PerfAgent is ahead on DeepSeek-V4 MLA and Claude Code on DeepSeek-V4 MLA SWA.

<a id="figure-7"></a>

#### Figure 7 · Seven TPU kernel families

**Image description** · [PDF p. 23](duodiscover-original.pdf#page=23)

Seven panels, titled DeepSeek-v4 MLA, DeepSeek-v4 MLA SWA, DeepSeek-v4 Sparse MLA, DeepSeek-v4 Masked Dense MLA, DeepSeek-v4 Stream Index Top-k, GLM-5.2 Stream Index Top-k and Kimi Delta Attention (KDA). The legend reads Pallas reference as a black line, OpenEvolve in red, PerfAgent in orange, Claude Code in green and DuoDiscover in blue. Each panel labels Speedup (x) and Config. Printed vertical ticks are MLA 0, 2, 4, 6; MLA SWA 0.0, 0.5, 1.0, 1.5; Sparse MLA 0, 5, 10, 15; Masked Dense MLA 0, 1, 2, 3; Stream Index Top-k 0, 20, 40, 60; GLM-5.2 0, 10, 20; Kimi 0, 1, 2, 3. Configuration numbers restart in each panel. No bar prints a numeric value.

The black line marks parity with Pallas. Each column below is a configuration number and each cell identifies the tallest bar. The scales vary by panel, so equal bar heights in different panels are not equal speedups. MLA SWA has bars above its 1.5 tick. Sparse MLA’s first two blue bars pass the 15 tick. The Stream Index Top-k spike at configuration 4 passes the 60 tick. The GLM-5.2 spike is at configuration 8.

| Kernel | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MLA | P | P/C | P | C† | C | P† | — | — | — |
| MLA SWA | D | C | C | D | D | D | — | — | — |
| Sparse MLA | D | D | D | D | C/D | C | — | — | — |
| Masked Dense MLA | D | O | D | — | — | — | — | — | — |
| Stream Index Top-k | D† | D† | P† | P† | D | D† | — | — | — |
| GLM-5.2 Stream Index Top-k | D | D | D | D | P† | P | D | D | P |
| Kimi Delta Attention | D | P/D | D | D | — | — | — | — | — |

D = DuoDiscover (blue), C = Claude Code (green), P = PerfAgent (orange), O = OpenEvolve (red). A dash means no configuration. A slash marks bars whose tops are equal in the drawing. † marks a gap under 0.25 PDF point. These letters encode bar order only.

The two stream-index plots spike at configurations 4 and 8 respectively. MLA configuration 1 is a tie between PerfAgent and Claude Code. Sparse MLA configuration 4 is a tie between Claude Code and DuoDiscover. Kimi configuration 1 is a tie between PerfAgent and DuoDiscover. The paper reports five kernel-level wins for DuoDiscover. Counting individual configurations would answer a different question.

**Caption.** Speedup over the optimized production Pallas reference (horizontal line at 1.00×) on every evaluated configuration of each TPU-Inference kernel, for DuoDiscover, Claude Code, PerfAgent, and OpenEvolve.


<a id="sec-d"></a>

## D. Case study details

Source · [PDF p. 23](duodiscover-original.pdf#page=23)

This appendix expands [§3.2](#sec-3-2). The runs are those of [§3.2](#sec-3-2), the budgets are in [Table 8](#table-8), and the baseline is four Claude Code agents on Opus 5 as in [Table 9](#table-9). The data-prefetcher study is the exception, comparing against ArchAgent v2 and the best human design ([Table 2](#table-2)). The fidelity test’s floor is two evaluated states, the original code and the first candidate, instead of the six used on the benchmarks, since a target sees only a few true evaluations of 10 to 85 minutes each, and up to 28 hours for the prefetcher.

<a id="sec-d-1"></a>

### D.1. vLLM

Source · PDF pp. 23–25 · [PDF p. 23](duodiscover-original.pdf#page=23) · [PDF p. 24](duodiscover-original.pdf#page=24) · [PDF p. 25](duodiscover-original.pdf#page=25)

**Setting.** vLLM serves GLM-5.2-NVFP4 on one 8×B200 node, tensor parallel over the eight GPUs with expert parallelism and an fp8 key-value (KV) cache. The true evaluation scores p99 decode latency, first-token latency, power and throughput and takes their geometric mean. The baseline is unmodified vLLM tuned for the workload, with priority scheduling on, a long-prefill token threshold set, and at most 64 sequences in flight. A true evaluation sweeps a workload of 8192 input and 1024 output tokens at rising arrival rates, samples power once a second, requires the test suite to pass, and checks that greedy output equals the unmodified build’s. It takes about 85 minutes.

**Search.** [Figure 8](#figure-8)a shows the 20 hours. All four agents started on throughput until one profiled the server and found decode bound by memory latency. Streaming multiprocessor (SM) issue was at 7.8% and DRAM reads at 21% of peak. The orchestrator dropped the throughput targets, terminated one agent, and briefed the other three to explore. They found targets in p99 decode latency, GPU power, and first-token latency for a light client while a heavy client runs, all at fixed throughput. A decode cost model scored the prefill cap in seconds, and a 13-minute load sweep scored the per-client fair scheduler and the clock control.

Each yardstick passed the fidelity test after its target’s first true evaluation (the diamonds). The test invalidated the load sweep when higher load reversed its ranking, and at hour 15.4 validated the sweep rebuilt on two arrival rates. At hour 7 the orchestrator spawned a fourth agent onto the first-token target and handed it the p99 agent’s validated prefill cap, re-tested on arrival.

The fourth agent’s queue change, confirmed at hour 14.75, lifted the first-token gain from 2.4× to 3.1×. Of about 90 candidates, 7 went to true evaluation, 9.9 hours of evaluation time in the 20-hour run. Two candidates were rejected (the crosses). At hour 12 a prefill cap set below the decode floor (the step time of decode alone) cost 7% of throughput. At hour 16.4 a shortest-job-first schedule turned out to be one the unmodified server already provides.

Prefix co-scheduling and preemptive fairness failed on their yardsticks and never cost a true evaluation. The seventh true evaluation, at hour 18.5, confirmed the combined edits (the star). Claude Code kept every agent on throughput for 10 hours, then moved to first-token latency. It confirmed two gains, throughput 1.01× at hour 7 and first-token latency 1.29× at hour 14, with p99 decode latency and power unchanged, and ended at 1.07× after 12 true evaluations, 16.8 hours of evaluation time, against DuoDiscover’s 1.92×.

<a id="figure-8"></a>

#### Figure 8 · Serving and decoding events

**Image description** · [PDF p. 24](duodiscover-original.pdf#page=24)

The printed legend reads DuoDiscover, Claude Code, Single objective, Target found, Yardstick certified, Gain confirmed, Candidate rejected and Edits combined. Triangles, diamonds, circles, crosses and stars follow that order. The red comparison marks only confirmed gains. The marker hours are not printed.

Panel (a) is titled vLLM on an 8×B200 node, 20 h budget each, and prints DuoDiscover 7 true evaluations (9.9 h of evaluation time), Claude Code 12 (16.8 h). Its axes are Search time (hours) with ticks 0, 4, 8, 12, 16, 20 and Gain over base (x) with ticks 1x, 2x, 3x. Printed endpoints are 1.92x and 1.07x. The dashed labels are First token 3.61x, P99 latency 2.94x, Power 1.27x and Throughput 1.01x.

Panel (b) is titled FreeToken on a 48 GB L40S, 20 h budget each, and prints DuoDiscover 6 true evaluations (6.9 h of evaluation time), Claude Code 14 (16.3 h). Its vertical ticks are 1x, 1.2x, 1.4x, 1.6x and 1.8x. Printed endpoints are 1.44x and 1.05x, with Batch 8, 1.76x and Batch 1, 1.17x.

| Panel | Budget | DuoDiscover runs / time | Claude Code runs / time | Final gain, blue / red |
| --- | --- | --- | --- | --- |
| vLLM | 20 h | 7 / 9.9 h | 12 / 16.8 h | 1.92× / 1.07× |
| FreeToken | 20 h | 6 / 6.9 h | 14 / 16.3 h | 1.44× / 1.05× |

The dashed vLLM endpoints are 3.61× for first token, 2.94× for p99 latency, 1.27× for power and 1.01× for throughput. FreeToken reaches 1.76× at batch 8 and 1.17× at batch 1.

**Caption.** Gain over the base code as the search runs. Thick solid lines are the geometric mean over the objectives at each true evaluation, DuoDiscover in blue and Claude Code in red. The main text shows the same curves without event markers ([Figure 3](#figure-3)). Thin dashed lines are the individual objectives behind that mean. Markers on the thick line are the search events in the legend. For Claude Code only confirmed gains are marked.


<a id="table-12"></a>

#### Table 12 · vLLM follow-up measurements

[PDF p. 25](duodiscover-original.pdf#page=25)

**Caption.** Each mechanism of the vLLM solution measured after the run on 8×B200 serving GLM-5.2-NVFP4, under the fixed-rate conditions given in the text. The first-token row is against first-come-first-served scheduling, the throughput row is the full solution.

| Measure | Tuned unmodified vLLM | DuoDiscover | Change |
| --- | --- | --- | --- |
| p99 decode latency (inter-token latency), real workload | 141 to 337 ms | 22 to 26 ms | 6 to 13× lower |
| GPU power at equal throughput | 4594 to 4968 W | 3038 to 3237 W | 34% lower |
| Tokens per joule, fixed low clock | baseline | 1.314× baseline | 31.4% higher |
| Light-client first-token latency under a heavy client (vs. first come first served) | 9654 ms | 1114 ms | 8.7× lower |
| p99 decode latency under 8 concurrent long prefills | 221.6 to 507.7 ms (baseline cap) | 24.3 ms | 9 to 21× lower |
| Peak throughput | baseline | unchanged | within 1% |


**Solution.** The solution is about 500 lines in four pieces. None of it touches a kernel, and greedy output equaled the unmodified build’s byte for byte on all six check prompts. scheduler.py caps the prefill tokens per step from the cost model, so a decode step cannot stall behind a long prefill. The cap is recomputed each step from the current decode batch. The unmodified server’s per-step limit, max-num-batched-tokens, is static and cannot do that. dvfs_governor.py lowers the GPU clock while decode latency has slack, which cuts power. A per-client fair scheduler, a virtual token counter, gives each client a weighted share of served tokens, so the light client’s first token no longer waits behind the heavy client’s backlog.

The unmodified scheduler’s priority is static and per request and gives no such share. One flag, the decode tail latency to hold, sets the prefill cap and the clock together. At hour 20 p99 decode latency is 2.94× lower, first-token latency 3.61× lower, and power 21% lower, a geometric mean of 1.92× over the four objectives with throughput at 1.01×. [Table 12](#table-12) uses fixed arrival rates rather than the true evaluation’s rising-rate sweep, so its numbers exceed the hour-20 ones.

The throughput row is the full solution at hour 20. The p99 and power rows use 1.0 and 1.5 requests per second. The first-token row compares the fair scheduler with first come first served. The tokens-per-joule row holds the clock at 1200 MHz against 1965 MHz on a short-prompt load, where the clock alone cuts power 24.9% and throughput 1.3%. The concurrent-prefill row compares the per-step cap with the unmodified server’s long-prefill threshold at 256 or 2048 tokens.

The clock control lowers the tail as well as power. A lower clock keeps more decodes in flight per step, so prefill is spread thinner and the collision spikes that set the tail shrink. The p99 then sits just above the decode floor set by the clock, so the cap and the clock control do not stack on tail latency. Together they give 23.1 ms p99 on the served workload, the same as the clock control alone, and the cap alone at full clock gives 16.5 ms.

The pair gives up 6.6 ms of tail latency for the table’s 34% power cut at equal throughput. Against the unmodified server’s default chunked prefill at 16,384 batched tokens per step, the cap is a worst-case tail guard. It cuts median decode latency 10 to 15% at some decode counts and leaves it unchanged at others. Its gain is the p99 row of [Table 12](#table-12).

<a id="sec-d-2"></a>

### D.2. FreeToken

Source · PDF pp. 25–26 · [PDF p. 25](duodiscover-original.pdf#page=25) · [PDF p. 26](duodiscover-original.pdf#page=26)

**Setting.** FreeToken runs GLM-5.2-NVFP4, a 753B mixture-of-experts model with 40B active parameters, on one 48 GB L40S. The model’s 433 GB of weights live in host memory, with a cache of hot experts on the GPU. Each decode step fetches a fixed fraction of the experts it needs over PCIe and computes the rest on the CPU. Decode is bound by those fetches and by the CPU expert path. A true evaluation builds the engine and decodes 256 tokens at batch 1 and batch 8, three times each.

The test suite must pass and greedy output must equal the unmodified build’s on the evaluation’s prompts. It scores decode throughput at batch 1 and batch 8 and takes their geometric mean. A true evaluation takes about 70 minutes.

**Search.** [Figure 8](#figure-8)b shows the 20 hours. Each agent explored alone, chose a target, and built its own yardstick, a two-minute microbenchmark or a byte-count model. Two converged on the CPU expert loop, so the orchestrator terminated one and spawned a new agent, which found the shared-expert schedule. A third agent’s target was the fp8 linear layer, scored against the floor set by the bytes it must move. A fourth’s was the expert cache policy, scored by the bytes its routing sends over PCIe.

The CPU-loop, shared-expert, and fp8 yardsticks passed the fidelity test at hours 3.5, 7.4, and 13.1 (the diamonds), each after a true evaluation on its target. At hour 4.6 a true evaluation rejected the 1.25× that the cache-policy yardstick had credited to a cut of a few percent in expert fetches. That yardstick was dropped (the first cross). Of about 80 candidates, 6 went to true evaluation, 6.9 hours of evaluation time in the 20-hour run.

Gains were confirmed at hours 2.6, 7, and 12 (the circles). A tuned fetch fraction at hour 10.3 gave no gain over the confirmed best (the second cross), and the combined edits were confirmed at hour 15 (the star). Claude Code rewrote the batch-8 kernels and ended at 1.05× after 14 true evaluations, 16.3 hours of evaluation time, against DuoDiscover’s 1.44×.

**Solution.** cpu_moe_ext.cpp visits each expert’s weights once while they are still in cache. The CPU expert loop is the largest gain. The shared expert runs inside the window where the GPU would otherwise wait for the CPU. fp8_pertensor_linear.py had a dispatch rule, written when decode meant one token, that sent every batch above one to the general tiled GEMM. At batch 8 that grid is 48 blocks of four warps on a 142-SM GPU, so most SMs sit idle.

One added branch routes those batches to a new split-K kernel that fills the GPU as the batch-1 path does. Per batch-8 decode step the layer’s calls fall from 38.2 to 24.1 ms. That 14.1 ms is most of the 19 ms cut from the 469 ms step. The 24.1 ms is close to the 22.9 ms the batch-1 path takes to move the same bytes. With this kernel on top of the other edits, the true evaluation’s batch-8 ratio went from 1.69× to 1.76×, three true evaluations within 0.7% of each other.

The rule returned correct values on every branch, so no test caught the misroute, and the byte-floor yardstick showed how far above the floor the layer ran. An early skip for the expert routes that the mask already zeroes removes about 37% of the GPU expert-GEMV memory reads. A worker loop that spins briefly before it parks removes a wakeup stall per layer. The masked-route skip and the shared-expert overlap are bit-identical by construction.

The others passed the greedy-output gate. The final engine also carries edits confirmed as part of the combined edits at hour 15. Hot experts stay GPU-resident under a least-frequently-used policy with recency decay. Fetches are ordered by how many tokens need each expert, host-to-device copies overlap CPU compute, and the PCIe fetch fraction is set per model and GPU. At batch 1 each expert serves one token, so visiting its weights once saves nothing, and the batch-1 gain comes from the other edits. [Table 13](#table-13) gives the confirmed gain at each batch size, a geometric mean of 1.44×.

<a id="table-13"></a>

#### Table 13 · FreeToken throughput

[PDF p. 26](duodiscover-original.pdf#page=26)

**Caption.** FreeToken on one L40S, decode tokens per second against the unmodified build, measured by the true evaluation, three runs each.

| Model | Batch | Unmodified | DuoDiscover | Speedup |
| --- | --- | --- | --- | --- |
| GLM-5.2-NVFP4 (753B, 40B active) | 1 | 6.75 | 7.9 | 1.17× |
| GLM-5.2-NVFP4 (753B, 40B active) | 8 | 10.10 | 17.8 | 1.76× |


<a id="sec-d-3"></a>

### D.3. SQLite

Source · PDF pp. 26–27 · [PDF p. 26](duodiscover-original.pdf#page=26) · [PDF p. 27](duodiscover-original.pdf#page=27)

**Setting.** The task is to make SQLite’s own speedtest1 workload faster, editing only src/. A true evaluation rebuilds the engine, runs the 13,249-test suite twice, times speedtest1 at size 750 three times, and checks a result hash on seeds and query shapes the agent never sees. It takes about 10 minutes.

**Search.** The agents found four targets in turn, the floating-point paths of the bytecode engine, the sorter, the recursive query path, and the decimal conversion (the triangles in [Figure 9](#figure-9)a). Each target used the same yardstick, the cte set of speedtest1 at sizes 100 and 200, a recursive query over about 43 million rows that runs in seconds, tested separately per target. The four fidelity tests passed at hours 1.3, 2.1, 4.3, and 6.4 (the diamonds), each after a true evaluation on its target.

Their scores stayed within 2 to 4% of the true evaluations. Of about 200 candidates, 17 went to true evaluation, 2.8 hours of evaluation time in the 10-hour run. Gains were confirmed at hours 1.0, 1.4, 2.3, 2.9, 3.9, 4.3, and 6.0 (the circles). The combined edits were confirmed at hour 7.7 (the star). Two candidates the yardstick ranked above the best confirmed candidate scored below it at hours 3.6 and 4.9, and one broke a test at hour 9.0 (the crosses).

The other six scored below the best confirmed candidate and are not marked. Two agents converged on one target, and the kept edit was transferred from an earlier confirmed one. Claude Code ran 45 true evaluations, 7.5 hours of evaluation time, and ended at 1.12×, against DuoDiscover’s 1.38×.

**Solution.** The bytecode engine had fast paths for integer arithmetic, comparison and sorting but not for floats. vdbe.c, vdbeaux.c, and vdbesort.c add the same paths for floats, and the sorter merges 512 runs per pass instead of 16. expr.c and select.c compute a repeated subexpression once and, for a recursive query with no ORDER BY, pop the newest row from the queue first, a depth-first traversal that SQL leaves unspecified. util.c converts a decimal with a single correctly rounded multiply or divide when the mantissa is at most 253 and the power of ten is within ±22. pcache1.c computes its page-cache hash index with a bit mask instead of the original modulo.

Two further edits are build settings inside the editable src/: sqliteInt.h adds an O3 optimize pragma, and global.c sets the default mutexes off, which the single-threaded workload never contends. Both passed the 13,249-test suite twice and the true evaluation. The confirmed gain is 1.38×, with the result hash equal to the unmodified build’s.

<a id="figure-9"></a>

#### Figure 9 · Database and compression events

**Image description** · [PDF p. 27](duodiscover-original.pdf#page=27)

The legend repeats the [Figure 8](#figure-8) wording: DuoDiscover, Claude Code, Single objective, Target found, Yardstick certified, Gain confirmed, Candidate rejected and Edits combined. Both panels tick Search time (hours) at 0, 2, 4, 6, 8 and 10, and Gain over base (x).

Panel (a) is titled SQLite, wall time, 10 h budget each, and prints DuoDiscover 17 true evaluations (2.8 h of evaluation time), Claude Code 45 (7.5 h). Vertical ticks are 1x, 1.2x and 1.4x. Printed endpoints are 1.38x and 1.12x. The last blue rise carries a combination star, and a rejection cross sits on the plateau after it.

Panel (b) is titled zstd, instruction count, 10 h budget each, and prints DuoDiscover 7 true evaluations (2.4 h of evaluation time), Claude Code 21 (7.3 h). Vertical ticks are 1x, 1.1x and 1.2x. Printed endpoints are 1.16x and 1.05x. The final blue step carries a combination star.

| Panel | Budget | DuoDiscover runs / time | Claude Code runs / time | Final gain, blue / red |
| --- | --- | --- | --- | --- |
| SQLite | 10 h | 17 / 2.8 h | 45 / 7.5 h | 1.38× / 1.12× |
| zstd | 10 h | 7 / 2.4 h | 21 / 7.3 h | 1.16× / 1.05× |

The vertical scales differ. Compare endpoint labels instead of the apparent step heights.

**Caption.** Gain over the base code as the search runs, for SQLite and zstd, each a single objective, the zstd axis an instruction-count ratio. Lines and markers as in [Figure 8](#figure-8).


<a id="sec-d-4"></a>

### D.4. zstd

Source · [PDF p. 28](duodiscover-original.pdf#page=28)

**Setting.** The task is to make zstd 1.6.0 execute fewer instructions on a fixed workload while producing the same bytes, editing only lib/. The task scores instruction count, so we report an instruction ratio, not a speedup. A true evaluation runs the 2,038-test suite over 14 branches and counts instructions under callgrind, Valgrind’s instruction-count profiler, across 16 cells, four files from the Silesia compression corpus at levels 3, 9, 15, and 19.

The score is the geometric mean over cells of the unmodified build’s count over the candidate’s. Any difference from the unmodified build’s bytes scores 0. A true evaluation takes 15 to 25 minutes.

**Search.** The agents found two targets, the optimal parser in compress/zstd_opt.c that level 19 uses and the row hash match finder in compress/zstd_lazy.c that level 9 uses. A third came later, the 32-byte match compare (the triangles in [Figure 9](#figure-9)b). The yardstick for each target took seconds, counting instructions under callgrind on one small file at one level. The parser’s yardstick passed the fidelity test at hour 1.0, the match finder’s at hour 3.4, and the compare’s at hour 5.7 (the diamonds), each after a true evaluation on its target.

The parser yardstick’s score was within 0.04% of the first true evaluation. Of about 90 candidates, 7 went to true evaluation, 2.4 hours of evaluation time in the 10-hour run. Gains were confirmed at hours 0.7, 1.6, 3.1, and 5.2 (the circles). The combined edits were confirmed at hour 8.4 (the star). Two candidates the yardstick ranked above the best confirmed candidate scored below it at hours 1.2 and 6.6 (the crosses).

The orchestrator transferred two of the final edits from a second agent. Claude Code ran 21 true evaluations, 7.3 hours of evaluation time, and ended at 1.05×, against DuoDiscover’s 1.16×.

**Solution.** compress/zstd_opt.c builds the length and offset price tables once per forward pass instead of repricing every match. compress/zstd_lazy.c compares each match candidate as it is found instead of collecting and revisiting them. compress/zstd_compress_internal.h compares 32 bytes at a time with AVX2, common/compiler.h removes the software prefetches, and 13 compressor files gain an AVX2 #pragma GCC target line. The prefetch removal and single-pass finder cut the instruction count, and the AVX2 pragma compiles the hot files for AVX2. The confirmed gain is 1.16× with identical bytes.

<a id="sec-d-5"></a>

### D.5. Data-prefetcher design

Source · PDF pp. 28–29 · [PDF p. 28](duodiscover-original.pdf#page=28) · [PDF p. 29](duodiscover-original.pdf#page=29)

**Setting.** The task is the 4th Data Prefetching Championship (DPC4) ([Bera et al., 2026](#ref-7)) on the ChampSim simulator ([Gober et al., 2022](#ref-24)). The baseline setup and starting point is a ChampSim single- or multi-core system with a multi-level prefetcher; Berti ([Navarro-Torres et al., 2022](#ref-49)) at the L1D, Pythia ([Bera et al., 2021](#ref-6)) at the L2, and nothing at the LLC, with a storage limit of 32, 128, and 256 KB per cache level.

Both Berti and Pythia were the best prior published prefetchers. A design is scored by its geometric-mean speedup in instructions per cycle (IPC) over the reference core in three configurations: FullBW runs one core at full bandwidth, LimitBW runs one core with a throttled memory bus, and MC runs four cores sharing memory. The overall score is the geometric mean of the three. FullBW and LimitBW run 610 traces split among SPEC CPU2017, Google (2025), AI/ML, and graph analytics workload suites. MC runs 484 mixes of four traces each from the same suites used for single-core measurements: 384 take all four traces from one suite, and 100 take one trace from each suite. A true evaluation runs about 1,700 simulations (610 traces each on FullBW and LimitBW, and 484 mixes on MC) and totals about 2,600 CPU-hours (5 to 9 hours of wall-clock for FullBW and LimitBW, and 25 to 28 hours for MC, running at most 120 simulations at a time per configuration), so the agents hill-climb yardsticks built from short subsets of the traces, and only the best designs reach a true evaluation.

**Search.** The search ran for 16.7 days as a sequence of 12-hour runs with three agents each, every run seeded from the previous best. The best design of each run, by its score on the 131 released traces, seeded the next run; the official evaluations ran asynchronously in parallel alongside subsequent runs and did not gate them. The search was conducted by the agents autonomously, except for a few targeted interventions.

The agents started on the L1D prefetcher alone, scored on FullBW. Those designs improved FullBW but lost most of their gain once the memory bus was throttled, so on day 4 we changed the search score to the geometric mean of FullBW and LimitBW, which penalizes wasted prefetches. On day 6 we let the agents edit the L2 prefetcher as well. The scoring harness also accepted LLC changes from then on, and on day 8 an agent, unprompted, wrote the first LLC prefetcher, a temporal correlator. MC stayed flat until we added 15 four-core mixes built from released traces to the search score for the final run.

The agents’ yardstick was single-core only, so each agent wrote its own four-core yardstick over those mixes. One agent keyed the LLC correlator by core, another found that the L2’s page-table engine was hurting four-core runs and switched it off there, and the orchestrator had a third agent merge the two. Together these changes raised MC from 1.0274× to 1.0393×, with FullBW and LimitBW unchanged.

Of about 8,000 candidates scored on the 131 released traces, 38 reached a true evaluation on FullBW, 27 on LimitBW and 18 on MC.

**Solution.** The final design is about 5,900 lines of C++. The L1D is a rewritten Berti with deeper cross-page lookahead and latency-triggered throttling. The L2 extends Pythia with an accuracy gate, two footprint engines, and a page-table engine that is off on four cores. The last-level cache has a temporal correlator, keyed by core on four cores. It reaches a 1.0631× overall speedup against ArchAgent v2’s 1.0382× and the best human design’s 1.0352× ([Table 2](#table-2)).

<a id="table-14"></a>

#### Table 14 · Local and task-wide evaluators

[PDF p. 29](duodiscover-original.pdf#page=29)

**Caption.** A yardstick per target against one evaluator per task. Validated is the share of targets (DuoDiscover rows) or tasks (one-evaluator rows) whose yardstick passes the fidelity test, Cost the run time over one true evaluation.

| Workload | Method | Score | Validated | Cost |
| --- | --- | --- | --- | --- |
| SWE-fficiency | DuoDiscover | 14.93× | 58% | 4% |
| SWE-fficiency | one evaluator | 12.98× | 21% | 29% |
| SOL-Exec | DuoDiscover | 80.80% | 73% | 2% |
| SOL-Exec | one evaluator | 71.36% | 33% | 18% |


<a id="figure-10"></a>

#### Figure 10 · Time to the four-worker result

**Image description** · [PDF p. 29](duodiscover-original.pdf#page=29)

The legend reads DuoDiscover N=16, DuoDiscover N=8, Claude Code N=16 and Claude Code N=8. The horizontal axis is Search time (hours), with ticks 0, 2, 4, 6 and 8. The vertical axis is SOL score (%), with printed ticks 40, 60 and 80. Both dotted guides are labeled N=4. Open circles mark where each larger fleet reaches its own four-worker guide. The printed factors beside those circles are 2.2×, 1.5×, 1.3× and 1.2×. The curves start near the bottom of the scale. The times and scores in the table come from [§E.3](#sec-e-3) on [PDF p. 30](duodiscover-original.pdf#page=30), not from labels on this plot.

| Method | Four-worker score | Four workers | Eight workers | Sixteen workers |
| --- | ---: | ---: | ---: | ---: |
| DuoDiscover | 80.80% | 7.6 h | 5.0 h (1.5×) | 3.4 h (2.2×) |
| Claude Code | 69.12% | 6.8 h | 5.9 h (1.2×) | 5.4 h (1.3×) |

**Caption.** 8- and 16-agent fleets over 8 hours on the 50 SOL-Exec kernels. Dotted lines mark each method’s four-agent result, rings where each fleet crosses it, labeled with the wall-clock speedup.


<a id="sec-e"></a>

## E. Ablation and scaling details

Source · [PDF p. 29](duodiscover-original.pdf#page=29)

This appendix expands [§4](#sec-4) with a single task-wide evaluator in place of per-target yardsticks, the fleet-size sweep, and the fleet-scaling curves over time.

<a id="sec-e-1"></a>

### E.1. Per-target yardsticks against a single task evaluator

Source · PDF pp. 29–30 · [PDF p. 29](duodiscover-original.pdf#page=29) · [PDF p. 30](duodiscover-original.pdf#page=30)

Instead of a yardstick per target, an agent could build one fast evaluator for the whole task and hill-climb on it. We test this design on the 20 repository tasks and 50 kernels of [Section 4](#sec-4) with everything else unchanged ([Table 14](#table-14)). A task-wide evaluator cannot be both fast and correlated with the true evaluation.

On the repositories it passes the fidelity test on 21% of tasks and, where validated, costs 29% of a true evaluation. The score drops from 14.93× to 12.98× on repositories and by 9.44 in SOL score, from 80.80% to 71.36%, on kernels. Amdahl’s law ([Amdahl, 1967](#ref-4)) explains the breakdown. A yardstick only has to rank candidates within one region of the code. A task-wide evaluator must rank edits from every region, and to run fast it must trim its workload.

An edit’s gain grows with the share of the measured workload’s time its region takes, so a trimmed workload divides time across regions differently from the real one, and the evaluator misranks edits from different regions relative to the true evaluation.

<a id="sec-e-2"></a>

### E.2. Fleet scaling

Source · [PDF p. 30](duodiscover-original.pdf#page=30)

<a id="figure-11"></a>

#### Figure 11 · Score at a fixed time budget

**Image description** · [PDF p. 30](duodiscover-original.pdf#page=30)

The legend reads DuoDiscover and Claude Code. The horizontal axis is Agents N, with labels 1, 2, 4, 8 and 16 equally spaced even though the counts double. The vertical axis is SOL score (%), with printed ticks 70, 80 and 90. The scale starts above zero. No point prints its score. Blue stays above red at every plotted N, and the gap widens. The blue rise flattens between 8 and 16. The values below are printed in [§E.2](#sec-e-2), not on the plot. A dash means that paragraph omits the value.

| Workers | DuoDiscover | Claude Code |
| --- | ---: | ---: |
| 1 | 70.26% | 66.47% |
| 8 | 84.41% | — |
| 16 | 85.96% | 72.20% |

**Caption.** SOL score against agent count 𝑁, 8-hour runs on 50 SOL-Exec kernels.


To test fleet scaling, we evaluate DuoDiscover and Claude Code across 50 SOL-Exec kernels for fleet sizes 𝑁 ∈ {1, 2, 4, 8, 16} under equal wall-clock time ([Figure 11](#figure-11)). At 𝑁= 1, DuoDiscover attains 70.26% SOL versus 66.47% for Claude Code due to higher candidate throughput on validated yardsticks. While the baseline rises slowly to 72.20% at 𝑁= 16 as isolated agents duplicate each other’s search, DuoDiscover climbs to 84.41% at 𝑁= 8 and 85.96% at 𝑁= 16 as orchestration transfers discoveries across agents, so the gap widens at every fleet size, from 3.8 to 13.8 SOL.

At 𝑁= 16, DuoDiscover attains its 4-agent benchmark score 2.2× faster (3.4 h vs. 7.6 h), compared to 1.3× for Claude Code ([Appendix E.3](#sec-e-3)).

<a id="sec-e-3"></a>

### E.3. Fleet scaling over time

Source · [PDF p. 30](duodiscover-original.pdf#page=30)

[Figure 10](#figure-10) tracks the 8- and 16-agent fleets over the 8-hour budget. Each curve starts at the reference implementation’s score of about 26% and climbs to that method’s final 8-hour score. On the 50 SOL-Exec kernels, a larger fleet buys DuoDiscover far more time than it buys Claude Code. With 16 and 8 agents, DuoDiscover attains its four-agent result of 80.80% at 3.4 and 5.0 hours.

The four-agent run itself gets there at 7.6 hours, so the larger fleets are 2.2× and 1.5× faster. Claude Code needs 5.4 hours with 16 agents and 5.9 hours with 8 for its 69.12%, against 6.8 hours with four, so its larger fleets are 1.3× and 1.2× faster. The four-agent times are the hours at which the four-agent curves of [Figure 4](#figure-4)a settle at their final scores, and the speedups are computed before rounding.

The difference comes from the orchestrator transferring discoveries across agents, where isolated agents duplicate each other’s search.

<a id="sec-f"></a>

## F. Yardstick and search analysis

Source · [PDF p. 30](duodiscover-original.pdf#page=30)

This appendix expands [Section 4](#sec-4). It gives yardstick speed and fidelity per target, how a run finds targets and hill-climbs, the token cost of a run, four examples of discovered targets and yardsticks, and the stress tests and run-to-run spread.

<a id="sec-f-1"></a>

### F.1. Yardstick quality

Source · PDF pp. 30–31 · [PDF p. 30](duodiscover-original.pdf#page=30) · [PDF p. 31](duodiscover-original.pdf#page=31)

[Table 3](#table-3) ([Section 4](#sec-4)) gives the speed and rank fidelity of the yardsticks agents build on the 20 SWE-fficiency tasks and 50 SOL-Exec kernels. Fidelity is Kendall’s rank correlation 𝜏 between a yardstick’s scores and the true evaluation’s over the candidates that yardstick sent to a true evaluation, reported as the median over validated yardsticks. The fidelity test validates a yardstick at τ ≥ 0.5 over at least six resolved states ([§2.4](#sec-2-4)).

The test reuses states that any agent sharing the yardstick has already truly evaluated, so one true evaluation serves several tests, which is how a kernel run’s 54 true evaluations cover its 11 validated yardsticks.

<a id="figure-12"></a>

#### Figure 12 · Proxy cost and rank agreement

**Image description** · [PDF p. 31](duodiscover-original.pdf#page=31)

The legend reads Profiling harness, Reduced inputs, Filtered test subsuite and Static cost model, in blue, orange, green and red.

**(a)** The horizontal axis is True-evaluation time (min), with ticks 2, 5, 10, 20 and 50. The vertical axis is Yardstick time (s), with ticks 2, 5, 10, 20, 50, 100 and 200. Both axes are logarithmic. Dashed diagonals are labeled 1×, 10× and 100×. Each point is a target. At the same full-evaluation time, a lower point is cheaper. Blue profiling points sit higher, nearer the slower guides. The other colors tend to sit lower, with overlap and outliers.

**(b)** The horizontal axis is True-evaluation rank and the vertical axis is Yardstick rank, both ticked 0.0, 0.5 and 1.0. Each point is a fully evaluated candidate. A tighter rising diagonal means stronger agreement. The printed labels are τ = 0.82, τ = 0.78, τ = 0.69 and τ = 0.54, in legend order. The red cloud is the most dispersed. These pooled τ values are not the per-yardstick medians in [Table 3](#table-3).

**Caption.** Yardstick quality by kind on 15 of the 50 SOL-Exec kernels. (a) Yardstick time against true-evaluation time, one point per target, dashed lines at 1, 10 and 100× faster. (b) Rank correlation between yardstick and true evaluation, one point per truly evaluated candidate, its rank by the yardstick against its rank by the true evaluation, pooled over the candidates of each kind, with Kendall 𝜏 per kind.


Two selection effects pull 𝜏 in opposite directions. True evaluations go only to candidates the yardstick favors, which narrows the score range and lowers 𝜏, and only validated yardsticks are counted, which raises it. Over the kernel yardsticks that were never validated, the median is 0.03. A second view needs neither selection, the share of truly evaluated candidates that turn out to be gains.

On kernels, 37.0% (20 of 54) are gains found on a yardstick, plus 1 combined edit, against 21.1% (16 of 76) for Claude Code. On repositories, 17.5% (10.3 of 59) are, plus about 2 combined edits, against 8.6% (6.2 of 72). Per confirmed gain, DuoDiscover spends 2.6 true evaluations on kernels and 4.8 on repositories, against 4.8 and 11.6 for Claude Code. [Figure 12](#figure-12) plots per-target speed and, for every truly evaluated candidate, its yardstick rank against its true-evaluation rank on 15 of the 50 kernels.

Its 𝜏 is pooled over all candidates of a kind, so it differs from the per-yardstick median in the table and from the fidelity test, which computes 𝜏 per target over noise-resolved pairs ([§2.4](#sec-2-4)).

<a id="sec-f-2"></a>

### F.2. Search behavior

Source · PDF pp. 31–33 · [PDF p. 31](duodiscover-original.pdf#page=31) · [PDF p. 32](duodiscover-original.pdf#page=32) · [PDF p. 33](duodiscover-original.pdf#page=33)

The run logs of the 50 SOL-Exec kernels and 20 SWE-fficiency tasks show how agents discover targets, build yardsticks and hill-climb. All counts are means over the 50 kernels or the 20 tasks unless a median is named.

**Target and yardstick co-discovery.** Agents pick their own targets and build a yardstick for each, with no manual rule. A run pursues 15 targets per kernel, 11 of which get a validated yardstick, against 3 to 7 targets for Claude Code ([Table 16](#table-16)). On repository tasks it pursues 9.2 targets per task, 5.3 validated, against Claude Code’s 2 to 4. Two of the 20 tasks end with no validated yardstick.

The yardsticks fall into four kinds ([Table 15](#table-15)), the same four on both benchmarks with different shares: reduced inputs, a profiling harness, a filtered test subsuite, and a static cost model. The filtered test subsuite times the tests on the changed code, so it scores speed like the others, and it also has to keep those tests passing. Static cost models are the fastest kind and the least often validated, 32% on kernels and 18% on repositories, and one found the fp8 dispatch misroute in FreeToken that no test could catch ([Appendix D.2](#sec-d-2)).

<a id="table-15"></a>

#### Table 15 · Kinds of yardsticks

[PDF p. 32](duodiscover-original.pdf#page=32)

**Caption.** The four kinds of yardstick agents build on the 50 SOL-Exec kernels and the 20 SWE-fficiency tasks. Weighted by share, the kernel columns give the 53× and 11 of 15 of [Table 3](#table-3), the repository columns the 22× and 5.3 of 9.2.

**SOL-Exec kernels**

| Yardstick kind | Scores a candidate on | Share | Faster by | Validated |
| --- | --- | --- | --- | --- |
| Reduced inputs | smaller or low-precision inputs | 33% | 63× | 75% |
| Profiling harness | an isolated hot loop | 42% | 28× | 81% |
| Filtered test subsuite | tests on the changed code | 14% | 78× | 69% |
| Static cost model | instruction or memory counts | 11% | 89× | 32% |

**SWE-fficiency tasks**

| Yardstick kind | Scores a candidate on | Share | Faster by | Validated |
| --- | --- | --- | --- | --- |
| Reduced inputs | smaller or low-precision inputs | 42% | 20× | 67% |
| Profiling harness | an isolated hot loop | 29% | 11× | 58% |
| Filtered test subsuite | tests on the changed code | 24% | 31× | 51% |
| Static cost model | instruction or memory counts | 5% | 52× | 18% |


<a id="table-16"></a>

#### Table 16 · Search behavior

[PDF p. 32](duodiscover-original.pdf#page=32)

**Caption.** Search per task, means over 20 SWE-fficiency tasks and 50 SOL-Exec kernels, times are medians. Ratio is DuoDiscover over Claude Code, arrow up for more or faster, down for fewer true evaluations. Confirmed gains include the combined edits. Gains per true evaluation counts only edits found on a yardstick.

**SWE-fficiency (20 tasks)**

| Measure | Claude Code | DuoDiscover | ratio |
| --- | --- | --- | --- |
| Targets pursued | 2 to 4 | 9.2 | – |
| Yardsticks validated | – | 5.3 | – |
| Time per candidate check | 15 min | 40 s | 22× ↑ |
| Candidates scored | 72 | 358 | 5.0× ↑ |
| True evaluations | 72 | 59 | 0.8× ↓ |
| Confirmed gains | 6.2 | 12.3 | 2.0× ↑ |
| Gains per true evaluation | 8.6% | 17.5% | 2.0× ↑ |
| Score | 12.85× | 14.93× | 1.16× ↑ |

**SOL-Exec (50 kernels)**

| Measure | Claude Code | DuoDiscover | ratio |
| --- | --- | --- | --- |
| Targets pursued | 3 to 7 | 15 | – |
| Yardsticks validated | – | 11 | – |
| Time per candidate check | 14 min | 16 s | 53× ↑ |
| Candidates scored | 76 | 285 | 3.8× ↑ |
| True evaluations | 76 | 54 | 0.7× ↓ |
| Confirmed gains | 16 | 21 | 1.3× ↑ |
| Gains per true evaluation | 21.1% | 37.0% | 1.8× ↑ |
| Score | 69.12% | 80.80% | 1.17× ↑ |


Per kernel, the 50-kernel sample behind [Figure 4](#figure-4) ends with DuoDiscover ahead of Claude Code on 41 kernels, level on 5 and behind on 4.

**Hill-climbing and drift.** Agents try 285 candidates per kernel and 358 per repository task on their yardsticks, which run far faster than a true evaluation ([Table 16](#table-16)). The yardstick screens out 81% of kernel candidates and 84% of repository candidates before any true evaluation. The rest yield 20 gains plus 1 combined edit on kernels, one gain per 14 candidates and 1.4 per pursued target.

On repositories they yield 10.3 gains plus about 2 combined edits, one per 29 candidates. As later edits change the code a yardstick was built on, its ranking can drift. The fidelity test rechecks each yardstick after every true evaluation and invalidates it when it drifts, each recheck a significance test at level 𝛼 ([Appendix A.1](#sec-a-1)). In a run, 45% of validated kernel yardsticks are invalidated, each after roughly 15 candidates, and 41% of repository yardsticks, after 19.

Because each recheck reuses the true evaluation that confirmed a gain, rechecking adds no true evaluations of its own.

**Patch footprint.** Confirmed gains are rewrites, not parameter tweaks. On kernels, 98% of confirmed gains change more than 100 lines of the reference kernel and 83% more than 200. The median change is about 430 lines. On repository tasks, the final patch changes a median of four to five files and about 800 lines.

**Explore, then exploit.** The orchestrator spends the fleet’s budget in two phases. Early on it keeps agents on different regions of the code, and when two converge on one target it usually terminates one and spawns a fresh agent on another region. This holds the share of agents on the same or a related target to 5 to 15% on kernels and 18% on repositories. Claude Code’s uncoordinated agents sit at 40 to 60% and 55%, about 5× more at the kernel midpoints.

Later it concentrates the budget on targets with confirmed gains, transfers discoveries between agents, combines complementary gains, and terminates the rest. Wide exploration is cheap. Of the 15 targets a kernel run pursues, 8 (53%) never confirm a gain, four because no yardstick is validated and four because a validated one finds nothing. On repository tasks, 5 of the 9.2 never confirm a gain.

The orchestrator drops them early, so they take only 19% of the true evaluations on kernels and 20% on repositories.

<a id="table-17"></a>

#### Table 17 · API costs

[PDF p. 33](duodiscover-original.pdf#page=33)

**Caption.** Tokens and API cost of one 8-hour, four-agent run on one SOL-Exec kernel, mean over 50 kernels, at Opus 5 list prices with cache writes billed at the one-hour rate. GPU time for true evaluations is not included.

| Token class | $ per M tokens | DuoDiscover tokens | DuoDiscover cost | Claude Code tokens | Claude Code cost |
| --- | --- | --- | --- | --- | --- |
| generated | 25 | 4.4M | $110 | 3.6M | $90 |
| cache writes | 10 | 13.6M | $136 | 11.2M | $112 |
| cache reads | 0.50 | 258.7M | $129 | 213.2M | $107 |
| total | — | 276.7M | $375 | 228.0M | $309 |


<a id="sec-f-3"></a>

### F.3. Cost of a run

Source · [PDF p. 33](duodiscover-original.pdf#page=33)

[Table 17](#table-17) breaks down the token consumption and API cost of an 8-hour, four-agent run on a single SOL-Exec kernel, averaged across 50 kernels at public Opus 5 list prices. Although a full 8-hour DuoDiscover search accumulates $375 in API charges against $309 for Claude Code, DuoDiscover equals Claude Code’s final 8-hour score in 2.8 hours. At that point DuoDiscover has cost $79.60, or 25.8% of Claude Code’s full run. All prices are public API rates as of September 2026. The Gemini cost comparison in [Section 4](#sec-4) rests on a 6.7× price ratio between Opus 5 and Gemini 3.8 Flash per million tokens.

Token spend follows the loop of four parallel agents re-reading their context and generating a reply on every turn. A DuoDiscover run executes 1,990 turns across its fleet, whereas Claude Code executes 1,640 because each of its agents pauses to wait on 19 true evaluations. On average a turn generates 2.2k tokens, re-reads 130k tokens of context billed as cache reads, and appends 4.8k tokens, the reply and tool returns, billed as cache writes.

When the context hits the 200k-token limit it is compacted to 60k tokens and written back, which happens 68 times in a DuoDiscover run and 56 times in a Claude Code run. Cache writes are billed at the one-hour rate because true evaluations often idle an agent past the five-minute cache expiry.

<a id="sec-f-4"></a>

### F.4. Examples of discovered targets and yardsticks

Source · PDF pp. 33–34 · [PDF p. 33](duodiscover-original.pdf#page=33) · [PDF p. 34](duodiscover-original.pdf#page=34)

Three of the 50 kernels and one of the 20 repository tasks show what a discovered target and its yardstick look like, and how gains add up.

#### Mixture-of-experts forward pass.

**Setting.** A 128-expert mixture-of-experts layer at width 2880 with three stages, a gate and up projection, a clamped GLU activation, and a down projection. The reference scores 9.8% SOL. A true evaluation runs every shape on fresh inputs and takes about 16 minutes.

**Search.** Each stage, and the routing between experts, became a target with its own yardstick. The first agent took the gate and up projection, the dominant matrix multiply. Its yardstick was a profiling harness, two warm-ups and five timed iterations over the real shapes on fixed inputs, 18 seconds. On it the agent found a tiling that uses TF32 for short token counts and a batched FP16 multiply above that count, confirmed at 58% SOL.

The orchestrator transferred that kernel to the other agents. The second agent took the memory-bound activation with a byte-count model of high-bandwidth memory (HBM) traffic. The model ran in under a second and launched no kernel. The agent’s fused activation halved the round trips and lifted the kernel to 67% on top of the tiling. The third agent took the down projection with a reduced-input microbenchmark, one batch at a shrunk token count in about two seconds.

Its GEMM with in-place buffer reuse brought it to 74% on top of the tiling. The fourth agent took the routing between experts with a profiling harness sweeping occupancy as its yardstick. The sweep favored a two-stream pipeline, but a true evaluation showed no gain because the projection stages still dominated, and the target was dropped.

**Solution.** Merging the activation and down-projection edits failed at first. Both reused the same scratch buffers, and the merged kernel returned wrong results. The combine step reconciled the three edits into one kernel, the tiled projection feeding the fused activation and the in-place GEMM, at 77.4% SOL.

#### Grouped-query attention with rotary embeddings.

**Setting.** The reference scores 22.4% SOL and a true evaluation takes about two minutes.

**Search.** One target was the kernel’s tile size and occupancy. Its yardstick, a reduced-input microbenchmark, timed one long-context shape at a reduced token count, 13 seconds. It assumed that a tile or warp change shifts every shape the same way. The fidelity test checked that assumption against true evaluations and validated the yardstick at hour 1.1. The agent then swept tile and warp configurations.

**Solution.** The winning configuration split the causal-pass loops and unified the tiling at 128 by 32. This edit alone took the kernel to 39% SOL, and with the edits on its other targets the kernel scored 71.5%.

#### GEMM with 𝑁= 5120 and 𝐾= 2048.

**Setting.** The reference scores 48% SOL, already close to the cuBLAS ceiling. A true evaluation takes about 24 minutes.

**Search.** The target was the tile size and pipeline depth for each range of 𝑀. The yardstick timed the matmul over the shapes in each range in about 20 seconds, about 70× faster, so the agent swept many tilings between true evaluations. The yardstick passed the fidelity test after six true evaluations.

**Solution.** The kernel finished at 51.4% SOL. As in the mixture-of-experts kernel, the yardstick is built around the shape ranges the target depends on.

#### SciPy fast Fourier transform.

**Setting.** A SWE-fficiency task on SciPy’s fast Fourier transform code. The expert patch gives 1.71× over the base code. A true evaluation runs the tests and times the workload, about 3.4 minutes, the shortest in the sample.

**Search.** One of the targets was the code for prime transform lengths. Agents built six yardsticks on this task, a shortened run and small paired benchmarks of the transform, and four passed the fidelity test. One agent found a faster method for prime lengths (Rader’s algorithm), another a build that picks newer CPU vector instructions at run time, and a third a merged step for lengths divisible by 13.

**Solution.** The combine step merged the three edits into one patch, confirmed at 4.45× over the base code, against 3.89× for Claude Code.

<a id="table-18"></a>

#### Table 18 · Robustness

[PDF p. 35](duodiscover-original.pdf#page=35)

**Caption.** DuoDiscover under missing, unreliable or noisy yardsticks, and its score sensitivity to 𝛼 and seed, on the 50 SOL-Exec kernels and 20 SWE-fficiency tasks.

| Condition | What happens | Confirmed score |
| --- | --- | --- |
| No reliable yardstick | search runs on true evaluations alone until the orchestrator moves the agent on | equals Claude Code’s search, the method’s floor |
| Unreliable yardstick | rejected before validation, 5 to 9% of true evaluations spent | never below the baseline, search resumes on a rebuilt yardstick |
| Noisy true evaluation | the noise is measured and folded into the test | no false gain from timing jitter |
| 𝛼 from 0.01 to 0.10 | the fidelity test is stricter or looser | within a 1.4% band, lowest at 0.01 |
| Three seeds, 50 kernels | each kernel rerun three times | within ±1.12% of the mean, 78% of gains shared, Claude Code ±3.27% |
| Three seeds, 20 repository tasks | each task rerun three times | within ±1.8% of the mean, 81% of gains shared, Claude Code ±5.21% |


<a id="sec-f-5"></a>

### F.5. Robustness

Source · [PDF p. 35](duodiscover-original.pdf#page=35)

We stress DuoDiscover where a fast yardstick that correlates with the true evaluation is hard to find and measure its run-to-run spread across seeds ([Table 18](#table-18)).

**No reliable yardstick.** Over the 50 SOL-Exec kernels and 20 SWE-fficiency tasks whose run logs we analyzed ([Appendix F.2](#sec-f-2)), on average 4 of the 15 targets per kernel run and 2 of the 20 tasks never produce a validated yardstick. On those, the search runs on true evaluations alone until the orchestrator moves the agent on. That is the method’s floor.

**Unreliable yardstick or noisy evaluation.** We plant a misleading yardstick. The fidelity test catches the disagreement within 3 to 5 true evaluations, rejects it, and the search recovers on a rebuilt one. For a noisy true evaluation, the fidelity test measures the run’s own noise and folds it into its test, so timing jitter does not raise a false gain.

**𝛼 and seeds.** 𝛼 is the significance level of each fidelity-test recheck ([Appendix A.1](#sec-a-1)). It is 0.05 throughout. Sweeping it from 0.01 to 0.10 keeps the confirmed score within a 1.4% band, lowest at 0.01. A smaller 𝛼 validates a yardstick only after more of the run’s true evaluations, so fewer go to hill-climbing, and a larger 𝛼 lets more drifted yardsticks through, which the true evaluations catch. Three seeds per task give the spreads in [Table 18](#table-18), summarized in [Section 4](#sec-4), and 78% and 81% of confirmed gains recur in at least two of the three runs.

---

<a id="boxweave-practice"></a>

## BoxWeave practice

The remainder is local engineering guidance. The paper assumes an objective. A bare BoxWeave request delegates an earlier choice to the agent. The agent must explain why a particular user outcome deserves attention. A repair may have a binary outcome. Neither autonomous repository triage nor a repair verdict follows from a kernel leaderboard.

### Decide before editing

1. Read the current revision and previous handoff retry. Treat that retry as evidence, not the default next topic. Survey several BoxWeave surfaces on this baseline: MCP tools, control and lifecycle, state reads, recovery and UNKNOWN handling, network, install and upgrade, CI and tests, and correctness or refusal behavior. Inventory lists packages, MCP tools, recent commits, recently changed product files, those surfaces and a defect survey; it does not choose the topic. Inventory marks source tests, recent CI, recently changed product files and correctness or recovery symptoms unobserved until they are inspected. Unobserved is not none found. Inspect remaining source cost, failing tests, recent CI, correctness or recovery defects, and independent open PRs. Read the recently changed product files and compare sibling readers of the same ledger fact. Passing tests or CI are not none found. An independent PR does not erase remaining cost on the current baseline, and it is not a merge target. If a controller is connected, live status, attention, version match and the first issues page are optional checks, not the default topic. Historical repairs and named PRs are not a search menu. Recheck current source. Catalog at least three leads from at least two families and two surfaces, including one inspected correctness or recovery lead. Record defect_inspection before discover, including a known search-surface list that covers failing tests or recent CI, recent_source, the product files that were read and at least two compared readers. Discover refuses an unobserved inspection, a none_found that only cites tests or CI, a skipped correctness or recovery lead that does not cite that source comparison, and a latency choice while a reproduced defect remains a candidate. Dry-run, freeze and the optional SQLite helper recheck that discover-complete opportunity and refuse a mismatched contract family. Mark last-handoff, already-landed and saturated topics as covered or skip unless remaining cost or a remaining defect was remeasured. Compare those leads by impact, recurrence, risk and cost to verify, including bugs and recovery, not only latency. Do not skip a reproduced defect only because a latency lead is easier to measure. State why the strongest alternative lost, including a rejected lead from another surface. Use diagnostics, verification, lab, MCP or CI guidance as evidence when that family is in play; those routes do not replace this round. A `DuoDiscover DuoDiscover` round follows the same steps and also records each input, output and skipped required step, then writes a local process report and a self-review. That report evaluates DuoDiscover itself, including whether required notes were recorded before freeze, whether a failed evaluation kept its reason, whether a performance evaluation recorded a passing workload oracle and repeated samples, and whether the last verdict used the full evaluate JSON. An earlier screening refusal is recovered when a later verdict uses complete evidence. Write candidate patches with `git diff` so paths keep `a/` and `b/` prefixes. An earlier `inspect-patch` refusal is recovered when a later `inspect-patch` succeeds. Self-review then proposes DuoDiscover repairs from that generated evidence, the confirmed candidate patch and the frozen oracle. `process_ok` is not evidence that DuoDiscover needs no change. Apply every `APPLY` finding, and if the runner returns none, still inspect the candidate and oracle for a coverage gap the process checklist missed. Apply only justified skill, runner, test or practice-note changes. It does not replace the frozen true evaluation, start a second product round, or authorize product-code changes. Ordinary rounds still keep the same product evidence in `last-handoff.json`.
2. Define one observable result. For a durable operation, distinguish admission latency from time to the requested state. For a bug, identify the exact wrong behavior. Preserve unknown and refusal outcomes. Use only the evidence tier you can actually support. If installed evidence is missing, record that gap and continue with a feasible source opportunity.
3. Dry-run the check on the baseline, then freeze the input distribution, expected output, allowed files, evaluator identity, budget, stop conditions and regression limits. A correctness freeze requires that dry-run to fail with the intended oracle. Record the repaired behavior the check will accept after the intended repair. The success condition is that repaired behavior. Do not freeze an assertion that can pass only while the defect remains. Preserve the evaluator outside candidate control. If the metric needs revision, restart the comparison and explain why. The default round measures the true evaluation directly. Use a yardstick only when that evaluation is expensive. On a noisy performance path, evaluate the frozen baseline twice before the first screening verdict so Appendix A.1 noise is frozen. Pool log residuals over every snapshot evaluated more than once, including later candidate and final retests, and recompute that noise after those repeats.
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
- On a performance path require correct behavior on both sides. Retest the nominated diff and a fresh baseline under comparable conditions, and replay the surrounding workload oracle from scratch. A regression, a result indistinguishable from noise and an invalid run need separate explanations. On a repair path verify the intended failure disappears without weakening surrounding checks.
- If a change makes a local metric look better, ask what disappeared. For example, deleting a post-I/O consistency read can make a benchmark faster while hiding an intervening state change. Exercise that interleaving before considering a win. This example does not select a default optimization target.
- Save enough evidence to reproduce the decision. Another round should learn what would change the conclusion. A new identifier by itself adds no knowledge. A `COMPLETED` handoff keeps the baseline SHA, frozen check and oracle digest, full evaluate JSON, final verdict, evidence tier and independent Draft PR. If an independent Draft PR already carries that confirmed product change, reuse that PR instead of opening a duplicate. Source timing is not installed acceptance. The workload oracle must cover the path that changed, including a real `OpenDiagnosticSnapshot` call when that path is a state read, and orphan binding diagnosis when the allowed paths include issues network diagnosis. A passing performance oracle records those executed checks; a source comment is not enough. Refuse a candidate that edits a timer, fixture, test or oracle, and refuse a score taken from whole-command wall time, a skip, an unmatched test or a compile-only success.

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

<a id="verification-record"></a>

## Verification record

The reader checks the pinned PDF hash, the extracted text blocks and word positions, and that this guide still contains the paper’s captions, tables, figure readings and jump targets. It reads only the adjacent PDF and this file. Control characters inserted by one PDF extractor, such as a backspace or tab inside equation (1), are ignored when comparing words. The check does not require a particular extractor’s control-byte counts.

```sh
python3 source_reader.py
python3 source_reader.py --page 17
```

Display notes that belong to the PDF extraction, not to the reading order: page 3 keeps trailing spaces; equation (1) on page 17 uses encoded braces; pages 29–31 draw N and τ with misencoded glyphs. The bibliography extraction writes `N. V˜u`; the printed name is N. Vũ, and this guide uses the printed form. Image descriptions were checked against the rendered figures. Unlabeled bar heights were not digitized into invented percentages. Equal bar tops are marked as ties. The BoxWeave examples are local guidance. No benchmark was rerun to reproduce the paper.
