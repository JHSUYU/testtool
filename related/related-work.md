# Related work: testing the agent ↔ serving-frontend interaction chain

Survey date: 2026-11-22. Window: 2023 – Nov 2026, including arXiv and non-paper artifacts (repos, issues, vendor posts).

Target topic: testing / fuzzing / verifying the chain
`agent runtime → client SDK → gateway (LiteLLM etc.) → serving frontend (chat template, tool-call parser, reasoning parser, streaming) → and back`, over many turns, with sub-agent delegation. Engine-backend performance (KV cache, scheduling) is out of scope.

## How to read this file

Every item was looked up on the web in this session. Two verification levels:

- **[V]** I opened the primary page (arXiv abstract, repo README, vendor post, issue) and the summary below is based on it.
- **[S]** Title, ID and venue were confirmed from search-result listings of the primary page, but I did not open the page itself. Details are from the listing/snippet.

Caveats that apply throughout:

- Page contents were read through an automated summariser. Titles, IDs, authors and dates are reliable; **re-check specific numbers against the PDF before citing them in a paper**.
- "Does NOT cover" statements are my reading of abstracts/READMEs, not of full papers. For the 4-5 closest works (section 0) the full text should be read before the positioning is finalised.
- Where I am unsure of a venue or author list, it says so. Items I could not confirm are listed in section 7 and deliberately not described.

## 0. Bottom line

1. **The performance side is crowded and irrelevant to correctness.** Parrot, Autellix/Agentix, Teola/Ayo, KVFlow, Continuum, Pie, Murakkab and a dozen 2026 preprints all treat the agent↔serving interface as a scheduling/caching opportunity. None checks whether what crosses that interface is semantically right.
2. **The correctness side was nearly empty until mid-2026 and has filled in fast since.** Between July and November 2026 several directly adjacent pieces appeared, each covering one hop or one layer:

| Closest work | Layer it covers | What it leaves open |
|---|---|---|
| isloss, "Testing Conversation Preservation Across LLM APIs" (arXiv 2611.15543, 11 Nov 2026) | Gateway/translator hop (LiteLLM, Vercel AI SDK, claude-code-proxy, ...) | Serving frontend (templates, parsers); multi-turn state; real model output; delegation |
| Wang & Sang, "Interface-Induced Trajectory Censoring" (arXiv 2609.03966) | Serving adapter (template + parser) as an evaluation confound | It is a measurement study, not a testing tool; no bug-finding method; no agent runtime/gateway |
| Tang & Zheng, "Measuring the Serving Stack Instead of the Model" (REALM @ EMNLP 2026) | Cross-stack probes (Ollama, llama.cpp, vLLM, SGLang) | Workshop-scale probes; single requests; no oracle; no multi-turn history |
| Chen et al., "Agent-Reactive Bugs at the Model-Harness Boundary" (arXiv 2607.15684) | Harness reacting badly to particular model outputs | Empirical study of issue reports only; harness side only; no serving frontend; no generator |
| `parser-conformance` (GitHub, unpublished) | vLLM tool-call + reasoning parsers, streaming parity | vLLM only; parser in isolation; seeds from existing tests; no templates, no multi-turn |
| `smg-project/bellwether` (GitHub, unpublished) | Render/parse/round-trip conformance of one gateway vs HF + vLLM | One gateway's regression gate; 2 checkpoints recorded; not a bug-finding technique |
| GRIEF (arXiv 2605.11202) | Fuzzing vLLM/SGLang with timed multi-request traces | Targets engine concurrency/KV-cache/crash bugs, not template/parser semantics |
| Ekka (ICML 2026) | Differential diagnosis of silent errors inside serving frameworks | Localises engine-internal errors given a reference; not interface/protocol bugs |
| K2 Vendor Verifier / Kimi Vendor Verifier | Black-box per-vendor tool-call conformance for one model family | Single-turn statistical check; says *that* a vendor deviates, not *where* in the chain |

3. **What is still open (details in section 5):** nobody composes the layers into one system under test; nobody checks multi-turn history invariants across heterogeneous backends; template↔parser inverse consistency exists only as scattered practitioner regression tests; delegation is studied only at the task-behaviour level; and there is no systems-venue paper on any of this.

Honest positioning consequence: "first to observe that the serving interface breaks agents" is **not** claimable (industry and three 2026 papers say it). "First cross-layer, multi-turn, automated testing of the whole chain with layer attribution" still appears claimable.

---

## 1. Systems papers recognising agent ↔ serving interaction

### 1.1 Performance-oriented (the bulk)

**Parrot** — Chaofan Lin, Zhenhua Han, Chengruidong Zhang, Yuqing Yang, Fan Yang, Chen Chen, Lili Qiu. "Parrot: Efficient Serving of LLM-based Applications with Semantic Variable." OSDI 2024. https://www.usenix.org/conference/osdi24/presentation/lin-chaofan (arXiv 2405.19888) [S]
- Does: introduces Semantic Variables that annotate prompt input/output regions so the service sees the dataflow between LLM requests of one application, enabling cross-request scheduling and batching.
- Does NOT cover: any correctness property. The interface is widened for optimisation; templates, tool-call parsing and message-history validity are not discussed.

**Autellix / Agentix** — Michael Luo et al. (incl. Joseph E. Gonzalez, Ion Stoica). arXiv 2502.13965 (Feb 2025) as "Autellix: An Efficient Serving Engine for LLM Agents as General Programs"; published at NSDI 2026 under the name **Agentix**. https://arxiv.org/abs/2502.13965 , https://www.usenix.org/conference/nsdi26/presentation/luo [S]
- Does: treats an agentic program (many LLM calls interleaved with tools) as the scheduling unit and prioritises calls by program-level progress to cut head-of-line blocking.
- Does NOT cover: correctness of what the program and the engine exchange. Note the rename when citing.

**Teola / Ayo** (same work; Ayo is the code name) — Xin Tan, Yimin Jiang, Yitao Yang, Hong Xu. "Teola: Towards End-to-End Optimization of LLM-based Applications." ASPLOS 2025. https://arxiv.org/abs/2407.00326 , code https://github.com/NetX-lab/Ayo [S]
- Does: represents each query's workflow as a primitive-level dataflow graph and orchestrates/parallelises it end to end (reported up to 2.09x speedup).
- Does NOT cover: correctness; cite as one item, not two.

**KVFlow** — Zaifeng Pan et al. (UCSD, AWS). "KVFlow: Efficient Prefix Caching for Accelerating LLM-Based Multi-Agent Workflows." NeurIPS 2025. https://arxiv.org/abs/2507.07400 [S]
- Does: workflow-aware KV-cache eviction and prefetch using an Agent Step Graph.
- Does NOT cover: correctness. Relevant only in that prefix caching depends on byte-stable re-rendered history (see llama.cpp issue #30357 in section 4, where a non-round-trippable template silently defeats it).

**Continuum** — Hanchen Li, Qiuyang Mang, et al. "Continuum: Efficient and Robust Multi-Turn LLM Agent Scheduling with KV Cache Time-to-Live." arXiv 2511.02230; listed on the ICLR 2026 site. https://arxiv.org/abs/2511.02230 [S]
- Does: keeps a request's KV cache pinned across a tool call for a computed TTL plus program-level FCFS, on vLLM.
- Does NOT cover: correctness.

**InferCept** — Reyna Abhyankar, Zijian He, Vikranth Srivatsa, Hao Zhang, Yiying Zhang. ICML 2024. https://arxiv.org/abs/2402.01869 [S]
- Does: avoids recomputation when generation is intercepted by a tool call.
- Does NOT cover: correctness of interception/resume semantics.

**Conveyor** — Yechen Xu, Xinhao Kong, Tingjun Chen, Danyang Zhuo. "Conveyor: Efficient Tool-aware LLM Serving with Tool Partial Execution." arXiv 2406.00059. https://arxiv.org/abs/2406.00059 [S]
- Does: starts executing a tool while the model is still decoding its call. Needs incremental tool-call parsing in the server.
- Does NOT cover: what happens when the partial parse is wrong; no testing of the streaming parser.

**ALTO** — Santhanam et al. (Stanford/CMU/Berkeley; author list not re-verified). EuroMLSys 2024; arXiv 2403.04311 (v3 retitled "Alto: Orchestrating Distributed Compound AI Systems with Nested Ancestry"). https://arxiv.org/abs/2403.04311 [S]
- Does: streams intermediate outputs between pipeline stages; discusses correctness of *routing* partial outputs across distributed stage instances.
- Does NOT cover: LLM-frontend semantics. Its "correctness" is aggregation/routing correctness, not template/parser correctness.

**Pie** — In Gim, Zhiyao Ma, Seung-seob Lee, Lin Zhong. "Pie: A Programmable Serving System for Emerging LLM Applications." SOSP 2025. https://arxiv.org/abs/2510.24051 [S]
- Does: decomposes the generation loop into handlers driven by user "inferlets" (Wasm), moving tool calling and structured generation into user programs.
- Does NOT cover: verification of inferlets or of the interface. Relevant as a design that *relocates* the template/parser layer rather than checking it.

**Tempo** (arXiv 2504.20068), **Murakkab** (Chaudhry et al., arXiv 2508.18298; listed as OSDI 2026), **Aragog** (arXiv 2511.20975), **Sutradhara** (MSR, arXiv 2601.12967), **AgentServe** (arXiv 2603.10342), **Scepsy** (arXiv 2604.15186), **MARS** (arXiv 2604.26963), **SAGA** (arXiv 2605.00528; self-described as accepted to HPDC 2026), **"Efficient Serving for Dynamic Agent Workflows with Prediction-based KV-Cache Management"** (arXiv 2605.06472) [all S]
- Do: SLO-aware scheduling, workflow orchestration, model routing, orchestrator-engine co-design, KV-cache prediction for agentic workloads.
- Do NOT cover: correctness. Useful only to show reviewers that the systems community already accepts "agentic serving" as a first-class workload.

**Zheng et al., "Semantics, Workflows, and Infrastructure: Understanding Agent Serving at Production Scale."** Yihao Zheng, Jingzhe Jiang, Dejiang Zhu, Zhiyuan Tan, Yang Tian, Tao Wang, Minchen Yu. arXiv 2609.34432 (28 Sep 2026). https://arxiv.org/abs/2609.34432 [V]
- Does: characterises a two-week, 11.7M-request trace from a production general-purpose agent platform (>10,000 GPUs) at task, workflow and infrastructure levels.
- Does NOT cover: failures. It is a workload characterisation; no error or bug analysis is mentioned in the abstract.

### 1.2 Is there anything on correctness in the systems literature?

Yes, but none of it is about the frontend/interaction semantics:

**LLM-42** — Raja Gond, Aditya K Kamath, Ramachandran Ramjee, Ashish Panwar. "LLM-42: Enabling Determinism in LLM Inference with Verified Speculation." arXiv 2601.17768; listed on Microsoft Research's SOSP 2026 publications page (venue not confirmed from the SOSP program itself). https://arxiv.org/abs/2601.17768 [S]
- Does: makes output deterministic despite floating-point non-associativity under dynamic batching, via a verify-rollback loop on SGLang.
- Does NOT cover: semantic correctness. It makes the token stream reproducible, which is an *enabler* for replay-based testing of the chain, not a test of it.

**Ekka** — Yile Gu, Zhen Zhang, Shaowei Zhu, Xinwei Fu, Jun Wu, Yida Wang, Baris Kasikci. "Ekka: Automated Diagnosis of Silent Errors in LLM Inference." ICML 2026; arXiv 2606.04594. https://arxiv.org/abs/2606.04594 [V]
- Does: differential debugging that aligns intermediate execution state of a target serving framework with a reference implementation to localise silent quality-degrading errors; 80% pass@1 on a benchmark of real silent errors; 4 new confirmed errors.
- Does NOT cover: (as far as the abstract shows) the client-facing protocol layer, multi-turn history, gateways or agents. It diagnoses a known-bad run against a reference; it does not generate tests. Whether its benchmark includes chat-template/parser errors should be checked in the full text — **this is the systems-group paper closest in spirit and a likely reviewer comparison point.**

**GRIEF** — see section 3.1. Concurrency/KV-cache isolation fuzzing of vLLM and SGLang.

**"Not All Errors Are Equal"** — Yafan Huang, Sheng Di, Guanpeng Li. ICS 2026; arXiv 2606.02430. https://arxiv.org/abs/2606.02430 [V]
- Does: fault injection of soft errors into LLM inference; 17 takeaways on error propagation.
- Does NOT cover: software/interface bugs. Hardware-fault resilience only.

**Tool side-effect semantics** — "Atomix: Timely, Transactional Tool Use for Reliable Agentic Workflows" (arXiv 2602.14849) and "Where Does Exactly-Once Live? Model, Harness, and Tool-Contract Effects on Duplicate Side Effects in LLM Agents" (arXiv 2609.29095) [S, titles and snippets only].
- Do: transactions / idempotency for tool effects.
- Do NOT cover: the model-serving side of the chain; they are about the agent↔tool edge.

I could not enumerate the complete OSDI 2026 and SOSP 2026 programs. The OSDI 2026 session listings I saw contained LLM-serving performance papers (context caching, request scheduling, multi-LLM memory) and nothing on interface correctness.

---

## 2. Empirical bug studies

### 2.1 Inference / serving engines

**Liu et al., "A First Look at Bugs in LLM Inference Engines."** Mugeng Liu, Siqi Zhong, et al. (Peking University and others). arXiv 2506.09713; v2 states acceptance at ACM TOSEM. https://arxiv.org/abs/2506.09713 [S]
- Does: 929 real bugs from llama.cpp, vLLM, DeepSpeed, MLC-LLM, TensorRT-LLM; six symptom types and 28 root causes; notes that over 35% of bugs are non-crash, so crash oracles are insufficient.
- Does NOT cover: (to be confirmed in the full taxonomy) the frontend layer as a first-class category, the interaction with clients/agents, or multi-turn behaviour. It is engine-wide and single-system. **Read its taxonomy before claiming a frontend-specific study is new.**

**Yu et al., "Towards Understanding Bugs in Distributed Training and Inference Frameworks for Large Language Models."** Xiao Yu, Haoxuan Chen, Feifei Niu, Xing Hu, Jacky Wai Keung, Xin Xia. arXiv 2506.10426. https://arxiv.org/abs/2506.10426 [S]
- Does: 308 fixed bugs from DeepSpeed, Megatron-LM, Colossal-AI.
- Does NOT cover: serving frontends at all (no vLLM/llama.cpp/TGI/Ollama).

**FailureAtlas** — Vishal Pandey, Gopal Singh. "FailureAtlas: A Taxonomy of Failure Modes in Multi-Provider LLM Serving Infrastructure." arXiv 2607.17525 (20 Jul 2026). https://arxiv.org/abs/2607.17525 [V]
- Does: two-axis taxonomy (origin layer × loud/silent) for LLM *gateways*, populated with five catalog entries (public bug reports plus the authors' stress tests), including a race that loses conversation history and a streaming index collision corrupting tool-call payloads.
- Does NOT cover: scale (five entries), serving frontends, agents, or any detection technique. Useful as a citation that silent gateway failures exist; weak as prior art.

### 2.2 Serving stack as a hidden variable (measurement, not bug-finding)

**Wang & Sang, "Interface-Induced Trajectory Censoring."** Wenbo Wang, Di Sang. arXiv 2609.03966 (v1 3 Sep 2026, v3 22 Oct 2026). https://arxiv.org/abs/2609.03966 [V]
- Does: shows that changing only the serving adapter (weights fixed) moves BFCL v4 subset scores drastically (a search snippet cites 0.00 → 0.96 on `simple_python`); a parser experiment shows template and parser only work when replaced *together*; the share of call-shaped outputs the interface misses grows with model size for Qwen2.5-Coder; extends to tau-bench retail; argues for layer-wise observability and conformance checks.
- Does NOT cover: a testing method. It quantifies the effect on evaluation and training; it does not find bugs automatically, does not cover gateways/agent runtimes, and does not address multi-turn history re-rendering or delegation. **Closest conceptual precedent for "template and parser are a coupled pair".**

**Tang & Zheng, "Measuring the Serving Stack Instead of the Model: Hidden Confounds in Local Tool-Use Evaluation."** Lijuan Tang, Yuemeng Zheng. REALM 2026 workshop (EMNLP 2026), pp. 86-94; arXiv 2609.26693. https://aclanthology.org/2026.realm-1.7/ [V]
- Does: cross-stack probes on Ollama, llama.cpp, vLLM, SGLang show the same tool request is handled differently (Ollama gates tool mode per model via a template flag; some models rejected before inference; SGLang returning calls as text by default); harness misrecords rejections as "model declined"; constrained decoding removes parse failures but can cause non-termination; ends with a reporting checklist.
- Does NOT cover: automated testing, oracles, multi-turn histories, gateways, or bug reports upstream. 9-page workshop paper about evaluation hygiene.

**Pape, Evertz, Schönherr, "The Silent Hyperparameter: Quantifying the Impact of Inference Backends on LLM Reproducibility."** arXiv 2605.19537; listed as a NeurIPS 2026 poster. https://arxiv.org/abs/2605.19537 [S]
- Does: with weights, decoding parameters and hardware fixed, backend choice alone shifts benchmark scores by up to 16.6 points across five engines; traces causes to prefix caching, CUDA graphs, custom kernels, logit-processing defaults.
- Does NOT cover: tool calling, templates/parsers, agents. Numeric/engine-level divergence only.

**Masoudian et al., "What We Observe as LLM Behavior Can Be a Side-effect of Inference Backend."** Shahed Masoudian, Passant Shafaei, Monorama Swain, Markus Schedl. arXiv 2608.04714. https://arxiv.org/abs/2608.04714 [V]
- Does: fully crossed study (3 models × 5 frameworks × 6 benchmarks × 4 generation modes); attributes roughly 39% of out-of-the-box variability to the backend.
- Does NOT cover: tool use or agentic multi-turn; no bug localisation.

**Li, Zhang, Lv, "Constraint Tax in Open-Weight LLMs: An Empirical Study of Tool Calling Suppression Under Structured Output Constraints."** arXiv 2606.25605. https://arxiv.org/abs/2606.25605 [V]
- Does: when tool calling and JSON-Schema structured output are both enabled (vLLM/SGLang), grammar masks make tool-call tokens unreachable and models silently stop calling tools.
- Does NOT cover: anything beyond this one feature interaction; no general method for finding feature-interaction bugs.

### 2.3 Agent frameworks and agent issues

**Xue et al., "A Characterization Study of Bugs in LLM Agent Workflow Orchestration Frameworks."** Ziluo Xue, Yanjie Zhao, Shenao Wang, Kai Chen, Haoyu Wang. ASE 2025 (ASE site lists it under Industry Showcase). DOI 10.1109/ASE63991.2025.00278. [S]
- Does: 1,026 bug instances from LangChain, LlamaIndex, Haystack PRs; nine root causes, six symptoms.
- Does NOT cover: the serving side; bugs are classified inside the framework.

**Zhang, Zhang, Tan, "Understanding Bugs in Modern Agentic Frameworks: A Study of Symptoms, Root Causes, and Triggering Conditions."** ASE 2026; arXiv 2604.08906. https://arxiv.org/abs/2604.08906 [V]
- Does: 409 fixed bugs in LangChain, LangGraph, CrewAI, AutoGen, SmolAgents; five-layer abstraction; finds the **model integration layer is the most bug-prone yet least tested (47% test inclusion)**; first study of triggering conditions.
- Does NOT cover: the other side of that integration boundary (what the server did), nor any testing technique. Its key finding is direct motivation for our topic and should be cited as such.

**Zhu et al., "Where Agent Frameworks Fall Short: Examining Functional Challenges and Usability Concerns"** (earlier versions titled "Bugs in Modern LLM Agent Frameworks: An Empirical Study"). Xinxue Zhu, Yanzhou Mu, Xiaoyu Zhang, Tianlin Li, Chao Shen, Chunrong Fang, Yang Liu, Juan Zhai. arXiv 2602.21806 (v4 Aug 2026). https://arxiv.org/abs/2602.21806 [V]
- Does: 5,669 bug reports and 809 feature requests from AutoGen, CrewAI, LangChain, LangGraph, MetaGPT; bugs stem disproportionately from APIs, configuration, **parsing and serialization**; recommends testing API call sequences, structured LLM outputs and serialization boundaries.
- Does NOT cover: doing that testing; serving frontends. Title and numbers changed across versions — cite a specific version.

**Islam et al., "When Agents Fail: A Comprehensive Study of Bugs in LLM Agents with Automated Labeling."** ISSRE 2026; arXiv 2601.15232. https://arxiv.org/abs/2601.15232 [V]
- Does: 1,268 bug posts (Stack Overflow, GitHub, HF forums) across seven frameworks; automated labelling agent.
- Does NOT cover: serving-layer causes; application-developer bugs.

**Shah et al., "Characterizing Faults in Agentic AI: A Taxonomy of Types, Symptoms, and Root Causes."** Mehil B Shah, Mohammad Mehdi Morovati, Mohammad Masudur Rahman, Foutse Khomh. arXiv 2603.06847. https://arxiv.org/abs/2603.06847 [V]
- Does: 385 sampled faults from 40 repos; 34 fault types; root causes include data-schema mismatches and "instability in model interfaces"; association rules show cross-component propagation.
- Does NOT cover: mechanism-level analysis of the model interface or the server; no tooling.

**Chen et al., "Understanding Agent-Reactive Bugs at the Model-Harness Boundary: An Empirical Study of LLM Agent Issue Reports."** Jingyi Chen, Songqiang Chen, Hengcheng Zhu, Jialun Cao, Jiasi Shen, Shing-Chi Cheung. arXiv 2607.15684 (17 Jul 2026). https://arxiv.org/abs/2607.15684 [V]
- Does: defines *agent-reactive (AR) bugs* — failures that occur only when a particular LLM response triggers an abnormal harness reaction; 255 reports from Codex, Gemini-CLI, LangChain, CrewAI (8.4% of actively discussed issues per a listing); two-axis taxonomy (symptom × triggering LLM behaviour); many are silent with no oracle; calls for oracles, reproduction support, fault localisation.
- Does NOT cover: generating such triggers, the serving frontend (templates/parsers sit *between* the model and the harness and are not in its scope), gateways, or systematic multi-turn/delegation analysis (one forked-sub-agent case is described anecdotally). **This is the closest prior statement of "the model is an input source that triggers harness bugs"; our framing must cite it and extend it down the stack.**

**Rahardja et al., "Can Agents Fix Agent Issues?" (AgentIssue-Bench).** Alfin Wijaya Rahardja, Junwei Liu, Weitong Chen, Zhenpeng Chen, Yiling Lou. NeurIPS 2025; arXiv 2505.20749. https://arxiv.org/abs/2505.20749 [S]
- Does: taxonomy of 201 agent-system issues (6 categories, 20 sub-categories); 50 reproducible tasks; SE agents resolve 0.67%-4.67%.
- Does NOT cover: detection; serving side. It is a repair benchmark.

**MAST** — Mert Cemri, Melissa Z. Pan, et al. "Why Do Multi-Agent LLM Systems Fail?" arXiv 2503.13657; NeurIPS 2025 (poster pages exist; proceedings citation not checked). https://arxiv.org/abs/2503.13657 [S]
- Does: 14 failure modes in 3 categories (specification, inter-agent misalignment, task verification) from annotated traces of seven MAS frameworks.
- Does NOT cover: infrastructure. Failures are behavioural/semantic at the agent-conversation level; the serving chain is assumed correct.

**Model-vs-harness attribution** — "Model or Harness? An Interaction-Centric Taxonomy for Localizing Agent Failures" (Harsh Raj et al., arXiv 2607.28802) and "When Agents Fail: Model or Harness — Who's to Blame?" (Shao Zhang et al., arXiv 2610.32483). [S]
- Do: a 41-mode taxonomy routing failures to model/harness/environment/benchmark; and model-harness fit metrics across four harnesses.
- Do NOT cover: the layers in between (gateway, serving frontend); attribution is two- or four-way and judge-based, not mechanistic.

**"Which Agent Causes Task Failures and When?" (Who&When)** — ICML 2025 per a secondary citation, arXiv 2505.00212. [S, secondary only] Failure attribution among agents in a multi-agent log; no infrastructure layer.

### 2.4 Integration of LLMs into software

**Shao, Wan, et al., "Are LLMs Correctly Integrated into Software Systems?"** ICSE 2025; arXiv 2407.05138. https://arxiv.org/abs/2407.05138 [S]
- Does: 100 open-source RAG-enhanced LLM applications; 18 defect patterns across four components; Hydrangea defect library (546 defects).
- Does NOT cover: agents with tool-calling loops, serving frontends, gateways. Application-side integration (prompt construction, context limits, vector DB).

**Hasan et al., "An Empirical Study of Testing Practices in Open Source AI Agent Frameworks and Agentic Applications."** arXiv 2509.19185; later version lists *Empirical Software Engineering*. https://arxiv.org/abs/2509.19185 [S]
- Does: 39 frameworks and 439 agentic apps; over 70% of test effort goes to deterministic components (tools, workflows).
- Does NOT cover: any new testing technique; confirms the model-facing boundary is under-tested.

### 2.5 MCP

**Hasan et al., "Model Context Protocol (MCP) at First Glance: Studying the Security and Maintainability of MCP Servers."** arXiv 2506.13538. [S] — 1,899 servers; code smells, bugs, vulnerabilities. Server code quality only.

**Taraghi, Morovati, Khomh, "Real Faults in Model Context Protocol (MCP) Software: a Comprehensive Taxonomy."** arXiv 2603.05637. https://arxiv.org/abs/2603.05637 [V] — taxonomy with five high-level categories (a listing says 407 labelled issues) plus practitioner survey. Servers only.

**Owotogbe et al., "A Taxonomy of Runtime Faults in Model Context Protocol Servers."** arXiv 2606.05339. https://arxiv.org/abs/2606.05339 [V] — 833 fault threads from 473 server repos; 11 categories / 73 leaf types incl. protocol interaction, schema enforcement, model-provider integration. Explicitly leaves MCP **clients and agentic systems** to future work.

**Majeed, Mahmoud, Nadi, "An Empirical Study of Model Context Protocol Applications."** arXiv 2607.25635. https://arxiv.org/abs/2607.25635 [V] — 1,723 MCP client applications; configuration, SDK use, human-in-the-loop practices. Practices, not bugs.

None of the MCP work covers the model-serving edge: MCP is the agent↔tool protocol, orthogonal to the agent↔model protocol we target. I found no empirical bug study of MCP *clients*.

### 2.6 Tool-calling failures and delegation

**ToolScan** — arXiv 2411.13547 (authors not re-verified; cited elsewhere as an ICLR 2025 workshop paper). [S] Seven error types in tool-use (wrong argument names/types/values, hallucinated function names, invalid format, ...). Attributes all errors to the model.

**BFCL** — Shishir G. Patil et al. "The Berkeley Function Calling Leaderboard (BFCL): From Tool Use to Agentic Evaluation of Large Language Models." ICML 2025 (PMLR 267). https://proceedings.mlr.press/v267/patil25a.html [S] Benchmark with AST-based checking. Measures the model through one adapter per model; Wang & Sang show those adapters dominate some scores.

**Stojanovska et al., "Lost in Delegation: Studying the Effectiveness of Task Orchestration in Generative Search."** arXiv 2611.16526 (12 Nov 2026). https://arxiv.org/abs/2611.16526 [V]
- Does: delegation gives no consistent accuracy gain; failure modes are distorted delegated queries, inefficient tool use, information lost between agents.
- Does NOT cover: protocol/infrastructure causes. The losses are in what the LLM *writes* in the brief, not in what the stack does to the messages.

**"Multi-Agent Memory Inconsistency: Where Factual Conflicts Disappear in LLM Agents"** — arXiv 2611.22245. [S, snippet only] Evidence loss at worker→lead handoff. Behavioural.

---

## 3. Testing / fuzzing / verification tools aimed at this stack

### 3.1 Fuzzing and diagnosing serving engines

**GRIEF** — Yunze Zhao, Yibo Zhao, Yuchen Zhang, Zaoxing Liu, Michelle L. Mazurek. "Continuous Discovery of Vulnerabilities in LLM Serving Systems with Fuzzing." arXiv 2605.11202 (11 May 2026). https://arxiv.org/abs/2605.11202 [V]
- Does: greybox fuzzer for live inference engines that mutates *timed multi-request traces*; oracles for crashes, hangs, performance anomalies and silent output corruption (confirmed by replay with log-probability checks); 15 vulnerabilities in vLLM and SGLang, 10 confirmed, 2 CVEs (KV-cache isolation, cross-request interference, liveness).
- Does NOT cover: the semantic frontend. Its inputs are request traces and its corruption oracle is log-prob equivalence, so a template that renders history wrongly or a parser that drops a tool call is invisible to it. No agents, gateways, or multi-turn conversation semantics.

**Ekka** — section 1.2. Differential diagnosis, not test generation.

Security fuzzing of model-file parsers (GGUF etc.) exists in vendor advisories but is unrelated to the chat interface; not surveyed.

### 3.2 Tool-call / reasoning parser testing

**`oscar030406/parser-conformance`** — GitHub repo, Apache-2.0, v0.2.0, no paper, 0 stars at time of reading. https://github.com/oscar030406/parser-conformance [V]
- Does: pytest plugin that records the outputs vLLM's own parser tests feed to each parser, then derives variants (token-boundary truncation, text before/after, token-by-token and 2-8-token chunked streaming) and checks invariants: `tools_called` flag consistent with calls, content preserved when no call is found, streaming equals non-streaming, prefix handling, parser-state reuse, reasoning prefix/suffix preservation. Targets ~60 tool parsers and ~40 reasoning parsers. Reports bugs (e.g. `deepseek_v31`, `hy_v3`, `ernie45` set `tools_called` with no parsable call and drop content; `internlm2` raises on malformed JSON; text before `<think>` dropped in `deepseek_r1`) with upstream PRs.
- Does NOT cover: chat templates; multi-turn re-rendering; real or model-distribution-aware output (seeds are whatever vLLM's tests already contain); other engines; gateways; agents. **Closest existing artifact to "fuzz the parser stack"; overlaps with a stream/non-stream parity oracle. Unpublished, so it does not block a paper, but it must be acknowledged.**

**`thisbejim/llm-output-fuzz`** — GitHub, MIT, single commit, 0 stars. https://github.com/thisbejim/llm-output-fuzz [V]
- Does: offline generator of 11 JSON-level mutations (truncated JSON, markdown fence, trailing text, duplicate key, wrong type, ...) in three envelope shapes for testing consumers of structured output.
- Does NOT cover: streaming, templates, model-specific tool-call syntaxes, multi-turn. Finds nothing itself.

**In-tree fuzzing in vendor PRs** — NVIDIA TensorRT-LLM PR #19935 (GLM tool/reasoning parsers; reportedly ~5,000 texts × ~25 chunkings per parser checking streaming equals whole-text) and Blaizzy/mlx-vlm PR #2635 (six malformed shapes, chunked vs whole). [S] Evidence that stream/non-stream parity is becoming a standard unit-test idiom per parser; per-project, not cross-layer.

**vLLM parser security advisories** — CVE-2025-48887 (ReDoS in the pythonic tool parser's nested regex, fixed in 0.9.0) and CVE-2025-61620 (resource exhaustion via user-supplied Jinja `chat_template` / `chat_template_kwargs`). https://nvd.nist.gov/vuln/detail/CVE-2025-48887 [S] Evidence that the parser and template layers are an attack/robustness surface; found manually.

### 3.3 Chat-template testing and template ↔ parser consistency

**`smg-project/bellwether`** — GitHub, Apache-2.0, 338 commits, no paper. https://github.com/smg-project/bellwether [V]
- Does: GPU-free conformance harness for the SMG gateway. *Render side*: gateway must produce the same prompt token IDs as the checkpoint's HF template / vendor encoder, with vLLM's render server as second source. *Parse side*: gateway must turn engine output tokens into the same content / reasoning / tool calls. *Round trip*: rendering the parsed message back through the template should reproduce the original output. Fixture-recorded; differences classified as regression / engine defect / disputed.
- Does NOT cover: more than one gateway; more than two recorded checkpoints (Qwen3-8B, DeepSeek-R1) at time of reading; streaming chunk plans (planned); agents; multi-turn drift; automatic input generation. **It is the only artifact I found that states the template↔parser round-trip property explicitly as a conformance check.**

**gufo-org/gufo PR #508** (Oct 2026) — regression test rendering a past assistant tool call through each dialect's template and feeding the bytes back through the parser. [S] Same idea, two dialects, one project.

**huggingface/transformers issue #45419, "Chat template inconsistencies in tool-calling support"** (filed 13 Apr 2026 by an HF member). https://github.com/huggingface/transformers/issues/45419 [V]
- Does: manual matrix over 20 tool-calling templates × {`arguments` as dict vs JSON string} × {`content` None / "" / missing}. DeepSeek V3 templates reject dicts; Llama, Gemma, Qwen2.5, gpt-oss templates silently double-escape string arguments; 7/20 templates misbehave on some `content` variant (e.g. rendering literal "None"). Proposes a linting Space. Maintainer response: string arguments are undefined behaviour; no contract will be enforced.
- Does NOT cover: automation, parsers, engines, multi-turn. But it is direct evidence that **the input contract of chat templates is unspecified**, which is exactly what makes cross-layer bugs possible.

**llama.cpp in-tree tests** — `tests/test-chat.cpp`, `test-chat-peg-parser.cpp`, `test-chat-auto-parser.cpp`, `test-chat-template` (seen via mirrors; I did not read upstream at a specific commit). [S] Per-template golden tests for rendering and parsing. Hand-written examples; no cross-engine comparison, no generation.

**Chat-template security work** (different goal, same surface):
- ChatBug — Jiang, Xu, Niu, Lin, Poovendran. AAAI 2025; arXiv 2406.12935. [S] Template-format knowledge used for jailbreaks.
- Fogel, Hofman, Cohen, Vainshtein, "Inference-Time Backdoors via Chat Templates: From LLM Supply Chains to Agentic System Compromise." arXiv 2602.04653 (ICLR 2026 Trustworthy AI workshop). https://arxiv.org/abs/2602.04653 [V] Malicious templates as weight-free backdoors across 18 models and four engines.
- ChatInject — Chang et al., arXiv 2509.22830 (listed as ICLR 2026). [S] Forged template tokens in tool outputs.
- Do NOT cover: benign bugs. Adversary is a human attacker or supply chain, not an innocently mismatched template/parser pair.

I found **no paper** proposing a chat-template linter, static analysis of Jinja chat templates, or systematic template↔parser round-trip testing.

### 3.4 Gateway / API-translation testing

**isloss** — Xin Liu, Xu Han, Yuxin Wang, Haoran Song, Mingjian Zhao, Lei Wang. "Testing Conversation Preservation Across LLM APIs: A Rule-Based Oracle for Detecting Silent Information Loss." arXiv 2611.15543 (11 Nov 2026), comment: "Research report". https://arxiv.org/abs/2611.15543 [V]
- Does: deterministic oracle that maps source and translated requests/replies to a shared IR (ConvIR) and applies rules separating legitimate format change from information loss, distinguishing avoidable loss from target-API limits. Detects 95/125 planted faults with 2/100 false alarms; 18.5% of completed translations in a synthetic suite silently change prompt, role or tool information; 36.4% of translated reply streams cause exceptions or corruption in at least one tested OpenAI SDK; a listing says it covers 14 translation paths over five translators incl. LiteLLM, Vercel AI SDK, claude-code-proxy, with extra tests on Portkey, Bifrost, new-api.
- Does NOT cover: the serving frontend behind the gateway (templates, tool/reasoning parsers); stateful multi-turn evolution (it checks one translation at a time, as far as the abstract shows); real agent runtimes; delegation; open-weight self-hosted backends. **This is the single closest paper. It owns "gateway hop, single translation, rule oracle". Read the full text before finalising scope — in particular whether ConvIR covers reasoning/thinking blocks and multi-turn sequences.**

**FailureAtlas** — section 2.1.

### 3.5 Conformance suites and vendor verifiers

- **K2 Vendor Verifier / Kimi Vendor Verifier** (Moonshot) — section 4.1. Black-box statistical conformance of a vendor deployment against the official API.
- **OpenAI gpt-oss compatibility test** — section 4.4.
- **Open Responses compliance suite** — https://www.openresponses.org/compliance . Launched by OpenAI 15 Jan 2026; schema-validates responses for ~10 scenarios (basic, streaming, tool calling, multi-turn history, ...). [S] Checks API *shape*, not whether the server's rendering/parsing preserved meaning.
- **MCP conformance framework** — https://github.com/modelcontextprotocol/conformance ; used for SDK tiering (SEP-1730). [S] Agent↔tool protocol only.
- **JSONSchemaBench** — Geng et al. (author list not re-verified), "JSONSchemaBench: A Rigorous Benchmark of Structured Outputs for Language Models" (v1 title "Generating Structured Outputs from Language Models: Benchmark and Studies"). arXiv 2501.10868. [S] 10K schemas; coverage/compliance of constrained-decoding frameworks (Guidance, Outlines, llama.cpp, XGrammar, OpenAI, Gemini). Tests the grammar engine, not tool-call syntax or the parser that reads the output.

### 3.6 Differential testing of "same model, different endpoint"

**Gao, Liang, Guestrin, "Model Equality Testing: Which Model Is This API Serving?"** ICLR 2025; arXiv 2410.20247. [S] Two-sample (MMD) test on output distributions; 11 of 31 Llama endpoints differed from reference weights.
**Cai et al., "Are You Getting What You Pay For? Auditing Model Substitution in LLM APIs."** arXiv 2504.04715. [S] Shows output-only tests are evadable; argues for TEEs.
- Do NOT cover: *why* an endpoint differs. They are text-distribution tests motivated by quantisation/substitution; tool calls, templates and parsers are not examined, and no layer is blamed.

### 3.7 Protocol / session-type verification of agent conversations

**Concordat** — Milad Sikaroudi. "Concordat: Typed Sessions for LLM Agents." arXiv 2610.37461 (27 Oct 2026). https://arxiv.org/abs/2610.37461 [V]
- Does: Python library modelling an agent as an object with a finite-state protocol (typestate/session types); only tools legal in the current state are offered; out-of-protocol calls are rejected before side effects; budgets split across handoffs; behavioural subtyping check. Evaluated on tau-bench airline.
- Does NOT cover: the wire-level message history. Its protocol is over *business actions* (confirm before cancel), not over the validity of role sequences, tool-call/tool-result pairing, ID formats, or reasoning blocks as seen by a backend.

Related, seen by title/snippet only [S]: "Provable Coordination for LLM Agents via Message Sequence Charts" (arXiv 2604.17612); "Policy-Invisible Violations in LLM-Based Agents" (arXiv 2604.12177). Both are about agent-level coordination/policy.

**History validity in practice (no formal work found)** — LiteLLM documents "message sanitization" (drops orphaned tool results, synthesises missing ones) https://docs.litellm.ai/docs/completion/message_sanitization ; pydantic-ai has `repair_messages` with open bugs around duplicated tool-call IDs. [S] These are ad hoc repairs, each encoding its own guess at the invariants. I found **no specification or checker** for cross-provider history invariants.

### 3.8 Agent testing, fault injection, record-replay

- **ToolFuzz** — Milev, Balunović, Baader, Vechev. "ToolFuzz – Automated Agent Tool Testing." arXiv 2503.04479. [S] Fuzzes *tool documentation* (under/over-specification) for LangChain tools. Agent↔tool edge.
- **AgentCheck** — Mazumder, Lia. arXiv 2607.11098. https://arxiv.org/abs/2607.11098 [V] Record tool responses over MCP, replay with one of 12 injected faults. Faults are in tool responses, not in the model channel.
- **AgentChaosBench** — Zhang et al., "When Agentic Executions Fail: Detecting and Localizing Runtime Faults from Telemetry." arXiv 2608.14680. https://arxiv.org/abs/2608.14680 [V] Ten injected operational faults at tool/model/guardrail/inter-agent boundaries over A2A+MCP; 275 traces for diagnosis benchmarks. Faults are coarse operational ones (slow, unavailable, corrupted, misrouted), not semantic interface bugs; goal is diagnosis from telemetry.
- **Chronicle** — Chawla, Koul. "Chronicle: Cut-Point Replay for Regression Testing of LLM Agents." arXiv 2609.20625. https://arxiv.org/abs/2609.20625 [V] Records nondeterministic boundaries; replays a subset while running the rest live. Model boundary is stubbed; turns incidents into regression tests, finds no new bugs.
- **agrepl** — Mudasiru, "Deterministic Replay for AI Agent Systems." arXiv 2607.16200. [S] Proxy-based record/replay CLI.
- **AgentRR** — "Get Experience from Practice: LLM Agents with Record & Replay." arXiv 2505.17716. [S] Record/replay as an agent *execution paradigm*, not for testing.
- **Causal Agent Replay** — arXiv 2606.08275. [S] Counterfactual attribution over replay.
- **AGDebugger** — Epperson et al., "Interactive Debugging and Steering of Multi-Agent AI Systems." CHI 2025; arXiv 2503.02068. [S] Interactive message editing/reset for AutoGen.
- None of these replays or perturbs at the *serving-frontend* boundary (raw model tokens → parsed message), and none targets cross-backend differences.

MCP security scanners/fuzzers (VIPER-MCP arXiv 2605.21392; mcp-sec-audit arXiv 2603.21641; MCPSecBench arXiv 2508.13220; `ksek87/fuzzd`) [S] target taint-style vulnerabilities and malformed JSON-RPC in MCP servers. Orthogonal.

---

## 4. Industry evidence that the chain, not the weights, breaks agents

### 4.1 Moonshot: K2 Vendor Verifier and the vLLM debugging write-up

**K2 Vendor Verifier (K2VV)** — https://github.com/MoonshotAI/K2-Vendor-Verifier [V]
- 4,000 requests (half published); metrics: tool-call trigger similarity (F1 of `finish_reason == tool_calls` vs official API) and schema accuracy of tool-call payloads.
- Tables dated 2025-11-15. K2-0905: official 100% schema accuracy; vLLM 76.00%, SGLang 73.13%, Together 71.96%, Baseten 72.49%; several vendors 100%. K2-thinking: vLLM 87.22%, Together 84.63%, Chutes 83.05%.
- Stated causes: outdated engine versions; malformed tool-call IDs in history steering the model to emit IDs the parser rejects; no enforced schema.
- Limits: single-model-family, single-turn-request statistical comparison; detects deviation, does not localise it; no multi-turn stateful scenario.

**"Chasing 100% Accuracy: A Deep Dive into Debugging Kimi K2's Tool-Calling on vLLM"** — Linian Wang, vLLM blog, 28 Oct 2025. https://vllm.ai/blog/2025-10-28-kimi-k2-accuracy [V]
- Initial run on vLLM 0.11.0: 218 successfully parsed tool calls out of 1,200+ expected. Three root causes, each a *cross-layer* mismatch:
  1. `add_generation_prompt` was accepted by the template only via `**kwargs`, and vLLM passes only declared arguments, so the flag was dropped (server ↔ template).
  2. vLLM turned `content: ''` in historical tool-call messages into a list; the template expected a string and rendered the list literally (server message normalisation ↔ template).
  3. The parser split tool-call IDs on `.`; the model, influenced by malformed historical IDs, emitted `search:2`, raising `IndexError` and discarding the call (history ↔ model ↔ parser). Moonshot's own API normalises historical IDs.
- After fixes: 1,007/1,325 valid (76.00%).
- This is the best single case study for our thesis: three bugs, none in the weights, none visible to any one layer's unit tests, one of them requiring multi-turn history to trigger.

**Kimi Vendor Verifier (KVV)** — https://www.kimi.com/en/blog/kimi-vendor-verifier (released with Kimi K2.6, 2026) [V]. Six stages: API-parameter pre-verification, OCRBench, MMMU Pro, AIME2025 (long-output stress to expose KV-cache bugs and quantisation), K2VV ToolCall, SWE-Bench. Names decoding-parameter misuse as the cause of many anomalies. Still a black-box benchmark battery.

### 4.2 OpenRouter: provider variance and Exacto

"Provider Variance: Introducing Exacto" — https://openrouter.ai/blog/provider-variance-introducing-exacto (Oct 2025) [S]. OpenRouter began collecting tool-calling/structured-output telemetry in Aug 2025 and introduced `:exacto` endpoints routing only to providers with better measured tool-call success (launch models Kimi K2, Qwen3 Coder; later GLM-4.6, gpt-oss-120b). Later "Auto Exacto" made this default for tool-calling requests; OpenRouter reports tool-call error rates on tau2-bench dropping from 3.9% to 1.4%. This is routing around the problem using production telemetry, with no diagnosis of causes. Figures are from secondary listings; re-check.

### 4.3 Anthropic postmortems

**"A postmortem of three recent issues"** — 17 Sep 2025. https://www.anthropic.com/engineering/a-postmortem-of-three-recent-issues [S, primary URL confirmed]. Three infrastructure bugs degraded Claude quality between Aug and Sep 2025: (1) requests misrouted to servers configured for the 1M-context variant, with sticky routing; (2) a TPU misconfiguration corrupting token generation (stray Thai/Chinese characters); (3) an XLA:TPU approximate top-k miscompilation dropping the most probable token. These are backend/routing bugs — strong evidence that serving infrastructure silently changes model behaviour, but not template/parser bugs.

**"An update on recent Claude Code quality reports"** — 23 Apr 2026. https://www.anthropic.com/engineering/april-23-postmortem [V]. Three harness-layer changes, API unaffected. The second is directly on-topic: an optimisation meant to clear old reasoning once in sessions idle for over an hour instead **cleared thinking history on every subsequent turn** (shipped 26 Mar, fixed 10 Apr 2026). Effects: forgetful, repetitive behaviour, odd tool choices, plus cache misses. Anthropic describes it as sitting at the intersection of Claude Code's context management, the API's thinking-clear feature and extended thinking. A first-party, closed-stack instance of a multi-turn history-invariant violation.

### 4.4 OpenAI harmony / gpt-oss

- "Verifying gpt-oss implementations" — OpenAI Cookbook, 29 Aug 2025. https://developers.openai.com/cookbook/articles/gpt-oss/verifying-implementations [S]. States that gpt-oss is hard to serve correctly because of the harmony format and the handling of chain-of-thought between tool calls; recommends a `reasoning` field; ships a compatibility test script for tool calling and API shapes (with a streaming mode) and suggests reproducing published evals as a correctness check.
- Artificial Analysis gpt-oss-120b provider comparison, summarised by Simon Willison, "Open weight LLMs exhibit inconsistent performance across providers," 15 Aug 2025. https://simonwillison.net/2025/Aug/15/inconsistent-performance/ [V]. AIME 2025, 32 runs per provider: 93.3% for most; Groq 86.7%, Amazon 83.3%, Azure 80.0%, CompactifAI 36.7%. Azure's gap was traced to old vLLM commits ignoring `reasoning_effort`. Willison explicitly calls for a conformance suite and notes tool calling is especially fragile.
- **Caveat for the user's question:** I did not find Artificial Analysis publishing *tool-call accuracy* across providers of the same weights. Their cross-provider evidence that I could verify is on AIME / GPQA / IFBench. Cross-provider tool-call numbers come from Moonshot (K2VV) and OpenRouter (Exacto telemetry).

### 4.5 Other measured evidence

- **Epoch AI, "Why benchmarking is hard"** — https://epoch.ai/gradient-updates/why-benchmarking-is-hard [S]. Reports API-provider bugs and instabilities as the biggest source of evaluation error; GLM-4.6 on GPQA Diamond across 15 providers ranges from ~80% to below 40% (per secondary coverage); cites MiniMax's 23-point tau-bench gap between its own API and standard Chat Completions.
- **MiniMax, "Why is interleaved thinking important for M2?"** — 3 Nov 2025. https://www.minimax.io/news/why-is-interleaved-thinking-important-for-m2 [V]. The OpenAI-compatible Chat Completions convention gives clients no standard way to pass reasoning back, so prior-turn thinking is lost. With vs without preserved thinking: Tau² 87 vs 64, BrowseComp 44.0 vs 31.4, GAIA 75.7 vs 67.9, SWE-Bench Verified 69.4 vs 67.2. MiniMax worked with OpenRouter, Ollama, Vercel, Cline and others on support. Direct quantitative evidence that a chain-level omission (client/gateway dropping a field) costs tens of points.
- **aider, "Details matter with open source models"** — 21 Nov 2024. https://aider.chat/2024/11/21/quantization.html [V]. Same Qwen2.5-Coder-32B scores 72.2% to 61.7% across quantisations and providers; Ollama's default 2k context silently truncates (71.4% → 51.9%).

### 4.6 Upstream issues documenting template ↔ parser ↔ history mismatches

- **vLLM #66300** (7 Nov 2026): `llama3.2_pythonic` and `toolace` templates render string arguments of replayed tool calls unquoted (`city=Paris`); the pythonic parser (`ast.parse`) then rejects them and returns the call as plain content. https://github.com/vllm-project/vllm/issues/66300 [V]. Companion #66302 for `llama4_pythonic` (quotes every argument, losing types). [S] A template and its paired parser disagreeing about the same syntax.
- **vLLM #39611**: GLM tool results ignored via `/v1/chat/completions` with the `glm47` parser but correct via `/v1/completions`; traced to extra tokens from template rendering. [S]
- **llama.cpp #30357** (11 Oct 2026): parser strips/keeps whitespace around `<think>` / `<tool_call>` in ways Qwen3.5+-style templates cannot reproduce, so re-rendered history no longer matches cached tokens and the server re-processes the full prompt. https://github.com/ggml-org/llama.cpp/issues/30357 [V]. A round-trip violation whose symptom is performance, linking correctness to the KV-cache literature in section 1.
- **huggingface/transformers #45419** — section 3.3.
- Community "fixed chat template" repositories for Qwen and others on Hugging Face, and reports of GGUFs embedding stale templates, are widespread but anecdotal. [S]

---

## 5. Gaps

Each gap states what exists nearby and my confidence that **nobody has done it** (high / medium / low), as far as I could verify through 2026-11-22. Confidence is about absence of prior work, which is inherently weaker than presence; the area is moving monthly.

**G1. Cross-layer, multi-turn testing of the whole chain as one system under test.** — *Confidence: medium-high.*
Every existing tool tests one hop in isolation: gateway translation (isloss), vLLM parsers (parser-conformance), one gateway's render/parse (bellwether), engine concurrency (GRIEF), tool responses (AgentCheck). The Kimi/vLLM case shows real bugs need three layers plus history to manifest. I found no work that drives a real agent runtime through SDK → gateway → serving frontend over many turns with a correctness oracle.

**G2. Treating the model as an adversarial / stochastic input source to the parser stack.** — *Confidence: medium.*
Chen et al. characterise agent-reactive bugs but only at the harness and only from issue reports. parser-conformance mutates existing test seeds (truncation, affixes, chunking) for vLLM. Nobody generates *plausible near-miss model outputs* (wrong-but-likely tool syntax, interleaved reasoning and calls, hallucinated IDs or tool names, special tokens inside arguments) and pushes them through parser → gateway → SDK → harness, nor does anyone do so across engines. Partial overlap with parser-conformance must be acknowledged.

**G3. Template ↔ parser inverse consistency as a checked property** (`parse(render(m)) = m`, `render(parse(x)) = x`, byte/token-stable re-rendering). — *Confidence: medium that there is no paper or general tool; low that it is unknown.*
The property is stated and tested by practitioners (bellwether round trip; gufo PR #508; llama.cpp #30357; vLLM #66300) and Wang & Sang show the pair is coupled. What is missing is a systematic, automated, cross-model and cross-engine study or tool. Claim "first systematic", not "first to notice".

**G4. History-invariant checking across heterogeneous backends over many turns.** — *Confidence: medium.*
Invariants such as tool-call/result pairing, ID format constraints (Kimi's `functions.name:idx`), `content` null/""/absent equivalence, `arguments` dict vs string, role alternation, reasoning-block placement are enforced differently per backend and repaired ad hoc (LiteLLM sanitisation, pydantic-ai `repair_messages`). HF #45419 shows the template input contract is officially undefined. isloss checks information preservation of one translation. I found no specification of these invariants and no stateful checker that follows a conversation across backend switches or sub-agents.

**G5. Delegation / sub-agent-specific chain failures.** — *Confidence: medium-high.*
Delegation is studied behaviourally (MAST, Lost in Delegation, memory inconsistency): what the LLM writes in the brief and what gets lost semantically. Nobody studies protocol-level effects of delegation: forked or truncated histories fed to a different template, nested or colliding tool-call IDs, reasoning blocks crossing agent boundaries, per-sub-agent model/backend switches through a gateway, budget propagation. One anecdotal forked-sub-agent case appears in Chen et al.

**G6. An empirical bug study specifically of the serving *frontend* across engines** (templates, tool/reasoning parsers, streaming, OpenAI-compat layer in vLLM, llama.cpp, SGLang, TGI, Ollama). — *Confidence: medium.*
Liu et al. cover inference engines broadly and may contain these bugs under other labels; FailureAtlas has five gateway entries. No frontend-focused taxonomy found. Requires reading Liu et al.'s taxonomy to be sure.

**G7. End-to-end stream vs non-stream equivalence across layers.** — *Confidence: low-medium.*
Per-parser parity is now tested (parser-conformance; TensorRT-LLM and mlx-vlm PRs) and isloss reports 36.4% of translated streams breaking an OpenAI SDK. The composition (engine deltas → gateway re-chunking → SDK accumulation → harness) is untested, but several pieces exist, so novelty here is incremental.

**G8. Layer attribution: automatically deciding which layer broke** (weights vs template vs parser vs gateway vs SDK vs harness). — *Confidence: medium.*
Ekka localises engine-internal silent errors against a reference; "Model or Harness?" taxonomies are two- to four-way and judge-based; vendor verifiers detect but do not localise; Wang & Sang call for layer-wise observability without building it.

**G9. Reasoning-channel preservation as an end-to-end correctness property.** — *Confidence: medium.*
Strong industry evidence (MiniMax numbers; Anthropic April 2026 bug). parser-conformance checks reasoning extraction inside vLLM. Whether isloss's IR models thinking blocks is unverified. No multi-turn, cross-layer check that reasoning emitted at turn *t* is what the model sees at turn *t+1*.

**G10. Systematic testing of serving-feature interactions** (constrained decoding × tool calling × reasoning × prefix caching × `chat_template_kwargs`). — *Confidence: medium.*
One pair is documented (Constraint Tax); llama.cpp #30357 shows template non-invertibility × prefix cache; Azure/vLLM shows a dropped `reasoning_effort`. No combinatorial or guided exploration.

**G11. A systems-venue treatment of interface correctness.** — *Confidence: medium.*
All adjacent work is in SE venues (ASE, ISSRE, TOSEM), NLP workshops, ICML, or arXiv. Systems venues have performance papers (section 1.1) and engine-internal correctness (Ekka, GRIEF, LLM-42). I could not enumerate the full OSDI 2026 / SOSP 2026 programs, so this is not certain.

### Things that are NOT gaps (do not claim)

- That serving stacks change measured tool-use ability (Wang & Sang; Tang & Zheng; K2VV; Exacto; Epoch).
- That gateways silently lose conversation information (isloss; FailureAtlas).
- That backend choice changes outputs with fixed weights (Pape et al.; Masoudian et al.; Gao et al.).
- That the model-integration layer of agent frameworks is bug-prone and under-tested (Zhang, Zhang, Tan; Zhu et al.).
- That some bugs need a specific model output to trigger (Chen et al.).
- Stream vs non-stream parity for a single parser.
- Fuzzing vLLM/SGLang for concurrency/KV-cache bugs (GRIEF).

---

## 6. Positioning notes

- **Must-read in full before writing the intro:** isloss (2611.15543), Wang & Sang (2609.03966), Chen et al. (2607.15684), Liu et al. (2506.09713), Ekka (2606.04594), GRIEF (2605.11202); plus the READMEs and issue trackers of parser-conformance and bellwether.
- **Timing risk:** five of the nine closest items appeared between July and November 2026, two of them (isloss, Lost in Delegation) within the last two weeks. Re-run this search before submission.
- **Likely reviewer question:** "Isn't this isloss + parser-conformance glued together?" The answer has to be bugs that neither can find in principle: ones that need (a) multi-turn state, (b) a template/parser pair, or (c) composition across two or more layers. The Kimi-on-vLLM case (section 4.1) is the model example, and vLLM #66300 / llama.cpp #30357 are ready-made instances.
- **Unpublished artifacts** (parser-conformance, bellwether, llm-output-fuzz) do not block novelty but should be cited and, ideally, used as baselines.

## 7. Not verified or deliberately left out

- **Artificial Analysis tool-call accuracy across providers** — searched, not found; only AIME/GPQA/IFBench cross-provider results verified.
- **Complete OSDI 2026 / SOSP 2026 / EuroSys 2026 programs** — not enumerated; LLM-42's SOSP 2026 status rests on a Microsoft Research listing; Murakkab's OSDI 2026 status rests on a USENIX file path in search results.
- **"A Comprehensive Study of Bugs in Modern Distributed Deep Learning Systems"** (arXiv 2512.20345) — title seen only; framework list not checked.
- **"Beyond Benchmarks: Can Small Open-Weight Models Get Real Coding Work Done?"** (arXiv 2610.34241) and **"A Policy-Driven Runtime Layer for Agentic LLM Serving"** (arXiv 2605.27744), **"Stateful Inference for Low-Latency Multi-Agent Tool Calling"** (arXiv 2605.26289) — surfaced by search, not opened.
- **Winston & Just-style taxonomy of tool-augmented-LLM failures, TRAIL, AIOS, Tokencake, Nalar, Circinus, Halo** — I recall these names but did not confirm them in this session; omitted rather than risk a wrong citation.
- **CVE-2025-62426** — searched, no result; omitted.
- Exact numbers attributed to OpenRouter (Exacto) and Epoch AI come from secondary listings.
- Author lists given as "et al." or flagged "not re-verified" should be completed from the PDFs.
