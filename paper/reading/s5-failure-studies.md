# S5 阅读笔记：经典 empirical failure / bug study 论文

读者：S5。切片：系统领域经典、有影响力的 failure / bug study（排除 OSDI 2020-2025、SOSP 2019-2025、NSDI 2022-2026、ATC/EuroSys/FAST/ASPLOS 2022-2025）。
关注点：study 如何设计与汇报（数据源、抽样、分类维度、inter-rater 流程、finding 的编号与措辞、finding -> implication、threats to validity）。 抽取文本不含字体信息，笔记中关于版式的描述只限于文本可见的结构（编号、标题、表格）。
所有笔记均基于 `/bulk/agent-serving/papers/txt/` 下抽取的全文（参考文献部分未读）。页数占比为按抽取文本页边界的估算。

---

### Simple Testing Can Prevent Most Critical Failures: An Analysis of Production Failures in Distributed Data-Intensive Systems
- cite: Yuan et al., OSDI 2014, https://www.usenix.org/system/files/conference/osdi14/osdi14-paper-yuan.pdf （读的是已抽取的 `test-osdi14-yuan.txt`）
- depth: full
- type: study+tool
- claim: 生产级分布式系统仍会 catastrophic 地失败；对 198 个随机抽样的用户报告 failure 的分析表明，绝大多数 catastrophic failure 源于对已显式抛出的 non-fatal error 的错误处理，其中很大一部分用简单测试/简单静态规则就能提前发现。
- study:
  - 数据源：Cassandra、HBase、HDFS、MapReduce、Redis 的 issue tracker。先按规则过滤（priority 为 Blocker/Critical/Major；2010 年之后；用 "reporter 与 assignee 相同" 的启发式排除测试中发现的问题；开发者标记的 duplicate 剔除），得到 17,216 个候选，再**随机抽样** 198 个（每系统约 40 个），其中 48 个为 catastrophic。Table 1 同时给出总体数、抽样数、catastrophic 数。
  - 分析深度：逐个读 report、讨论、日志、源码、patch；**手工复现了 73 个**。
  - 分类维度：symptom（6 类）、触发所需 input event 数量与类型、事件顺序是否重要、所需节点数、deterministic 与否及 non-determinism 来源、日志是否记录 error/触发事件、能否用 unit test 复现；对 catastrophic 子集再按 error handling 错误类型做树状分解（Figure 5：92% -> 35% trivial / 23% easily detectable / 34% complex）。
  - Finding 编号与措辞：全文 12 个编号 finding，以 "Finding N" 起头，一句话、必带百分比、括号指向对应表图，例如 "Finding 3 Almost all (98%) of the failures are guaranteed to manifest on no more than 3 nodes. 84% will manifest on no more than 2 nodes. (See Table 5.)"。Introduction 里把最重要的两条 finding 单独成段提前给出。
  - Threats：§2 标题直接叫 "Methodology and Limitations"，列 4 条编号偏差来源并逐条给出缓解：(1) 系统代表性（强调多样性：存储/分析、Java/C、master-slave/P2P）；(2) failure 代表性（只看 issue tracker，所以 "we do not draw any conclusions on the distribution of faults"）；(3) 样本量（"the Central Limit Theorem predicts a 6.9% margin of error at the 95% confidence level for our 198 random samples"）；(4) observer error（"all inspectors used the same detailed written classification methodology, and all failures were separately investigated by two inspectors before consensus was reached"）。
- study->design: finding 后紧跟一小段 "This suggests/implies ..." 的测试含义，没有单独的 "Implication" 标签。例："Finding 3 implies that it is not necessary to have a large cluster to test for and reproduce failures."；工具的来由是一句话的桥接："To measure the applicability of the simple rules we extracted from the bugs that have lead to catastrophic failures, we implemented Aspirator, a simple static checker."。Finding 11 的三个 trivial pattern 直接一一对应 Aspirator 的三条规则。同时提出一个方向性论点（"bottom-up" 而非 "top-down" 的 error-handling 测试）。
- design: 工具极简（3 条规则 + 2 个降误报启发式），没有 challenge 列表、没有 overview figure、没有形式化；大量 failure 时序图（Figure 1/2/7-11）充当 running example。工具被明确定位为 "proof-of-concept"，用来度量 finding 的可用性而非独立贡献。
- eval: 无显式 RQ。两步：(a) 回溯——"If Aspirator had been used and the captured bugs fixed, 33% of the Cassandra, HBase, HDFS, and MapReduce's catastrophic failures we studied could have been prevented"；(b) 前瞻——在 9 个系统的最新稳定版上运行（Table 9 逐系统列出 handler block 数、bug、bad practice、false positive，并按三条规则细分）。结果：121 个 new bug + 379 个 bad practice + 115 个 false positive（"19% of the warnings ... are false positives"）；上报 171 个，143 个 confirmed or fixed（73 fixed、70 confirmed 未修），17 个 rejected（被拒的回填为 false positive）。bug 有效性：作者只有在 "could definitively conclude" 会导致 failure 时才算 bug，其余保守归为 bad practice。开销：每个系统 15 秒内、内存 <1.2GB。没有 baseline 对比，只强调这些系统已在跑 FindBugs。§5.3 "Experience" 引用开发者正反两面的原话，并讨论开发者为何忽视 error handling。
- limits: study 的局限放在 §2 开头（方法之后立即给出）；工具的局限在 §5.1 末尾以 "Limitations:" 段落给出（仅 Java、不能估计 warning 的 criticality、无 inter-procedural 分析）。§4.3 "Discussion" 主动回应一个可能的质疑（"it could be argued that most of the code is reachable from error handling blocks..."）。
- structure: 1 Intro (~1.5p) / 2 Methodology and Limitations (~1.3p) / 3 General Findings (~4p) / 4 Catastrophic Failures (~3p) / 5 Aspirator (~3p) / 6 Related (~1p) / 7 Conclusions (~0.5p)。study 占全文约 60%，tool 约 20%。
- borrow: (1) 标题和 intro 直接把最反直觉的一条 finding 做成口号，并在 intro 用单独段落给出两条带百分比的核心 finding；(2) 工具用 "回溯覆盖率（能防住 study 中 X% 的 failure）+ 前瞻新 bug 数（细分 confirmed/fixed/rejected）" 两段式评估，把 tool 与 study 闭环；另外 "两人独立标注后达成共识 + 置信区间" 的 threats 写法可直接照搬。

### What Bugs Live in the Cloud? A Study of 3000+ Issues in Cloud Systems
- cite: Gunawi et al., SoCC 2014, https://ucare.cs.uchicago.edu/pdf/socc14-cbs.pdf （经 web.archive.org 镜像下载：`https://web.archive.org/web/2020id_/https://ucare.cs.uchicago.edu/pdf/socc14-cbs.pdf`）
- depth: full
- type: study
- claim: 云系统为何不能 100% 可靠？通过对 6 个系统三年内 21,399 个 issue 的全量审阅和其中 3655 个 "vital" issue 的多维标注（CBSDB），给出云系统 bug 的全景，并指出 scalability / topology / data consistency / "killer bugs" 等云特有类别。
- study:
  - 数据源：6 个 Apache 系统（MapReduce、HDFS、HBase、Cassandra、ZooKeeper、Flume）的 JIRA，2011/1/1-2014/1/1 的**全部** 21,399 个 issue——不是抽样，而是全量过一遍，人工区分 "vital"（影响部署的真实问题，major 以上）和 "miscellaneous"（83%）。之所以手工加这一层是因为 "many miscellaneous issues are also marked as 'major' by the developers"。
  - 分类维度（Table 1，一张表列出全部 label 词表）：issue type、aspect（8 类）、bug scope（单机/多机/全集群）、hardware type、HW failure mode（stop/corrupt/limp）、software bug type（8 类）、implication（6 类），再加每个系统的 component label。**一个 issue 可以有多个 label**，共 25,309 个标注。
  - 汇报方式：不用 "Finding N" 编号；按分类维度逐节组织（§3 aspect、§4 killer bugs、§5 hardware、§6 software、§7 implications），每小节内用 a/b/c 子类 + 具体 bug 例子，每节末尾有一段以 "Summary:" 起头的小结 给出教训。intro §1.3 "Findings" 用 6 条带口号式标题的 bullet（"New bugs on the block"、"Killer bugs"、"Availability first, correctness second" …）。具体 issue 以脚注 ID（如 m2345，带超链接）成批引用，正文不被 bug 编号打断。
  - 图表：堆叠百分比条形图（每系统 + All，条顶标绝对数）和 root cause x implication 的 heat map（Figure 5）来展示 "每种 bug 类型几乎可导致每种后果"。
  - Threats：只有 §2 里一小段 "Threats to validity"——"each issue is reviewed in at least two passes. If an ambiguity arises when we tag an issue, we discuss the ambiguity until we reach a unified conclusion. Each issue cited in this paper has been discussed by 3–4 people."；没有 agreement 统计，也没有讨论外部效度。security aspect 以脚注坦承跳过（"we lack expertise in that area"）。
- study->design: 没有工具；每节 Summary 把观察转成对社区/工具的建议。措辞模式例："Summary: Scalability problems surface late in deployment ... More research is needed to unearth scalability problems prior to deployment."；跨维度的含义例："a tool that captures error-handling mistakes based on failed operations is an incomplete tool; error-handling bugs can cause all kinds of implications"。
- design: none（产物是数据库 CBSDB：标注文本文件 + mining 脚本 + 画图工具，公开）。
- eval: 无工具评估。§8 "Other Use Cases of CBSDB" 用 TTR / #responses 的 CDF、top-1%/10% 分布、top-10 problematic component、bug evolution 来演示数据集还能回答哪些问题，相当于为 artifact 的价值做论证。
- limits: 很弱；仅 §2 的一段 threats 和若干脚注式免责（如 "The correlation graphs ... are not shown due to space constraints"）。
- structure: 1 Intro 含 findings 预告 (~2p) / 2 Methodology (~1.5p) / 3 Issue Aspects (~2.5p) / 4 Killer Bugs (~1p) / 5 Hardware (~0.7p) / 6 Software（6 小类，~3p）/ 7 Implications (~0.3p) / 8 Other Use Cases (~0.8p) / 9 Related (~0.2p) / 10 Conclusion。
- borrow: (1) Table 1 式 "分类维度 -> label 词表" 总表 + 允许多标签 + root-cause x implication heat map，适合展示跨层链路 bug "同一类 root cause 导致多种症状"；(2) 给少数类别起有记忆点的名字（"killer bugs"、"limpware"），并在每节用 "Summary:" 收束成一句可引用的教训。

### TaxDC: A Taxonomy of Non-Deterministic Concurrency Bugs in Datacenter Distributed Systems
- cite: Leesatapornwongsa et al., ASPLOS 2016, https://ucare.cs.uchicago.edu/pdf/asplos16-TaxDC.pdf （经 web.archive.org 镜像下载）
- depth: full
- type: study
- claim: distributed concurrency (DC) bug 缺乏系统性理解；对 4 个系统的 104 个 DC bug 沿 triggering / errors & failures / fixing 三个阶段建立 taxonomy（TaxDC），发现多数 DC bug 由单个 untimely message 或 fault 触发、修复策略集中在少数几种，从而为检测、诊断、自动修复指出方向。
- study:
  - 数据源与抽样：不是从 30,000+ JIRA issue 里关键词搜（"issues pertaining to DC bugs do not always contain plain terms such as 'concurrency', 'race'"），而是**以自己前作 CBS 数据库的 concurrency 标签为起点**，过滤掉 LC bug -> 排除描述不清的 -> 从剩下的里 "randomly picked 104 samples"（19 Cassandra、30 HBase、36 MapReduce、19 ZooKeeper，2011-2014）。
  - 分类维度（Table 1 用 "问题 -> 取值" 的形式列出 taxonomy）：triggering（timing condition：order violation / atomicity violation / fault timing / reboot timing；input preconditions；triggering scope：消息/节点/协议/untimely event 数）、error symptom（local vs global，explicit vs silent）、failure symptom、fix strategy（fix timing vs fix handling，各细分）。共 2,083 个 label，另有 4,528 行手写的 bug 步骤重述。
  - 抽象记号：为跨系统统一举例，定义了一套符号（节点 A/B/C、消息 ab、并发 "/"、因果 "-"、crash "N*"、reboot "N!"、本地计算 "N+"），Figure 1 用 10 个小时序图画出全部 triggering pattern。
  - Finding 编号与措辞：6 条，"Finding #N:" 起头，每条必引用表/图中的数字，例如 "Finding #3: The timing conditions of most DC bugs only involve one to three messages, nodes, and protocols (>90% in Figure 3h-j). Most DC bugs are mostly triggered by only one untimely event (92% in Figure 3k)."。intro §1.2 "Summary of Findings" 先列 4 条 "intricacies"（坏消息）再列 4 条 "fresh and positive insights"（好消息），每条正面 finding 末尾接 "This finding motivates ..."。
  - 一张图汇总全部统计：Figure 3 用 17 条水平堆叠条（TC、IP-*、TS-*、ER-*、FAIL、FIX、WHR）给出全部维度的分布。
  - §6 "Root Causes" 用开发者的 "misbeliefs" 表述根因（"One hop is faster than two hop."、"Atomic blocks cannot be broken." …）。
  - 每一节以一句开发者在 JIRA 中的原话作为题记（如 "That is one monster of a race!" — m3274）。
  - Threats：§2.4 "Threats to Validity"——只收开发者确认的真 bug；重新枚举步骤；"each bug classification is reviewed by all authors in this paper"；明确不覆盖未修复和描述不清的 bug（"a sacrifice we had to make to maintain the accuracy of our results"）；提醒不要泛化统计并给出反例（order:atomicity 总体 2:1，但 ZooKeeper 是 1:2、MapReduce 是 6:1）；"Like all empirical studies, our findings have to be interpreted with our methodology in mind."。
- study->design: **finding 与 implication 分离**——§3-§7 只给 taxonomy 和统计，§8 "Lessons Learned" 按研究方向（model checker、specification、bug detection、testing、diagnosis、prevention/fixing、verification）逐条回指 finding 编号。措辞模式："Finding #1 implies that detecting DC bugs, particularly message-timing DC bugs, should focus on two key tasks: (1) obtaining timing specifications ...; and (2) detecting violations to these specifications ..."；"Finding #3 implies that pairwise testing ... will work much more effectively than all combination testing"。§8.9 专门对比 LC bug vs DC bug（与 Lu ASPLOS'08 对照）。
- design: none（产物是 TaxDC 数据库，定位为 "the first large-scale DC-bug benchmark"）。
- eval: 无工具评估。§7 "Other Statistics" 给复杂度度量的四分位数（步骤数 7/9/11、patch LOC 44/172/776、TTR 4/14/48 天、评论数 12/18/33）以及 "where found"（46% deployment、10% failed unit test、44% undefined）。
- limits: §2.4（见上）；§8.9 承认样本偏差（"more complicated bugs may be more difficult to fix, and hence less likely to be included in empirical studies"）；无单独 related work 节（"we discuss them throughout the paper"）。
- structure: 1 Intro 含 findings 摘要 (~2p) / 2 Methodology 含定义、taxonomy、threats、术语 (~2p) / 3 Trigger (~3p) / 4 Errors and Failures (~1p) / 5 Fixes (~1.3p) / 6 Root Causes (~0.5p) / 7 Other Statistics (~0.3p) / 8 Lessons Learned (~2.5p) / 9 Conclude。
- borrow: (1) 按 bug 生命周期（trigger -> first error -> failure -> fix）组织分类维度，并用一套跨系统的抽象符号 + 一张 pattern 小图矩阵（Figure 1）把所有 triggering pattern 画出来，非常适合我们的"跨层链路"bug；(2) "Lessons Learned" 一节按下游技术方向组织、逐条回指 "Finding #N implies ..."，使每条 finding 都有去处；开发者原话作题记成本低、可信度高。

### An Analysis of Network-Partitioning Failures in Cloud Systems
- cite: Alquraan et al., OSDI 2018, https://www.usenix.org/system/files/osdi18-alquraan.pdf
- depth: full
- type: study+tool
- claim: network partition 的容错虽被认为是"已解决问题"，但对 25 个系统 136 个 failure 的分析显示它仍导致大量 silent catastrophic failure，且极易触发（单节点隔离、少量常见事件、确定性）；其中 29% 由此前未被研究的 partial network partition 造成；据此构建了注入三类 partition 的测试框架 NEAT，发现 32 个 failure。
- study:
  - 数据源（三路合并，论文明确交代）：136 = 88 个 issue tracker ticket + 16 篇 Jepsen 报告 + **32 个由自己工具 NEAT 发现的 failure**（即 study 数据集包含自己工具的产出；Table 1 用高亮行标出）。
  - 88 个 ticket 的选取流程（5 步，全部写明）：关键词搜索（"network partition," "network failure," "switch failure," "isolation," "split-brain," "correlated failures"）-> 2011 年之后 -> 排除 Minor/Trivial -> 人工确认确属 partition failure 并排除开发过程中的讨论 -> **排除也能由 node crash 触发的 failure**（只保留 "solely triggered by a network partitioning fault"）。不是随机抽样，是过滤后的全集。
  - 计数单位有脚注定义："We differentiate failures by their manifestation sequence of events"（同一 ticket 可算两个 failure，多 ticket 同一 failure 只算一次）。
  - 手工复现 24 个（13 个 ticket + 11 个 Jepsen）。
  - 分类维度：impact（catastrophic 的定义先给出，再列 8 种）、是否 silent、是否持久损害、受影响的 system mechanism（leader election / configuration change / data consolidation / request routing …）、所需 client access（无/单侧/双侧）、partition 类型（complete/partial/simplex）、事件数与事件类型、顺序特征、隔离对象、timing constraint（deterministic/known/unknown/nondeterministic）、resolution（design vs implementation flaw + 平均修复时间）、复现所需节点数。
  - Finding 编号与措辞：13 条，以 "Finding N." 起头、一句话带百分比并指向表，如 "Finding 9. The majority (88%) of the failures manifest by isolating a single node, with 45% of the failures manifest by isolating any replica."。§4 "General Findings"（impact、mechanism、fault 分析）与 §5 "Failure Complexity"（面向可测试性）分开。intro 用小标题预告四组结果（Failure impact / Ease of manifestation / Partial Network Partitions / Testability）。
  - 与前人研究直接对比数字：与 Yuan OSDI'14 比 catastrophic 比例（80% vs 24%）和 nondeterministic 比例（7% vs 26%），并用脚注说明两者定义不完全可比（"our definition of catastrophic failure is more conservative"）。
  - Threats：§3 "Methodology and Limitations"，三条编号偏差（系统代表性 / sampling bias / observer error），结构几乎照搬 Yuan OSDI'14；observer error："all failures were independently reviewed by two team members and discussed in a group meeting before agreement was reached, and all team members used the same detailed classification methodology"；并声明 "All presented findings should be interpreted with this sampling methodology in mind."
- study->design: 每条 finding 后的段落以 "This finding debunks/indicates/implies/invalidates ..." 收尾。例："Finding 5. The majority (64%) of the failures either do not require any client access or require client access to only one side of the network partition (Table 5). This finding debunks a common presumption that network partitioning mainly leads to data conflicts ..."。intro 把 finding 包装成 "Our findings debunk two common presumptions"。通向工具的桥接是对现有测试实践的观察："we found that developers lack the proper tools to test these failures. In most cases, developers used mocking ... Our findings motivated us to build ... (NEAT)"。Finding 12/13（3-5 节点即可复现、93% 可通过带 fault injection 的测试复现）直接论证 NEAT 的可行性。
- design: 工具较薄（1553 行 Java）：三个组件（server nodes / client nodes / test engine）+ 一张架构图（Figure 2）+ API 列表 + 两段完整测试代码（Listing 1/2）作为 running example；没有 challenge 列表、没有形式化。NEAT 不是自动化 bug finder，而是让开发者手写测试的框架（"On average, tests are implemented in 30 lines of Java code"）。
- eval: 无 RQ、无 baseline 实验（只在 §2.3 定性对比 Jepsen 和 mocking）。测 7 个系统并列出具体版本（Ceph v12.2.5、Ignite v2.4.0、Terracotta v4.3.4、DKron v0.9.8、ActiveMQ v5.15.3、Infinispan v9.2.1、MooseFS v3），"All systems were configured with the most reliable configuration"。结果："found and reported 32 failures"，其中 30 个 catastrophic；论文没有给出 confirmed/fixed 的分解，也没有 false positive 讨论。计数口径："a single design flaw or implementation bug ... may cause failures in different operations ... We count these as separate failures."。案例按 complete / partial partition 各举例说明。
- limits: §3 的 Limitations；§5.3 承认 resolution time 不准确并说明去除了离群值；NEAT 的局限基本靠 "preliminary testing tool"、future work（"automate testing through workload and network fault generators"）来表达。
- structure: 1 Intro (~2p) / 2 Background（partition 类型、CAP、现有测试方法，~1.5p）/ 3 Methodology and Limitations (~1.5p) / 4 General Findings (~3.5p) / 5 Failure Complexity (~2.5p) / 6 Discussion (~0.5p) / 7 NEAT (~2.5p) / 8 Related (~0.7p) / 9 Insights (~0.7p) / 10 Conclusion。study 约占 55%，tool 约 18%。
- borrow: (1) 把 finding 写成 "debunk a common presumption" 的形式（先点名大家的默认假设并给引用，再用数字推翻），以及一个专门小节放大一个此前无人研究的子类（partial partition，§4.4 用 4 个跨系统例子）；(2) "Failure Complexity / testability" 一节系统回答"测试空间虽大但哪些特征能剪枝"（84% 序列以 partition 开头、顺序特征、timing 紧跟 fault），这是从 study 过渡到 testing tool 设计最干净的写法。注意反面教材：把自己工具找到的 bug 混入 study 样本、且不报告 confirmed 数，容易被审稿人质疑。

### Learning from Mistakes — A Comprehensive Study on Real World Concurrency Bug Characteristics
- cite: Lu et al., ASPLOS 2008, https://www.cs.columbia.edu/~junfeng/09fa-e6998/papers/concurrency-bugs.pdf （课程镜像上的论文原文 PDF）
- depth: full
- type: study
- claim: concurrency bug 的检测、测试、语言设计都缺少对真实 bug 特征的了解；对 4 个大型开源应用的 105 个随机选取的 concurrency bug 从 pattern / manifestation / fix 三个维度研究，得到如"三分之一是 order violation"、"96% 只涉及两个线程"、"73% 不是靠加锁修复"等结论并逐条给出含义。
- study:
  - 数据源与抽样（三级漏斗）：MySQL、Apache、Mozilla、OpenOffice 的 bug 数据库（共 50 多万 report）-> 用一组关键词（'race(s)', 'deadlock(s)', 'synchronization(s)', 'concurrency', 'lock(s)', 'mutex(es)', 'atomic', 'compete(s)' 及其变体）得到数千条 -> "randomly pick about five hundred bug reports with clear and detailed root cause descriptions, source codes, and bug fix information" -> 人工确认，剩 105 个（74 non-deadlock + 31 deadlock，两类分开研究）。
  - 分类维度：Table 2 是一张 "Dimension / Category / Description / Abbr." 的定义表，把 bug pattern（Atomicity / Order / Other）、manifestation（涉及的线程数、变量数、access 数；"manifestation condition" 被精确定义为 "A specific execution order among a smallest set (S) of memory accesses. As long as that order is enforced, no matter how, the bug is guaranteed to manifest."）、fix strategy（non-deadlock 5 类、deadlock 4 类）、TM 的 concern（3 类）全部事先定义。并说明分类原则："The bug pattern category is determined by the root cause ... regardless of possible bug fix strategies"，解释为何不把 data race 当作 pattern。
  - Finding 编号与措辞：13 条（8 拆成 8.1/8.2），正文中 "Finding (N): ... Implications: ..." 成对出现，finding 带 "X out of Y" 的原始计数（不是只给百分比），例如 "Finding (3): The manifestation of most (101 out of 105) examined concurrency bugs involves no more than two threads. Implications: Concurrent program testing can pairwise test program threads, which reduces testing complexity without losing bug exposing capability much."
  - **Table 1 是全文招牌**：intro 末尾的一整页两栏表，左栏 "Findings"、右栏 "Implications"，按 Bug Patterns / Manifestation / Fix Strategies / Bug Avoidance 分组，每条注明所在小节。
  - 每个 finding 后先解释原因（"The Finding (1) can be explained by the fact that programmers ..."），再配一个带代码的真实 bug 图（Figure 1-9，线程并排 + 箭头标出 buggy interleaving）。
  - 还研究了 buggy patch（Mozilla 57 个 bug 中 17 个至少有一个错误补丁，23 个 distinct buggy patch 的去向分类）和 "TM 能否避免这些 bug"（Can Help / might help with concerns / Little Help）——即用数据集去评估一个热门技术方向。
  - Threats：§2.3 "Threats to validity"，三方面：应用代表性（承认不代表 scientific app、OS、Java）、bug 代表性（只是已修复 bug；"characteristics of non-fixed or non-reported concurrency bugs might be different"）、检查方法（读了所有相关信息；作者熟悉这些应用）。没有双人标注/一致性描述。有一句自我限定："we do not emphasize any quantitative characteristic results"，以及用跨应用一致性作为有效性旁证（"most of these characteristics are consistent across all four examined applications"）。
- study->design: 论文没有工具，但 finding->implication 的配对是最严格的：每条 finding 都有一条 implication，面向三类受众（detection / testing / language design）。Intro 的写法是先为三个方向各列出 open questions，再说 study 如何回答，并用一串 "if ..., we need to ..." 预告 finding 与方向的对应（"if many real world concurrency bugs involve multiple shared variables, we need to extend concurrency bug detection techniques to address multi-variable concurrency bugs; ..."）。
- design: none。
- eval: none（无工具）。唯一类似评估的是 §5.3 对 TM 的适用性分析（Table 10：105 个中 41 can help、44 might help with concerns、20 little help）。
- limits: §2.3；intro 末尾提前声明 "we do not intend to draw any general conclusions about all concurrent applications"；§5.3 重申 "our analysis should be interpreted with our examined applications and evaluation methodology in mind"。
- structure: 1 Intro（Motivation 按三个研究方向 + Contributions + Table 1，~2.5p）/ 2 Methodology（bug sources、categories、threats，~1.5p）/ 3 Bug pattern study (~1.5p) / 4 Bug manifestation study (~2.5p) / 5 Bug fix study 含 TM 讨论 (~2.5p) / 6 Other characteristics (~0.3p) / 7 Related (~0.4p) / 8 Conclusions。
- borrow: (1) intro 末尾放一张 "Findings | Implications" 对照总表，并按分析维度分组、标注小节号——这是把 study 贡献一页说清的最有效版式；(2) 把核心分析对象（"manifestation condition"）先精确定义再计数，finding 用 "X out of Y" 原始计数；另可借鉴"用数据集评估某个热门方案能覆盖多少 bug"（这里是 TM；我们可以对应到 schema validation / constrained decoding 等）。

### Why Does the Cloud Stop Computing? Lessons from Hundreds of Service Outages
- cite: Gunawi et al., SoCC 2016, https://www.ece.iastate.edu/~mai/docs/papers/2016_SoCC_COS.pdf （作者之一主页上的镜像；原址 ucare.cs.uchicago.edu/pdf/socc16-cos.pdf 本机无法解析）
- depth: full
- type: study
- claim: 尽管冗余无处不在，云服务 outage 仍频发；通过 32 个流行服务 7 年间 597 次 unplanned outage 的公开新闻与 post-mortem（COS / COSDB），刻画可用性全景，并指出"隐藏的 SPOF"在于 failure recovery chain 的不完美（检测不全、failover 出错、备份同时失效）。
- study:
  - 数据源很特别：**headline news + 公开 post-mortem**，而非 issue tracker 或内部 ticket。检索协议写得可复现：对每个服务、2009/1-2015/12 的每个月，用搜索引擎查询 "serviceName outage month year"，"We then read the first 30 search hits"；得到 1247 个唯一链接、597 次 outage。每次 outage 读 1-12 个来源（平均 2 个），因为信息分散。
  - "outage" 的操作定义明确（影响全部或大量用户且被公开报道；排除 "non-essential" 操作失败如头像更新；计划内维护排除）。
  - 标注 schema（Table 2）：13 个 root cause tag + UNKNOWN、6 个 impact、8 个 fix procedure、downtime、planned/unplanned、scope；允许多标签（共 3249 个 tag）。标注原则："we do not speculate but rather only add tags based on concrete information"（如只说 "configuration problem" 就只打 CONFIG，不打 BUGS 或 HUMAN）；BUGS 只在报告明确提到时才打，因此声明 "there is a possibility that BUGS ratio is larger than 15%"。
  - 信息缺失如实报告：597 个中 355 个 root cause UNKNOWN；69% 有 downtime；只有 24% 给出 fix。百分比以"已知 root cause"为分母并在表注中说明。
  - 汇报方式：无编号 finding。§3 定量（年 outage 数、downtime、CDF，平均年与 worst year 两条线）；§4 "Where is the SPOF?" 是全文的主线论点（按 recovery chain 的三个环节 + prolonged downtime 组织）；§5 按 root cause 出现次数排序逐个讲，开头先给 "By count / By service / By year / By duration / By cross-relation" 五个视角；Table 4 给 root cause 两两共现次数。
  - 伦理/呈现处理：呈现数值时匿名化服务名（CH2、PA3 …），并有 "Disclaimers" 段（"our study is not meant to discredit any service"）。
  - Threats：单独一节 §7 "Pros and Cons of COS Methods"——Pros（新闻几乎无 false positive、有 downtime、多层描述）/ Cons（不完整、偏向流行服务、分类因信息缺失不全），并讨论了试过但放弃的其他数据源（status dashboard、downdetector、私有 ticket）。多处声明数字是 "minimum" 值。标注质量："each outage is reviewed multiple times by at least four authors of this paper"。
- study->design: 无工具。教训以 "lessons" 叙述而非 "Finding/Implication" 标签；脚注明确 "We humbly do not attempt to provide suggestions to address every outage problem ... we focus on summarizing the lessons"。典型措辞："This finding calls both the industry and academia to rethink about upgrade-related research."、"More research is needed to ensure that independent nodes do not follow the same 'crash path' given the same triggering condition."
- design: none（产物是 COSDB）。
- eval: none。Related Work 用 Table 5 做了一张与 20 多项前人 study 的定量对照表（服务数、节点数、数据集规模与类型、年限、分析类型），以此论证新颖性。
- limits: §7（见上）+ §2 Disclaimers + §3 开头的 "minimum values" 声明；§6 坦承 "Due to space constraints, we unfortunately do not provide qualitative discussions on impacts and fix procedures."
- structure: 1 Intro (~1.5p) / 2 Methodology (~1.5p) / 3 Availability (~1.5p) / 4 Where is the SPOF? (~1.3p) / 5 Root Causes（12 小节，~4.5p）/ 6 Impacts and Fix Procedures (~0.3p) / 7 Pros and Cons (~0.7p) / 8 Related Work 含对照表 (~1p) / 9 Conclusion。
- borrow: (1) "只按报告中的具体信息打标签，不推测；UNKNOWN 单列并说明分母" 的保守标注原则，以及把方法论的 Pros/Cons 和"试过但放弃的数据源"单独成节；(2) 用一个统摄性问题（"Where is the SPOF?"）把零散类别串成一条因果链（detection -> failover -> backup），并用 root-cause 共现表（Table 4）说明复杂 failure 是多原因叠加——对应我们"链路上多层共同导致"的叙事。

### Redundancy Does Not Imply Fault Tolerance: Analysis of Distributed Storage Reactions to Single Errors and Corruptions
- cite: Ganesan et al., FAST 2017, https://www.usenix.org/system/files/conference/fast17/fast17-ganesan.pdf
- depth: full
- type: study+tool（**实验式** study：不是读 bug report，而是用 fault injection 观察系统行为）
- claim: 人们普遍预期副本冗余能掩盖本地 file-system fault；通过对 8 个分布式存储系统逐块注入单个 corruption / read / write / space error 并观察行为，发现单个 fault 就能导致数据丢失、静默损坏、不可用，甚至把损坏传播到完好副本。
- study:
  - 研究问题在 intro 以两个直白的问句给出："How do modern distributed storage systems behave in the presence of local file-system faults? Do they use redundancy to recover from a single file-system fault?"
  - 数据来源是自己生成的实验观测：CORDS = errfs（FUSE 文件系统，注入 fault）+ errbench（每个系统两个 workload：读一个已有 item、插入/更新一个 item）+ 每系统的 behavior-inference 脚本。
  - **Fault model 先独立成节并论证其真实性**（§3.1）：只注入 "exactly a single fault to a single file-system block in a single node at a time"，理由是 "our fault model intends to give maximum recovery leeway for applications"；只注入应用层 on-disk 结构；Table 1 把每种 fault 映射到真实文件系统中的成因。§2 用前人的大规模磁盘研究数字论证 fault 确实会发生。
  - Oracle 是四条显式的 "expected behaviors"（Committed data should not be lost / Queries should not silently return corrupted data / Cluster should be available for reads and writes / Queries should not fail after retries），并论证其合理性（"a single fault in a single node of a distributed system should ideally not result in any undesirable behavior"）。
  - 分类维度：对每个（系统 x on-disk logical structure x fault 类型 x workload x 节点角色 L/F）记录 **local behavior**（7 类：No Detection/Recovery、Ignore Faulty Data、Internal Redundancy、Partial Crash、Log Error、Crash、Retry）与 **global effect**（8 类：Corruption、Data loss、Unavailable、Write/Read Unavailable、Query Failure、Reduced Redundancy、Correct）。
  - 汇报方式：Figure 1 是一整页的行为矩阵图（符号网格），正文先教读者如何读图（"Interpreting Figure 1"），然后 §4.1 每个系统一小节，固定格式 "系统简介 + Summary and Bugs:"；§4.2 "Observations across Systems" 给出 5 条编号 observation，标题就是论断本身（"#3: Redundancy is underutilized: A single fault can have disastrous cluster-wide effects."、"#4: Crash and corruption handling are entangled."）。没有百分比统计式的 finding，是定性的跨系统规律。
  - 配套表：Table 2（各系统的 data integrity 策略对照）、Table 3（小范围 fault 影响的数据范围）；Figure 2 用 5 个时序小图画出代表性 bug。
  - Threats：没有独立的 threats 节；在 §3.2 末尾一段承认 "our workload suite and model are not complete"（只有简单读写 workload；只注入 fault 子集），并转为 future work。
- study->design: 本文是"工具 -> study"而非"study -> 工具"。observation 到含义的转化在 §4.3 "File System Implications" 与 §4.4 "Discussion"：先回答 "why distributed storage systems are not tolerant of single file-system faults"（四点原因），再给设计建议，例如 "corruption recovery has to be decoupled from crash recovery to fix only the corrupted or inaccessible portions of data ... the outcome should be defined by design rather than left as an implementation detail."
- design: 工具描述很短（fault model + 三步 methodology：System Workloads / Fault Injection / Behavior Inference），无 challenge 列表、无架构图、无形式化；Redis 的一行结果被用作读图的 running example。
- eval: 没有 RQ / baseline / 开销数字。被测系统与版本全部列出（Redis v3.0.4、ZooKeeper v3.4.8、Cassandra v3.7、Kafka v0.9、RethinkDB v2.3.4、MongoDB v3.2.0、LogCabin v1.0、CockroachDB beta-20160714），配置为最高安全级别（"we enabled checksums, synchronous replication, and synchronous disk writes"），3 节点、副本数 3。bug 没有给总数表，表述为 "uncover numerous bugs"；有效性通过开发者反馈建立："We have contacted developers of seven systems and five of them have acknowledged the problems we found"，§4.4 末尾逐系统叙述开发者回应（RethinkDB 更新文档并计划加 checksum；ZooKeeper 的 write unavailability bug "was encountered by real-world users and has been fixed recently"；LogCabin 确认 entanglement）。
- limits: §3.2 末尾（见上）；§4.3 说明 bug 在哪些文件系统上才会出现（ext4/XFS 会，btrfs/ZFS 上 corruption 被转成 error，但反而更易 crash）——相当于界定结论的适用范围。
- structure: 1 Intro (~1.5p) / 2 Background and Motivation (~1.3p) / 3 Testing Distributed Systems：fault model + methodology (~2p) / 4 Results and Observations：4.1 逐系统 (~4p，含整页 Figure 1)、4.2 跨系统 observation (~2.5p)、4.3-4.4 (~1p) / 5 Related (~0.5p) / 6 Conclusions。
- borrow: (1) 标题即核心论断（"X Does Not Imply Y"），且先点名一个"widespread expectation"再用实验推翻；(2) "local behavior vs global effect" 的二层观测框架 + 一张全系统行为矩阵图 + 显式列出的 expected behaviors 作为 oracle——可直接类比为我们链路中"单层的本地反应 vs 端到端用户可见后果"；另外"把最强配置下仍然出错"写明能预先堵住"是配置问题"的质疑。

### An Empirical Study on Configuration Errors in Commercial and Open Source Systems
- cite: Yin et al., SOSP 2011, https://www.sigops.org/s/conferences/sosp/2011/current/2011-Cascais/printable/12-yin.pdf
- depth: full
- type: study
- claim: misconfiguration 是系统故障的主要原因之一但缺少真实世界特征研究；对 546 个真实 misconfiguration（309 个来自某商业存储系统 COMP-A，237 个来自 CentOS / MySQL / Apache / OpenLDAP）从类型、系统反应、成因、影响四方面刻画，指出相当比例是可被 checker 自动发现的 illegal parameter，且系统对 misconfiguration 的反馈很差。
- study:
  - 数据源：商业系统的 customer-issues database（只取近两年、已关闭的 case；支持工程师已标注 root cause 与 resolution）+ 开源系统的官方 user-support forum、mailing list、ServerFault.com。这类数据"usually have not been recorded rigorously"，论文把这点本身当作研究难点写进 intro。
  - 抽样漏斗用一张表（Table 2）给出三列：Total Cases / Sampled Cases / Used Cases。COMP-A 随机抽 1000 个标为 configuration-related 的 case，人工筛掉"只是客户提问"的，得 309；开源系统从候选集随机抽 472-720 个，人工确认后各得 55-62 个。并解释 yield ratio 为何低。
  - 工作量披露："approximately 21 person-months of effort"；难例通过邮件/电话联系对应工程师确认。
  - 分类维度：类型（parameter / compatibility / component；parameter 再分 legal vs illegal，illegal 再分 format（lexical / syntax）与 value（与其他参数不一致 / 与环境不一致））、涉及与需修改的参数个数、problem domain、错误位置（应用内 / FS / OS module / network / 其他应用 / 环境）、系统反应（pinpoint / indeterminate / quiet failure）、诊断时间、发生时机（first-time use vs used-to-work）及 used-to-work 的成因、影响（fully / partially unavailable / performance degradation）。
  - **统计呈现最严谨**：因为每个系统单独抽样，结果按系统分别报告而不合并，finding 用区间表达（"70.0%∼85.5%"），表中每个比例附 95% 置信度的抽样误差（如 "246 (79.6±2.4%)"）。
  - Finding 编号与措辞：14 组（1.1/1.2、2.1/2.2、3.1/3.2、4、5.1/5.2、6-14），常见成对结构——x.1 给主流、x.2 以 "However, a significant portion ..." 给被忽视的少数。许多 finding 把建议直接写在句内，如 "Finding 4: A significant portion (12.2%∼29.7%) of parameter mistakes are due to value-based inconsistency, calling for an inconsistency checker or a better configuration design that does not require users to worry about such error-prone consistency constraints."
  - Table 1（intro 中，占大半页）按小节分组列出全部 major findings，表注提醒 "Please take our methodology into consideration when you interpret and draw any conclusions."
  - 有一条相关性/准因果分析：error message 质量 vs 诊断时间（Table 10，以 explicit message 的中位诊断时间为 1x 归一化，出于保密）；并得出反直觉的 Finding 11（"Giving an irrelevant message may be worse than not giving message at all"），配一个误导性消息的实例。
  - Threats：§2.2 "Threats to Validity and Limitations"，分 Sampling / Users / User environment / System versions 四条；"we urge the reader to focus on overall trends and not on precise numbers"。在各结果节内再次就地提示偏差（如 §5.1 "the results in this section may be especially skewed by the available data"；§7 "We do expect the results to be skewed towards the more severe"）。没有描述多人独立标注或一致性。
- study->design: 无工具。finding 之后紧跟对现有研究/工具的含义，句式是 "Finding X supports recent research efforts [refs] on ..." 与 "Finding X calls for attention to ..."。Related Work 反过来按技术路线（detection / diagnosis / tolerance / avoidance / injection / online validation）说明本 study 的哪条结果支持或限定了哪类工作，例如 "The applicability of Chronus depends on how many misconfigurations belong to the 'used-to-work' category; according to our study, it is a significant percentage for more complex systems."
- design: none。
- eval: none。
- limits: §2.2（见上）+ 各节内的就地偏差提示 + intro 末尾 "we do not intend to draw any general conclusions about all applications"。
- structure: 1 Intro（含 Table 1，~2.5p）/ 2 Methodology（data sets、threats，~1.3p）/ 3 Importance of Configuration Issues (~0.7p) / 4 Misconfiguration Types (~3p) / 5 System Reaction (~2.5p) / 6 Causes (~1.3p) / 7 Impact (~0.8p) / 8 Related (~1p) / 9 Conclusions。
- borrow: (1) 分层抽样时按系统分别报告并给置信区间，用 "X%∼Y%" 区间写 finding，避免把异质来源硬合并；用 Total / Sampled / Used 三列表交代漏斗；(2) "系统如何反应"（pinpoint / indeterminate / quiet）作为独立分析维度，并把它与诊断时间关联——对我们很贴切：serving 层/SDK 对畸形 tool-call、模板错误是报清晰错误、模糊错误还是静默通过，可以照这个框架做一节。

### An Empirical Study on Crash Recovery Bugs in Large-Scale Distributed Systems
- cite: Gao et al., ESEC/FSE 2018, https://gaoyu-cn.github.io/paper/2018-fse-creb.pdf
- depth: full
- type: study
- claim: 分布式系统的 crash recovery 机制本身容易出错且后果严重；对 4 个系统 103 个 crash recovery bug（CREB）沿 root cause / triggering condition / impact / fixing 四个 RQ 分析，归纳出 5 种 bug pattern，并发现几乎所有 bug 只需 ≤4 个节点、≤3 次 crash、≤1 次 reboot 即可触发。
- study:
  - **RQ 驱动**（SE 风格，intro 明确列出）："RQ1 (Root causes): What are the root causes for crash recovery bugs? RQ2 (Triggering conditions): How is a crash recovery bug triggered? How complicated is it to trigger a bug? RQ3 (Bug impacts): What impacts do crash recovery bugs have? RQ4 (Fixing): How do developers fix crash recovery bugs?"；§4-§7 各对应一个 RQ。
  - **先给概念模型再做分类**：§2 "Crash Recovery Model"（Figure 1）把 crash recovery 抽象为 5 个 execution stage + 7 个 recovery component（backing up、crash/reboot detection、crash handling、reboot handling、local recovery、remote synchronization …），之后 root cause 按 component 归位（Table 3），并得到 "All the seven recovery components ... can be incorrect" 这类覆盖性结论。
  - 数据源与筛选：从 42,000 个 JIRA issue 中不直接搜，而以 CBS 数据库（3,655 vital issue，2011-2014）为底库；两步筛选——(1) 读描述并按关键词（"crash", "kill", "fail", "stop", "shutdown", "leave", "reboot", "restart", "failover", "recovery" 及系统特有词）筛、要求有 fix 和清晰描述；(2) 逐步重建 bug 场景，只保留"至少需要一次 crash 才能触发"的，并给出纳入/排除判据与一个反例（c2072：必须用 decommission 命令触发、不能用 crash 替代，故不算）。得到 103 个（ZK 22、MR 22、CA 27、HB 32）。不是随机抽样，是底库上的全量筛选。
  - 分类规则写明："we only categorize its root cause according to its initial fault"（并举例）；manifestation 和 impact 的初始类别借自 CBS / TaxDC，再 "create new categories for bugs that do not belong to any known categories, delete useless categories, and refine categories"（类似 open coding，但未用该术语）。
  - 分类维度：bug pattern（5 类 + 子类：incorrect backup / incorrect crash-reboot detection / incorrect state identification / incorrect state recovery / concurrency）、所在 recovery component、是否 "crashes on/during recovery"、输入条件（节点数、crash 数、reboot 数、client request 数、特殊条件：configuration / background service / corrupt data …）、crash/reboot triggering window 的难度（Easy / Moderate / Difficult，并给出每级的判定规则）、impact（5 类）、fix completeness（complete / omit cases / introduce new bugs / reduce probability）、fix complexity（评论数、watcher、天数、patch 数、LOC 的四分位）。
  - Finding 编号与措辞：15 条，以 "Finding N:" 起头，置于对应小节开头（先结论后展开），用 "17/103" 原始计数或百分比，如 "Finding 9: No more than three crashes can trigger almost all (99%) crash recovery bugs. No more than one reboot can trigger 87% of the bugs."。每个子类都有 bug ID + 具体场景描述。
  - 与前人数字对比：downtime 比例 38% vs CBS 18%、TaxDC 17%。
  - Threats：§3.4 "Threats to Validity"——只来自 CBS、4 个系统、2014 年后的新 bug 未含；"All studied bugs have been discussed and confirmed by at least two authors in this paper"；排除了描述不清和无 fix 的 bug。没有一致性统计。
- study->design: finding 与 implication 分离（同 TaxDC）：§8 "Lessons Learned" 分三小节（bug detection / testing / crash-reboot injection strategy），每条建议回指 finding 编号，句式 "Finding N implies/indicates that ..."。例："Finding 12 implies that crash/reboot timing is important for exposing crash recovery bugs. Thus, randomly exploring possible crash scenarios [refs] should not work well ..."；"Finding 8 implies that it is not necessary to utilize a large cluster to expose crash recovery bugs."。intro 的 findings 摘要中每条也即时配一句含义（"This finding indicates that we can detect crash recovery bugs in a small set of nodes, rather than thousands."）。
- design: none（产物是 CREB 数据集/benchmark）。
- eval: none。
- limits: §3.4；§7.1 坦承 "We have not extracted clear fix patterns in our study"；§5.2 说明难度分级 "is based on the above rules"。
- structure（12 页含参考文献）: 1 Intro 含 RQ 与 findings 摘要 (~1.5p) / 2 Crash Recovery Model (~1.2p) / 3 Methodology（target systems、collecting、analyzing、threats，~1.5p）/ 4 Root Cause (~3p) / 5 Triggering Conditions (~1.2p) / 6 Bug Impacts (~0.4p) / 7 Bug Fixing (~0.8p) / 8 Lessons Learned (~1p) / 9 Related (~0.5p) / 10 Conclusions。
- borrow: (1) 在 study 之前先画一个领域的通用过程模型（stage + component 图），然后把每个 bug 映射到模型的某个环节——我们可以先画 "agent framework -> SDK/gateway -> serving frontend（template / parser / streaming）" 的链路模型，再让 root cause 逐一落位，并报告"每个环节都会出错"；(2) 给"触发难度"定义有明确判据的等级（Easy / Moderate / Difficult），以及"修复是否完整"维度（incomplete fix、仅降低概率），可用于论证为什么需要系统化测试而非临时补丁。

### A Study of Linux File System Evolution
- cite: Lu et al., FAST 2013, https://www.usenix.org/system/files/conference/fast13/fast13-final75_0.pdf
- depth: partial（完整读了 §1-§4.4、§4.5.4、§4.6、§6-§8；§4.5.1-4.5.3 的逐类 bug 示例与 §5 performance/reliability patch 细节只读了小结）
- type: study
- claim: 对本地文件系统代码库缺少定量理解；通过人工标注 Linux 2.6 系列 8 年间 6 个文件系统的全部 5079 个 patch（其中约 1800 个 bug），揭示 semantic bug 占一半以上、近 40% 的 bug 出现在 failure-handling path、bug 数量并不随成熟度下降等规律，并发布 PatchDB。
- study:
  - 数据源：**patch（而非 bug report）**。理由写明：mainline patch "usually contain clear descriptions of their purpose and rich diagnostic information"，而 Bugzilla 和 mailing list "are not as well organized as final patches, and may only contain a subset or superset of final changes"。范围是 Linux 2.6.0（2003/12）到 2.6.39（2011/5）中 Ext3、Ext4、XFS、Btrfs、ReiserFS、JFS 的**全部** patch——全量普查，无抽样。
  - 系统选择标准明确列出多样性维度（reliability feature、data structure、performance optimization、advanced feature、maturity）。
  - 研究问题按三组列出（Overview / Bugs / Performance and Reliability），每组若干具体问句。
  - **用一个真实 patch 演示标注过程**（Figure 1）：逐字段说明如何得到 type=bug、size=1、data-structure=super、pattern=memory,nullptr、consequence=crash——把标注 schema 讲得可复现。
  - 分类维度：patch type（5 类，Table 1）、patch size、logical component（9 类，Table 2）、bug pattern（4 大类 x 子类，Table 3：Semantic{State, Logic, Config, I/O Timing, Generic}、Concurrency{…}、Memory{…}、Error Code{Miss, Wrong}）、bug consequence（7 类，Table 4）、是否在 failure path 上、performance / reliability patch 的技术类别。每张分类表都是 "Type | (Sub-Type) | Description" 的定义表。
  - 归一化分析：Figure 4 画"代码占比 vs bug 占比"散点（y=x 线之上表示 bug 密度偏高），而不是只报绝对数——回答"哪个组件相对更易错"。
  - 时间维度：Figure 5 按内核版本画各 bug pattern 的演化；结论 "bug patches do not diminish despite stability"。
  - 汇报方式：没有编号 finding；每个小节以 "Summary:" 起头、用分号串起几条结论收尾（如 "Summary: File system bugs cause severe consequences; corruptions and crashes are most common; wrong behavior is uncommon; ..."）。intro 用约一页的散文把各节主要结论连同节号预告一遍，并点名 "the following important discovery: nearly 40% of all bugs occur on failure-handling paths"。
  - 多处与 user-level software 的 bug study 对比（concurrency bug 20% vs <3%；"wrong behavior" 后果在用户态占主导而在 FS 很少）。
  - Threats：§2.2 末尾一段 "Limitations:"——受所选文件系统限制；只看 2.6 mainline；"we only studied the bugs reported and fixed in patches, which is a biased subset; there may be (many) other bugs not yet reported"。标注可信度只用一句 "Most patches are analyzed with high confidence given all the available information and our domain knowledge"，没有多人标注或一致性描述。
- study->design: 无工具。含义散落在正文和 Summary 中，面向三类读者（file-system developers / systems-language designers / tool makers），如 "Future system designs need better tool or language support to make these rarely-executed failure paths correct."、"File systems should be encouraged to use appropriate data structures, even if they are complex, because they do not induce an inordinate amount of bugs."
- design: none（产物 PatchDB 公开）。
- eval: 无工具评估。§6 "Case Study Using PatchDB" 用数据集查询"跨所有文件系统都常见的 patch"（Table 9：forget sync、forget config、early enospc、miss unlock、leak on failure、miss I/O error、metadata validation …各 FS 的计数），以此展示数据集效用并支撑主题句 "there is a deep underlying similarity in Linux local file systems"。
- limits: §2.2 Limitations（见上）；若干处 "not shown due to lack of space"。
- structure: 1 Intro（含结果预告，~1.5p）/ 2 Methodology（targets、分类示例、limitations，~1.2p）/ 3 Patch Overview (~1.3p) / 4 File System Bugs（4.1 code-bug correlation、4.2 patterns、4.3 trends、4.4 consequences、4.5 逐类示例、4.6 failure path，~6p）/ 5 Performance and Reliability (~1.3p) / 6 Case Study Using PatchDB (~1p) / 7 Related (~0.4p) / 8 Conclusions。
- borrow: (1) 用一个完整样例逐字段演示标注（Figure 1），并让每张分类表都带一句定义——这是低成本提升可复现性的做法；(2) "bug 占比 vs 代码占比" 的归一化散点图，以及单列一节把"failure path 上的 bug"这一横切维度拎出来（跨所有 pattern 统计）——我们可以类比做 "streaming path / error path 上的 bug 占比" 这种横切统计。

### Understanding, Detecting and Localizing Partial Failures in Large System Software
- cite: Lou et al., NSDI 2020, https://www.usenix.org/system/files/nsdi20-paper-lou.pdf
- depth: partial（完整读了摘要、§1-§3、§4 概览与 4.1 开头、§6 全部评估、§7 Limitations、§8 开头；§4.2-4.7 的生成细节与 §5 实现未读）
- type: study+tool
- claim: 大型系统软件常发生 partial failure（进程活着但部分功能失效），现有 heartbeat / 浅层 health check 发现不了；对 5 个系统 100 个 partial failure 的 study 表明它们多由生产环境特有条件触发、近半表现为 stuck；据此提出 intrinsic watchdog 并用 OmegaGen 通过 program reduction 自动生成，能检测并定位大多数复现出的真实 partial failure。
- study:
  - 篇幅很小（§2 约 2 页），定位为"为设计服务的 study"："we study real-world partial failures to gain insight into this problem and to guide our solution design"。
  - 以 "Scope" 段先界定对象：process 粒度的 partial failure（并与 service 粒度的定义区分）。
  - 数据源与抽样（"Methodology" 段，仅 5 句）：5 个系统（ZooKeeper、Cassandra、HDFS、Apache、Mesos；Java/C/C++）官方 bug tracker 中 critical priority 的 ticket -> 过滤来自 testing 的 -> **随机抽样** -> 逐个人工判断是否为 complete failure（如 crash），是则丢弃 -> 每系统 20 个，共 100 个。Table 1 给出每个系统 case 覆盖的版本数、版本范围、日期范围（论证跨越整个 release 历史）。样本量取 100 的一个便利：脚注 "With sample size 100, the percents also represent the absolute numbers."
  - 分类维度：root cause（UE uncaught error / IB indefinite blocking / EH buggy error handling / DD deadlock / PB performance bug / LE logic error / IL infinite loop / RL resource leak / Other）、consequence（stuck / slow / zombie / omission / denial / corrupt / other）、触发条件是否依赖生产环境、sticky vs transient、diagnosis time。
  - Finding 编号与措辞：8 条，以 "Finding N:" 起头、一句话带数字，随后一段解释 + 一个带引用的真实 case。如 "Finding 6: 71% of the failures are triggered by some specific environment condition, input, or faults in other processes."、"Finding 7: The majority (68%) of the failures are 'sticky'."、"Finding 8: The median diagnosis time is 6 days and 5 hours."
  - 没有 threats to validity、没有标注者流程说明。
- study->design: **这是 13 篇中 study -> design 衔接写得最显式的**。§2.2 "Implications" 是一个独立小节，用括号回指 finding 把需求逐条推出来：
  - "Most of the studied failures are production-dependent (finding 6), which require runtime mechanisms to detect."
  - "if a runtime detector can localize a failure besides mere detection, it will reduce the difficulty of offline diagnosis (finding 8)."
  - 用 finding 划定工具的**范围与非目标**："It would be desirable to completely automate the construction of customized runtime checkers, but this is extremely difficult in the general case given the diversity (finding 2) of partial failures. Indeed, 15% of the studied failures are silent, which require detailed correctness specifications to catch. Fortunately, the majority of failures in our study violate liveness (finding 3) or trigger explicit errors at certain program points, which suggests that detectors can be automatically constructed without deep semantic understanding."
  - §3 开头再用 "Guided by our study, we propose an intersection principle ..." 把 study 浓缩成一条设计原则，然后给三个设计要点（mimic checkers / synchronized states / concurrent execution），每个要点先批评现有 detector 再给方案。
- design: 两层结构——§3 是概念设计（intrinsic watchdog：一条 principle + 3 个要点 + Figure 4 示意图 + partial failure 的形式化定义："a fault does not crash π but causes safety or liveness violation or severe slowness for some functionality Rf ⊊ R"）；§4 是自动化工具 OmegaGen（"The central challenge of OmegaGen is ..." 一句话点明核心挑战；按步骤 4.1-4.7 展开；Figure 5 是 overview example）。Running example 是 intro 的 Figure 1（一次生产环境 ZooKeeper outage 的代码片段），贯穿 intro、设计和评估（ZK1）。明确声明目标与非目标（"They are in general ineffective on silent correctness errors"）。
- eval: RQ 以一句话列 5 个问题（verbatim）："(1) does our approach work for large software? (2) can the generated watchdogs detect and localize diverse forms of real-world partial failures? (3) do the watchdogs provide strong isolation? (4) do the watchdogs report false alarms? (5) what is the runtime overhead to the main program?"
  - 被测系统：6 个（ZooKeeper、Cassandra、HDFS、HBase、MapReduce、Yarn；28K-728K SLOC），Table 2/3 给规模与生成的 watchdog / method / operation 数；thread-level coverage 平均 60%。
  - Failure benchmark：收集并**复现 22 个真实 partial failure**（"It took us 1 week on average to reproduce each failure. Seven cases are from our study in Section 2. Others are new cases we did not study before."——即主动说明评估集与 study 集的重叠，15/22 是 study 之外的）。
  - Baseline：内置 heartbeat 完全不行，于是自己实现 4 类更强的 detector（Client 基于 Panorama、Probe 基于 Falcon、Signal、Resource；Table 4），并说明实现依据的 best practice。
  - 指标与结果：detection time（Table 5 逐 case 列出每个 detector 的秒数，未检出留空）——watchdog 检出 20/22，中位 4.2 秒；最好的 baseline 11 个，全部 baseline 合起来 14 个。Localization（Table 6 用 6 级精度符号）——11/20 精确到指令，7/20 到函数或调用链。
  - 另做随机 fault injection（16 个合成 failure 检出 13 个）；**新 bug 只有 1 个**（ZooKeeper 3.5.5，"has been confirmed by the developers and fixed"）——论文不以新 bug 数量为卖点。
  - False alarm：三种 setup（stable / loaded / tolerable）下各 detector 的误报率区间（Table 7），含自身消融（watch vs watch_v，即有无 validator）；side effect 验证（关掉隔离机制会出现的异常）。
  - 开销：静态分析时间、吞吐 5.0%-6.6%、平均延迟 9.3%-12.2%、尾延迟 8.3%-14.0%、CPU 与内存；并做 timeout 阈值的 sensitivity 分析。
  - Case studies：5 个（含一个**失败案例 YN1**，解释为何漏检）。
- limits: 单独一节 §7 "Limitations"，5 条编号，每条 "局限 + 计划如何改进"（启发式的 vulnerable operation 分析；对 silent semantic failure 无效；内存隔离方式；仅单进程；只检测定位不恢复）。
- structure: 1 Intro (~2p) / 2 Understanding Partial Failures：scope、methodology、8 findings、implications (~2p) / 3 Catching Partial Failures with Watchdogs (~1.3p) / 4 Generating Watchdogs with OmegaGen (~3.7p) / 5 Implementation (~0.3p) / 6 Evaluation (~4p) / 7 Limitations (~0.3p) / 8 Related (~0.5p) / 9 Conclusion。study 约占 15%，design 约 35%，eval 约 30%。
- borrow: (1) "2.1 Findings + 2.2 Implications" 的两段式：implication 小节逐句括号回指 finding，并且用 finding 同时论证"做什么"和"不做什么"（哪 15% 不在范围内及原因）——这是 study+tool 论文最值得照搬的衔接模板；(2) 评估集写明与 study 集的重叠比例、逐 case 的结果表、把漏检案例也写成 case study，以及自己实现强 baseline 并说明依据。

### Understanding Exception-Related Bugs in Large-Scale Cloud Systems
- cite: Chen et al., ASE 2019, https://hanseychen.github.io/resources/eBugs.pdf （作者主页的 preprint）
- depth: partial（完整读了摘要、§I intro、§II Methodology、§III 异常机制模型、§IV-A 开头、§VI Bug Impacts、§VII Lessons Learned 与 DIET 工具及其实验；§IV-B timing 与 §V root cause 各小节的细节只通过 intro 的 findings 摘要和 §VII 的回指了解）
- type: study+tool
- claim: 云系统大量使用异常机制但容易用错；对 6 个系统 210 个 exception-related bug（eBug）**从 triggering condition 的视角**研究其触发条件、根因及二者关系、影响，发现 54% 由 non-semantic condition（网络/文件系统错误等）触发、41% 源于 overly-general 的处理、10% 源于"不准确的异常"，并据此构建静态工具 DIET 检测 inaccurate exception，发现 31 个新 bug / bad practice（23 个被确认）。
- study:
  - RQ 驱动（verbatim）："RQ1: How are eBugs triggered in cloud systems?"、"RQ2: What is the relation between the triggering conditions and the root causes of eBugs?"、"RQ3: What are the impacts of eBugs on cloud systems?"；每个 RQ 后跟一句"回答它对谁有什么用"。
  - 系统选择给出三条显式标准（diverse / mature and popular / open source with public issue tracker）。
  - **筛选漏斗可复现到查询语句级别**：6 个系统 2007-2018 年 60,000+ JIRA issue -> 给出 JQL 原文 `issuetype = Bug AND status IN (Resolved, Closed) AND resolution = Fixed AND text ~ "exception*"` 得 4,802 个 -> 要求 report 含完整 exception stack trace 且有 fixing commit、去掉位于 test / 非 Java 文件的 -> 1,561 个 -> 人工检查保留与异常机制相关的 -> 210 个。Table I 给每系统 Retrieved / Studied 两行。不是随机抽样而是规则过滤后的人工全检。
  - 先给模型：§III "Exception Mechanism"（Figure 2）定义 creation / propagation / reacted method / handling 及术语（root exception、cause exception、eBug），root cause 按模型环节组织（Inaccurate Exception / Missing Reaction / Overly-general reaction / Incorrect Reaction Logic）。
  - 分类维度：triggering condition 类型（non-semantic{network error, file system error, out of resource, untimely interrupt} vs semantic；Table II 进一步给每类的典型 scenario 及各系统计数）、timing requirement、root cause（见上）、failure symptom、JIRA priority（用作开发者视角的严重性代理）。重点是 **triggering condition x root cause 的关系**，这是与前人 eBug 研究的差异点。
  - Finding：8 条，以 "Finding N:" 起头；intro 的 main findings 列表用 "(Finding N)" 后缀回指正文编号（"(4) 10% of the eBugs are caused by creating exception objects that do not describe their triggering conditions accurately (Findings 3, 4, and 5)."）。
  - Threats：§II-D "Threats to Validity"——措施："we use the final fixing commit and sometimes reproduce an eBug to confirm its triggering condition and root cause"；局限三条：只有开源云系统；筛选会漏（如没有完整 stack trace 的 eBug 被排除）；只研究 Java。没有多人标注/一致性描述。
- study->design: §VII "Lessons Learned and Applications" 分 A Testing / B Avoiding / C Detecting / D DIET 四小节，逐条回指 finding；并提出把分类表当作 checklist 用："researchers and developers can use the triggering conditions summarized in §IV as a checklist to test cloud systems"。通向工具的句式："Findings 3 and 4 in §V-A show that inaccurate exceptions cannot describe the triggering conditions precisely ... Inspired by these observations, we build a static analysis tool, DIET, to automatically detect inaccurate exceptions, by inspecting the inconsistency between an exception's class and its error message."
- design: DIET 是放在 Lessons 节内的一个"应用"（约 2 页）而非独立设计章节：一个 key idea（异常类与错误消息所暗示的 triggering condition 类型不一致 => 可能 inaccurate）、两阶段（learning / detection）、4 个公式（Pc,t、Pw,t、Pm,t、Psame-type）、一张示意图（Fig. 8）。**直接用 study 的 210 个 eBug 作为训练数据**——study 数据集被复用为工具的知识库。
- eval: 无 RQ、无 baseline。在 4 个代码库的最新版本上运行（Cassandra 3.11、Hadoop 3.1.2、HBase 2.1.4、ZooKeeper 版本号见 Table XI），Table XI 给逐级漏斗：18,125 个 throw -> 5,905 个 root exception -> 2,929 个可计算 -> 314 个报告（阈值 Psame-type ≤ 0.2）-> 人工检查得 31 个 candidate。**如实报告高误报**："DIET fails to calculate Psame-type for half of the root exceptions ..., and DIET's false positive rate is high (283 out of 314 reported exceptions). This is mainly because we use only a small dataset (the studied 210 eBugs) to train DIET"。31 个 candidate = 2 个 bug + 29 个 bad practice；上报后 Table XII 分 Confirmed / Pending / Rejected：确认 2 个 bug（1 个已修）+ 21 个 bad practice（9 个已修），3 个 pending，5 个被拒（并解释被拒理由：开发者认为是项目惯例）。bug 与 bad practice 的区分标准写明（是否会影响正确性或性能 vs 将来可能引入 eBug）。
- limits: §II-D（study）；DIET 的局限就地承认（训练集小、误报高、一半算不出），定位为 "a preliminary attempt"。
- structure（13 页）: I Intro 含 RQ、findings 摘要、贡献 (~1.7p) / II Methodology（systems、collection、analysis、threats，~1p）/ III Exception Mechanism (~0.7p) / IV Triggering Conditions (~1.5p) / V Root Causes (~2.5p) / VI Bug Impacts (~0.5p) / VII Lessons Learned and Applications 含 DIET (~3p) / VIII Related (~0.5p) / IX Conclusion。
- borrow: (1) 选一个前人没用过的分析视角（这里是 triggering condition）并研究"两个维度之间的关系"而非各自的分布，从关系里直接长出检测规则（"类 A 的东西被按类 B 处理"）；(2) 把筛选流程写到查询语句级别 + 逐级漏斗表，并在工具评估里同样给"报告数 -> 人工确认数 -> 开发者确认/拒绝数"的漏斗，误报率和被拒理由都不回避。

### Taxonomy of Real Faults in Deep Learning Systems
- cite: Humbatova et al., ICSE 2020, https://arxiv.org/pdf/1910.11015 （arXiv v3）
- depth: partial（完整读了摘要、§1、§3 Methodology 全部、§4.1 开头、§4.2-4.3、§5 Discussion、§6 Threats；§2 Related Work 只读了末段，§4.1 逐类 taxonomy 描述基本未读）
- type: study（taxonomy 构建；选它是因为它是这批论文里**标注与验证流程最规范**的一篇，作为方法学对照）
- claim: DL 系统的 fault 概念比传统软件复杂，现有分类多复用旧 taxonomy；本文自底向上构建并验证一个真实 DL fault 的 taxonomy：人工分析 1059 个 GitHub / Stack Overflow artefact + 访谈 20 位研究者/从业者，再用 21 人的问卷验证，得到 5 个顶层类别、92 个叶子类别。
- study:
  - **三角互证的数据源**：(a) GitHub commit / issue / PR（使用 TensorFlow、Keras、PyTorch 的项目）；(b) Stack Overflow 帖子；(c) 半结构化访谈；(d) 独立人群的验证问卷。并定量说明各来源的互补性："Without such interviews, 2 inner nodes and 27 leaf nodes of the taxonomy would be completely missed."；两类来源各自的 top-5 tag 只有一个重合。
  - **挖掘流程逐步给出数字**：GitHub search API 6,000 次请求 -> 排除规则（<5 贡献者、无 open issue、<100 commit、<10 star 且 <10 fork）-> 151/237/326 个项目 -> 人工去掉教程/示例 -> 121/175/268 -> 每框架取 issue/PR 最多的 100 个项目（明说 "Instead of applying a random selection"）-> 8,577 个 issue/PR + 28,423 个 commit。**先做试点检查再调整流程**："we manually inspected a random sample of 100 elements and found many (97) false positives"，于是构造 DL 相关词表（11,986 个词干 -> 去长尾 -> 3,076 个分给 5 位作者标 -> 会议定稿 105 个词）再过滤，得到 1,981 个 commit 和 1,392 个 issue/PR。SO：按 tag 查询、去掉标题含 "how" / "install" / "build" 的、要求有 accepted answer、按浏览量取每框架 top 1,000。
  - **标注流程（inter-rater）写得最完整**：
    - open coding；自建 web 应用支持标注与冲突处理；标注时能看到已有 label 列表，并坦承 "in principle, this is against the notion of open coding"，解释为何仍这样做。
    - 每个 artefact 由两人独立标；"In cases where there was no agreement between the two evaluators, the document was automatically assigned by the web platform to an additional evaluator. In case of further disagreement between the three evaluators, conflicts were discussed and solved within dedicated meetings among all authors."
    - 特殊情况的规则：false positive / generic（非 DL 特有的普通编程错误）/ unclear（追不到 root cause）三个兜底标签。
    - 分 6 轮进行，每轮后开会；**Table 1 按轮次报告**：分析数、冲突数、DL 相关数、新增 inner / leaf 类别数。合计 1,059 个 artefact，111 个（10.48%）需要冲突解决，其中只有 149 个与 DL 相关。
    - **停止准则 = saturation**："decided to stop the process when we reached saturation for such inner categories, i.e., when a new labelling round did not result in the creation of any new inner categories"。
    - 没有报告 Cohen's kappa，用"冲突比例 + 三级仲裁"代替。
  - 访谈：招募三渠道（个人联系人、SO top answerers、Upwork，各自的邀请数/响应数/筛选标准都给出），10 名研究者 + 10 名从业者；两人同时访谈（主持 + 补充提问，并引用文献说明好处）；问题从最开放（"What types of problems and bugs have you faced when developing ML/DL systems?"）到具体主题；26-52 分钟；转录后每份访谈由 1 名 moderator + 2 名 evaluator 做 open coding（297 段文本被标，6 处冲突，196 处只有一人标、其中 146 处保留）。
  - 验证问卷：21 名**未参加访谈**的新参与者；对每个类别问是否遇到过（yes/no）+ severity + effort 的 Likert 题；末尾开放题问"还有什么没覆盖到"。结果：13/15 个类别被 ≥50% 参与者确认，最低的也有 24%；参与者额外提出的 7 个 fault 中 3 个是通用编程问题、1 个描述的是效果而非原因、3 个其实能放进现有类别。
  - 分类原则："we looked at the root cause of a fault, not at its effects"；只收 DL 特有的 fault，通用编程错误排除。
  - 汇报方式：没有编号 finding / implication；结果是一张 taxonomy 树（Figure 1，每个节点标 "NN+MM" 即 artefact 数 + 访谈出现数）加逐类文字描述。
  - Threats：§6 分 Internal / External，每条 "威胁 -> 缓解措施"（标注偏差 -> 至少两人标注；访谈可能被初版 taxonomy 影响 -> 问题尽量通用；taxonomy 结构受作者主观影响 -> 问卷验证；泛化性 -> 选最流行框架、标到 saturation、招募背景多样的开发者）。
- study->design: 无工具。§5 Discussion 把 taxonomy 用作"尺子"去量已有工作：(a) 与前人分类（Zhang et al. 的 7 类）逐类映射，得出 "79 leaf categories have been discovered uniquely and only in our study"；(b) 与文献中的 DL mutation operator 逐一对照（Table 3），得出 "out of 92 unique real faults (leaf nodes) from the taxonomy, only 6 have a corresponding mutation operator"，且 post-training mutation 在 taxonomy 中没有对应的真实 fault——即用 study 结果评价现有测试技术的真实性。另有一段 "Stack Overflow vs. Real World" 用访谈原话讨论数据源的代表性（"two worlds, completely different worlds"）。
- design: none。
- eval: none（验证问卷即其 evaluation；replication package 公开）。
- limits: §6（见上）；§4.3 对问卷中"参与者找不到对应类别"的情况给出自我批评式解释（问卷描述中的示例不够）。
- structure（11 页）: 1 Intro (~1.2p) / 2 Related Work (~0.8p) / 3 Methodology：3.1 artefact 挖掘与标注、3.2 访谈、3.3 构建与验证 (~3.3p) / 4 Results：taxonomy、各来源贡献、验证结果 (~3.2p，含整页 taxonomy 图) / 5 Discussion (~1.5p) / 6 Threats (~0.4p) / 7 Conclusion。方法学占近三分之一。
- borrow: (1) 标注流程的完整写法：两人独立标 -> 第三人仲裁 -> 全体会议；按轮次的统计表（分析数/冲突数/新增类别数）；以"连续一轮不再出现新 inner category"作为 saturation 停止准则；以及先抽 100 个做试点、发现 97% 是噪声后调整筛选流程并把这一过程写进论文；(2) 用最终 taxonomy 去对照现有工具/故障注入算子的覆盖度（"92 个真实 fault 类别里只有 6 个有对应 mutation operator"），这是论证"现有测试工具与真实 bug 脱节"的现成模板——我们可以对照现有 LLM serving 测试套件/兼容性测试覆盖了多少类别。

---

## 未选入 / 被替换的候选与下载说明

- "Gray Failure: The Achilles' Heel of Cloud-Scale Systems"（HotOS'17）与 "What Bugs Cause Production Cloud Incidents?"（HotOS'19）：任务候选清单中有，但两者是短篇 workshop 论文，而 brief 要求 "full research papers"，因此**没有下载也没有阅读**，本文件对它们不作任何描述（其题目/年份我也没有逐项核实）。用 Lou et al. NSDI'20（study+tool）和 Humbatova et al. ICSE'20（标注流程规范）补位。
- "Do Not Blame Users for Misconfigurations"（SOSP'13）：misconfiguration 方向二选一，选了 SOSP'11 的 Yin et al.；该篇未读。
- timeout bug study：候选中 "timeout 或 exception-handling 二选一"，选了 exception 方向的 Chen et al. ASE'19；timeout 方向未读、未核实。
- 下载问题（均已解决，不影响所读内容）：
  - `ucare.cs.uchicago.edu` 在本机 DNS 解析失败，CBS（SoCC'14）与 TaxDC（ASPLOS'16）改经 web.archive.org 镜像获取，COS（SoCC'16）改用合作者主页镜像。
  - `cseweb.ucsd.edu/~tixu/papers/sosp11.pdf` 与 `www.tcse.cn/~wsdou/papers/2018-fse-crashbug.pdf` 返回 404，分别改用 sigops.org 与第一作者主页的 PDF。
  - FAST'13 第一次尝试的 URL（`fast13-final110.pdf`）实际是另一篇论文（flash 存储的 OFTL），已删除并改用 presentation page 上的正确链接 `fast13-final75_0.pdf`。
- 13 篇入选论文中没有因无法打开而放弃的。
