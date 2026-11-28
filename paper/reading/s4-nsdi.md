# S4 阅读笔记：NSDI 2022–2026

读者 S4。切片：NSDI'22 / '23 / '24 / '25 / '26（USENIX）。全文文本在 `/bulk/agent-serving/papers/txt/s4-*.txt`。
所有数字、引文均来自所读 PDF 的抽取文本；引号内为原文。

> 关于任务描述的一点更正：任务把 "Who Watches the Watchers?" 描述为 "monitoring / observability-type systems 的 failure study"。
> NSDI'26 程序里确有这篇论文，但它研究的对象不是监控/可观测性系统，而是 **Kubernetes operator（管理云应用的"管理面"程序）**；
> "watchers" 指的是替代人类运维、持续看护应用的 operator。完整标题：
> *Who Watches the Watchers? On the Reliability of Softwarizing Cloud Application Management*（Gu et al., NSDI'26）。
> 论文的管线（failure study -> trigger 统计 -> 现有工具的 gap -> 工具 -> bugs）与任务描述一致，没有做任何替换。

---

### Who Watches the Watchers? On the Reliability of Softwarizing Cloud Application Management  【重点精读，扩展笔记】
- cite: Jiawei Tyler Gu et al.（UIUC / Auburn / IBM Research，通讯 Tianyin Xu），NSDI 2026，https://www.usenix.org/system/files/nsdi26-gu.pdf
- depth: full（正文 §1–§7 与附录 A、B 全部读完；参考文献只扫过）
- type: study+tool（以 study 为主；工具被作者自己称为 "a simple testing tool"，设计细节放附录）
- claim: Kubernetes operator 把人工运维"软件化"之后，自身的可靠性决定了被管应用的可靠性；对 13 个 operator 的 412 个真实 failure 的分析表明，operator 与**被管应用**之间的交互（而非与平台、其他 controller、用户接口的交互）是最大的失败来源（占交互类失败的 42%），而现有测试/验证工具全部是 application-agnostic 的；一个按 study 结论定制的简单测试工具 OAT 就在 6 个成熟 operator 里找到 86 个新 bug，据此呼吁为云应用重新设计显式的 management interface。
- study:
  - 数据源：13 个开源 Kubernetes operator 的 issue 库（GitHub / Jira）。选择准则写成三条 guideline：(1) 全部开源，"so that we can reproduce the failures and thoroughly understand their root causes"；(2) 覆盖多样的应用类型（server 应用、分布式应用、平台 runtime/框架），并且 "deliberately selected two PostgreSQL operators to compare different operators of the same application"；(3) 都是成熟项目，由应用官方或提供商业服务的公司开发。Table 2 给出每个 operator 的应用、开发者、stars、LOC、case 数。
  - 采样："For each studied operator, we randomly sampled a hundred closed, fixed issues that report failure cases from its issue database and manually inspected every issue." 过滤掉 feature request、user question、build/test 相关 issue，只保留 "closed issues that conclude root causes with sufficient information"，最终 412 个 failure。
  - 漏斗式聚焦（这是全文最值得学的结构）：412 个 failure ->（按 root-cause location 分四类）215 个 interaction 类 ->（按交互对象分四类）91 个 operator-application 类 ->（四种 pattern）58 个 semantic violation ->（四种被违反的语义）。每下一层只对"最大且被现有工作忽视"的那一类继续细分，其余类别用一两句话说明为什么不展开（例如 internal bug "are not fundamentally different from traditional software bugs which have been studied extensively"；deploy script 和 misuse "orthogonal to the operator's design and implementation"）。
  - 分类维度：root-cause location（Interaction / Internal / Operator Deploy Script / Misuse）；consequence（8 类，outage / partial outage / data loss / operator outage / misconfig / performance / reliability / security）；交互类型（App / Platform / Co-op / User）；failure pattern（Semantic violations / State observability / Version incompatibility / Mishandling app errors）；被违反的 operation semantics（Configuration / Ordering / Precondition / Environment）；以及 trigger 条件（是否需要改 desired state、是否需要 application-specific property、是否需要外部 fault）。
  - Finding 的写法：灰框 "Finding N: ..."，全篇连续编号 1–16，**一直编号到评估章节**（Finding 13–16 是工具的实验结果）。每条 finding 是一句带百分比（并常附分数，如 "70.3% (64/91)"）的陈述句；没有单独的 "Implication:" 标签，implication 写在 finding 后的正文段落里，少数直接并入 finding 本身（如 Finding 7 的第二句是建议）。
  - 有效性处理：非常轻。只有一句 "each failure case was analyzed by at least two authors to minimize human errors and subjectivity in the interpretation and categorization"。**没有** threats-to-validity 小节，没有讨论采样偏差、只看 closed/fixed issue 的偏差、或对其他平台的可推广性；也没有报告 inter-rater agreement。
- findings-list:（编号、内容、文中给出的 implication）
  - Finding 1："The majority (52.2%) of the studied operator failures are caused by defects in operators' interactions with external entities ..., which significantly outnumber bugs in operators' internal program logic."（Internal 25.2%，Deploy Script 13.8%，Misuse 8.7%）。Implication：印证 unit test 不足以测 operator 可靠性（unit test 只测程序级正确性，"can hardly exercise an operator's external interactions"）；因此全文只关注 interaction 类失败。
  - Finding 2："The majority (62.3%) of interaction-related operator failures had a catastrophic impact, e.g., application full outages, partial outages, and data loss."（full outage 50.2% = 108/215，partial 8.8%，data loss 3.3%；只有 8.4% 影响 operator 自身）。Implication：说明问题严重性；operator 自身 crash 反而是 "arguably the least severe"。
  - Finding 3："Failure of managing applications is the largest category (42.3%) among all operator interaction failures."（App 91 / Platform 65 / Co-op 9 / User 50）。Implication："few existing studies or tools address them. Hence, in the remainder of this paper we focus on operator-application failures"。
  - Finding 4：四种 failure pattern——semantic violation 63.7% (58)，state observability 16.5% (15)，version incompatibility 12.1% (11)，mishandling app errors 7.7% (7)。Implication：给出后面 §4.1–§4.4 的章节骨架，也是 Table 6 测试策略和 Table 7 bug 分类的列。
  - Finding 5："Violations of application operation semantics are not accidental, but reflect the essential complexity of softwarizing cloud application management. The semantics are not explicitly documented or formally specified, and are often encoded based on experience." Implication：把问题从"程序员粗心"升格为"接口缺失"，支撑 §4.5.1 的 management interface 主张。
  - Finding 6："Deep semantics of application configuration, including cross-parameter, cross-component, and cross-node configuration, are the sources (14/14) of violations that lead to misconfiguration-related operator failures." Implication：与传统 misconfiguration 研究对比——"we observe no traditional configuration error (e.g., no individual parameter error)"，已有的单参数校验技术不适用。
  - Finding 7："Correct (partial) ordering of management operations needs to be enforced to avoid dependency violations. Atomicity of operation execution, e.g., by lightweight transaction, may help avoid conflicts of concurrent operations."（18 例中 12 例没有强制任何顺序，6 例强制了错误的顺序）。这条 finding 本身就是建议句。
  - Finding 8："Violations of preconditions on application states mostly happen to operations that handle failures (e.g., failover) and reduced capacity (e.g., downscaling); these operations tend to have complex, subtle preconditions and have major impact on applications." Implication：指出该优先测哪类操作（OAT 用 crash app container 触发 failover/recovery）。
  - Finding 9："All the observability-related failures are caused by ad hoc monitors of the application's internal state or ad hoc encoding of the application state."（15 例中 8 例是不可靠的 readiness/liveness probe，7 例是状态编码/语义等价判断失败）。Implication：需要更好的 observability 技术与 state-encoding 接口；也直接对应 OAT 的用户自定义 state monitor oracle。
  - Finding 10："Version incompatibility issues are often rooted in ad hoc, brittle assumptions made by the operators." Implication："without a well-defined management interface, compatibility between an operator and its managed applications cannot be systematically solved"；management interface 应当 versioned。
  - （§4.4 Mishandling Application Errors 没有编号 finding，只有 5/7 "did not handle errors"、2/7 "mishandled" 的描述。）
  - Finding 11："70.3% (64/91) of target failures must be triggered by operation commands that change the desired states through the declarative user interface; among them, 71.9% (46/64) need to specify application-specific properties." Implication：工具需求一——"it must generate operation commands that can mutate application-specific properties"；而现有工具 "only mutate system resources properties, but skip application-specific properties"。
  - Finding 12："40.7% (37/91) of target failures need to be triggered by external faults that occur on the applications." Implication：工具需求二——"the new tool must inject faults against applications"；"No existing testing tool (Table 1) considers faults that happen to the managed applications."
  - Finding 13（评估）："Defects in operator-application interactions are still prevalent ... OAT found 86 new bugs in the six evaluated operators; 53 were confirmed and 28 were fixed." Implication：现有工程实践（这些项目都有大量 unit/integration test）挡不住这类缺陷。
  - Finding 14（评估）："Existing documents on application management are too vague to follow and miss important management operation semantics."（46 个 semantic violation 中 13 个对应的语义没有任何文档；其余 33 个有文档但被实现错）。Implication：回扣 Finding 5 与 management interface 主张；论文据此另称 "OAT revealed 13 undocumented management operation semantics"。
  - Finding 15（评估）："62.8% of the bugs found manifest through code-level patterns that do not appear in our study"（只有 37.2% = 32 个与 study 中的 code-level pattern 吻合）。Implication："implementing operators reliably cannot be assured by targeting known faulty patterns alone"；随后列出 5 种新 pattern（silent configuration overruling、configuration-operation dependency、brittle observability、组件间 version incompatibility、internal bugs）。
  - Finding 16（评估）："43.0% (37/86) of the bugs require application-specific state monitors and workloads to capture."（33 个靠配置状态与 ConfigMap 的不一致发现，4 个靠 transient unavailability 发现）。Implication：通用 oracle（crash、error log、state object）不够，silent failure 需要领域 oracle。
- study->design:
  - 桥梁是 §4.5 Discussion 的最后一小节 "4.5.3 Improving Testing of Softwarized Operators"：先说 "Such testing must advance existing techniques in two aspects"，然后 "First, the tool must systematically exercise ..." 紧跟 Finding 11，"Second, the new tool must inject faults against applications." 紧跟 Finding 12，每条 finding 后各用一句话点名现有工具做不到。这两条 trigger 统计就是 gap 论证的全部定量依据。
  - 第二座桥是 Table 6（"OAT's test policies for different failure patterns"）：把 study 的每个 failure pattern 映射为一行 (pattern -> operation command -> fault)，原文 "Its testing policy is driven by our analysis (see Table 6)"、fault 注入 "with policies guided by our study"。
  - 第三座桥在附录里用 finding 编号回指："Based on Finding 11 (§4.5.3), the majority of application interaction failures require changing the desired states."、"(Finding 12, §4.5.3)"。
  - 评估又回扣 study："The failure patterns of detected bugs match our expected distribution (see Table 4)."——Table 7 的列与 Table 4 的行相同（多一列 Internal）。
  - 现有工作的 gap 在 study 之前就用 Table 1（Tool / Scope / Mechanism 三列，按 Testing、Formal Verification、Programming Support 分组）先立住，标题直接下结论："None of them addresses how operators interact with the managed applications (the focus of this paper)."
- design:
  - 定位是"simple tool"，正文只给 "high-level implementation"（"Due to space limit ... More details can be found in §A and §B"）。
  - 两个明确列出的技术挑战（bullet）："How to explore the state space?" 与 "How to automatically generate application-specific operations?"，各对应一个小节（5.1.1、5.1.2）。
  - 两个核心做法：(1) 经验式状态空间探索——每个 test 实现 Table 6 的一行策略；fault 只有三种 transient fault（container crash、network delay、network disconnection/partition），用 ChaosMesh 注入，并说明每种 fault 针对哪种 pattern（delay 用于改变操作顺序，partition 用于错误处理，crash 用于 failover/recovery）。(2) application-specific property 值的合成——优先从项目已有 unit test / usage example 中按 CRD 结构抽取并跨例子重组（类比 Frankencerts），没有例子时用 LLM（GPT-4o）按属性定义、描述、类型生成；"82.2% of property values of an operator can be extracted from the artifacts in the project"，LLM 生成值 78% 有效，无效值被 operator/应用拒绝后自动丢弃。
  - Oracle：两条原则——"normal operation commands should not affect the availability of the applications" 与 "operators should handle external events correctly"；除了沿用 Acto 式的状态不一致检查外，鼓励用户提供 state monitor（查询应用真实配置再与声明比较）和 application workload（可用性阈值 95%）。
  - 用户输入明确枚举为三项（deploy manifest、CRD、operator 仓库），强调 "standard inputs for operator testing tools"。
  - 没有 overview 架构图（只有附录 Figure 5 的值合成示意），没有形式化；running example 是 Figure 1 的 PostgreSQL failover（同一操作被修了三次，每次发现一个新 precondition）以及附录里的 MariaDB `galera.sst`。
  - 实现量：约 1,200 行 Python，建在 Acto 之上；fault 注入约 1,000 行，值合成约 200 行。
  - §4.5 还有两段"愿景式"设计讨论（management interface 作为精简的可执行规约；state machine 形式模型用于验证/model checking/runtime verification），不实现，只作为方向。
- eval:
  - 没有 RQ。评估标题是 "Results and Experience"，用 Finding 13–16 组织。
  - 被测系统：6 个 operator（CassOp、KafkaOp、MariaDBOp、MinIOOp、MongoOp、TiDBOp），"the latest versions"（版本在 Table 7 里用超链接给出）。其中 5 个来自 study（"check whether bugs with similar patterns still exist in the latest versions"），1 个新的 MariaDBOp（"to check if our work can generalize"）。
  - 移植成本：每个 operator 的 state monitor + workload 为 88–208 行 Python，"porting a new operator takes less than eight developer-hours"。
  - Bug 数：86 new bugs，53 confirmed，28 fixed。按 pattern：Operation Semantics 46（其中 configuration 33、precondition 6、environment 2、ordering 5）、State Observability 6、Version Compat. 3、Error Handling 4、Internal 27。按 operator：MariaDBOp 27、MongoOp 26、TiDBOp 18、CassOp 10、KafkaOp 3、MinIOOp 2。
  - Bug 有效性：以开发者确认/修复为准，文中用 issue 编号举例（CassOp-695、MariaDBOp-1226、MongoOp-1335/1241/1157/1334、MDEV-35754）；没有给出 86 个 bug 的完整清单表（只有计数矩阵）。
  - False positive：声称 "reported no false alarm"。论证方式是重新定义告警的归属——共 1094 个 alarm，384 个由 86 个 bug 引起，710 个由 396 个 "misoperation vulnerabilities" 引起（主要来自 LLM 生成的值）；"every alarm reported by OAT is either an operator bug or a misconfiguration vulnerability"。
  - Baseline：**没有任何对比实验**。与 Acto、Sieve 等的差异只在 §2.2 / §6 定性论证（"application agnostic"）。也没有 ablation（例如去掉 LLM 值、去掉 fault、去掉自定义 oracle 各少找多少 bug；Finding 16 是唯一接近 ablation 的数据）。
  - 成本：CloudLab c6420；每个 operator 339–2,480 个 test、6.2–63.2 machine hours；GPT-4o 平均每个 operator 11,761 tokens，约 0.005 USD。
  - Case study：没有长篇 case study；用若干两三句话的 bug 小例子嵌在 Finding 14–16 的解释里。
- limits:
  - 工具局限只有 §5.1.1 末尾一个加粗小段："Limitation. OAT's exploration strategy provides no guarantee to exhaustively exercise all possible failure cases ...; thus it is not complete."
  - study 的 threats 未单列（见上）。§4.5 开头承认终极方案（完全自治的应用）"may not be realized in a short term"。
- tables-figures:
  - Figure 1（引言，p.2）：同一个商用 PostgreSQL operator 的三个 failover 失败 (a)(b)(c)，每个违反一个不同的 precondition——用"同一处代码被修三次"作为动机例子。
  - Figure 2（§2.1）：operator 的四维交互示意图，带圈数字 1–4 对应正文的四段说明，后文的 Table 3 列头、Finding 3 都复用这套编号。
  - Table 1（§2.2）：现有工作一览（Tool / Scope / Mechanism），按三类分组，标题直接写出 gap。
  - Table 2（§3.1）：13 个被研究的 operator（Application / Dev. / Stars / LOC / # Cases）。
  - Figure 3（§3.2）：两个饼图——(a) 412 个 failure 的 root-cause location；(b) 215 个 interaction failure 的 consequence。
  - Table 3（§3.2）：每个 operator × 四种交互类型的 failure 数，末行给总数与百分比（91 / 65 / 9 / 50）。
  - Table 4（§4）：operator-application failure 的四种 pattern（Pattern / Description / Fail. # (%)），description 里直接指向 Figure 4 的对应子图。
  - Figure 4（§4.1，跨栏）：六个真实例子 (a)–(f) 的小型时序/状态图，每个子图标题是 "pattern 名. 一句话描述 [issue 引用]"——每个 pattern 至少一个图例。
  - Table 5（§4.1）：被违反的四类 operation semantics（Configuration 21 / Ordering 18 / Precondition 11 / Environment 8）。
  - Table 6（§5.1.1）：failure pattern -> operation command -> fault 的测试策略表（study 到工具的映射表）。
  - Table 7（§5.2）：新 bug 的 operator × pattern 计数矩阵（共 86）。
  - Figure 5、Figure 6（附录 A.2）：`galera.sst` 属性值合成流程；LLM prompt 原文。
  - Table 8（附录 B.1）：每个 operator 的 # Prop. / # Config / # Tests / # Faults / Time (hrs)。
  - 没有任何性能曲线图、覆盖率图或与 baseline 的对比图。
- page-budget:（正文 12 页，USENIX 双栏；参考文献约 5 页；附录约 3 页；全文 20 页）
  - Abstract + §1 Introduction（含 Figure 1、contributions 列表）：约 1.75 页
  - §2 Background（2.1 Interactions、2.2 Existing Efforts，含 Figure 2、Table 1）：约 1.1 页
  - §3 Methodology and General Findings（含 Table 2、Figure 3、Table 3，Finding 1–3）：约 1.6 页
  - §4 Failures of Managing Applications（Finding 4–12，含 Table 4、Figure 4、Table 5）：约 4.25 页，其中 §4.1 Operation Semantic Violations 约 2 页，§4.2–§4.4 约 1.2 页，§4.5 Discussion（management interface、formal model、testing 需求）约 1 页
  - §5 Testing Operator-Application Interactions：约 2.65 页，其中 §5.1 Implementation of OAT 约 1.3 页，§5.2 Experiment Setup 约 0.25 页，§5.3 Results and Experience（Finding 13–16）约 1.1 页
  - §6 Related Work：约 0.5 页；§7 Concluding Remarks + Ack：约 0.15 页
  - 也就是 study（§3+§4）约 5.85 页，占正文近一半；工具 + 评估合计不到 3 页；工具设计细节（A.1–A.5，约 2.2 页）和成本/误报（B.1–B.2，约 0.7 页）全在附录。
- structure: 1 Introduction (~14%) / 2 Background (~9%) / 3 Methodology and General Findings (~13%) / 4 Failures of Managing Applications (~35%，含 4.5 Discussion ~8%) / 5 Testing Operator-Application Interactions (~22%) / 6 Related Work (~4%) / 7 Concluding Remarks (~1%)；另有 References、Appendix A（More Details of OAT）、Appendix B（More Details on OAT Evaluation）。
- borrow:
  1. **漏斗 + trigger 统计 + 策略表**三件套：先用一张"现有工具"表立 gap，再把 study 逐层收窄到被忽视的最大类别，最后用两条 trigger-condition finding（"X% must be triggered by ..."，"Y% need ..."）直接写成 "the tool must ..." 的两条需求，并用一张 pattern -> 输入 -> fault 的策略表把分类法原样变成测试策略；评估的 bug 表再用同一套列。对我们的链路研究可直接照搬：层间交互类型 -> 最大类别 -> pattern -> trigger 统计 -> 策略表。
  2. Finding 连续编号贯穿到评估（工具结果也写成 Finding，并包含"62.8% 的新 bug 不在 study 的 code-level pattern 里"这种反过来检验 study 的结论），以及"无文档语义"这类副产品计数（"13 undocumented management operation semantics"）作为额外贡献。
  3. 反面教训（审稿时可能被问、我们应补上）：没有 baseline 对比、没有 ablation、没有 threats-to-validity、"no false alarm" 靠把 710 个 alarm 归为 misoperation vulnerability 得出；我们若走同一路线，应至少给出对现有工具的实测对比或可检出性分析，以及采样偏差说明。

---

### One-Size-Fits-None: Understanding and Enhancing Slow-Fault Tolerance in Modern Distributed Systems
- cite: Ruiming Lu et al., NSDI 2025, https://www.usenix.org/system/files/nsdi25-lu.pdf
- depth: full（正文 §1–§8；附录 A–G 未读）
- type: study+tool（实验测量型 study，不是 issue study；工具是一个约 400 行的库 ADR）
- claim: 分布式软件对 fail-slow 硬件故障的容忍特性一直没有被系统刻画；通过对 6 个系统做系统化的 slow-fault 注入测量，发现影响高度"动态且敏感"（workload、severity、位置、资源稍变结果就剧变），而现有处理机制全靠静态、过于保守的阈值；用自适应阈值库 ADR 替换静态阈值可把性能退化平均降低 65%。
- study:
  - 数据源不是 bug 报告，而是自己搭的 fault-injection 测试管线（Figure 1：init / warm-up / slow-fault injection / recovery 四阶段）在 6 个系统（Cassandra 4.0.10、HBase 2.5.6、HDFS 3.3.6、etcd 3.5.10、CRDB 23.1.11、Kafka 3.5.0）上的测量；Table 1 给出系统、语言、版本、benchmark。选择理由："representative and widely deployed"，"latest stable versions at the time of our study"。
  - 故障空间按 attribute 定义（Severity / Location / Duration），每个取值都引用已有的生产环境实测研究来辩护（例如丢包率档位引用 Azure、NetApp/Twitter、ISP 的数据；单节点注入引用 Alibaba 248K SSD、Nutanix 39K 节点的统计说明 fail-slow 是独立稀有事件）。
  - 度量：performance degradation = (avg_normal − avg_slow)/avg_normal；每个实验重复 50 次并给 95% 置信区间；主要 finding 又在 10、20 节点集群上复验（附录 B）。
  - 第二部分 study 是"现有实践"审视（§4）：读 6 个系统的代码，整理 slowness detection（Table 3：每个系统的静态阈值，WT/WC/FT）、四种 mitigation 机制、以及测试方式（全是用 sleep 的 unit test）。第三部分（§5）把三个 SOTA 方案（Perseus、IASO、Copilot）重新实现/重跑，证明它们也受静态配置限制。
  - Finding 写法：加粗 "Finding N." 一句话（通常带一个最醒目的数字），后跟解释段，再跟加粗 "Implication."（不是每条都有）。共 15 条，小节标题全部是问句（"How Systems React to Varying Slow Faults?"、"Do Resource Limits Amplify Slow Faults?"、"Does Tuning Configurations Help?"、"Can Tail Latency Capture Slow Faults?"）。
  - 有效性处理：用"引用生产数据论证故障模型""重复 50 次""更大集群复验""使用默认配置以避免 overfitting"来回应，但没有单独的 threats 小节。
- study->design: 用一个"unifying theme"句把 15 条 finding 归结为一个设计原则："slow faults not only are non-binary but also have highly dynamic and sensitive impacts ... developers' existing efforts only try to address the non-binary nature but miss the dynamic and sensitive characteristics"。设计节用一句话逐条回指 study 小节："ADR is directly motivated by the takeaways from our study. It replaces static timeouts (§4.1) with percentile-based detection to adapt to varying slow faults (§3.1), deploying environment (§3.2), workloads and danger zones (§3.3). Since percentile-based monitoring like tail latency can be diluted by normal records (§3.5), ADR analyzes how frequently the tracing variables get updated ..."。Finding/Implication 的原文样式："Finding 5. Scaling up resources improves normal performance but paradoxically exacerbates the impact of slow faults." / "Implication. More hardware resources do not equate to better fault resilience. ..."
- design: 一个核心想法（同时监控 traced variable 的 value 与 update frequency，用滑动窗口 p99 作自适应阈值，用频率变化区分 workload 变化与 slow fault）；四个设计目标编号列出（ease of use / accurate and fast detection / low overhead / robustness）；有 overview 图（Figure 9）和三步流程（Update value / Update frequency / Check fatal）；有 diff 形式的代码例子（Figure 10：HBase 里把 `timeInNanos > slowSyncNs` 换成 `ADR.isWarn(...)`）；无形式化。设计前先有 §6.1 "Limitations of Existing Solutions"。
- eval: 评估目标以三个问题给出："(1) can ADR effectively detect and mitigate slow faults of varying severity? (2) is ADR robust to different and dynamic workloads? (3) what is the overhead of ADR at runtime?"。集成到 HBase 和 CRDB（Java 与 Go 各约 400 行；HBase 中 57 个候选变量里 9 个适用）。Baseline：vanilla、三组"对各自故障最优"的静态阈值 Static-1/2/3（Table 4）、IASO-RB / IASO-SD。指标：degradation、time to detect（1.3 s / 0.9 s）、overhead（平均 2.8%）。结果例：100 ms 延迟下 HBase 退化从 97% 降到 32%。不是找 bug 的论文，没有 bug 计数。
- limits: §6.2 末尾加粗 "Limitations." 一段，三条（启动阶段的 slow fault 检测不到；workload 切换瞬间可能误判；假设开发者知道该在哪里检查）。
- structure: 1 Intro (~11%) / 2 Methodology (~13%) / 3 Nuanced Slow-Fault Tolerance, Finding 1–9 (~30%) / 4 Current Practices, Finding 10–15 (~15%) / 5 State-of-the-Art Solutions (~9%) / 6 ADR 设计+评估 (~17%) / 7 Related (~4%) / 8 Conclusion (~1%)。study 占正文约 2/3。
- borrow:
  1. study 分三层递进——"现象测量 -> 现有系统内置机制为何无效 -> 学术 SOTA 为何也无效"，然后才给方案；其中"把现有系统的做法整理成一张表 + 一张共性逻辑图（Table 3 + Figure 7）"很适合我们描述各 serving frontend / SDK 的现有校验做法。
  2. 小节标题用问句、每条 Finding 配 Implication、并用一句 "unifying theme" 收束所有 finding 作为设计的唯一出发点。

### Push-Button Reliability Testing for Cloud-Backed Applications with Rainmaker
- cite: Yinfang Chen et al., NSDI 2023, https://www.usenix.org/system/files/nsdi23-chen-yinfang.pdf
- depth: full（§1–§8 全读）
- type: tool（带一个不含统计数字的 bug taxonomy 和一段对 SDK/服务行为不一致的定性分析；没有 issue 级 failure study）
- claim: 依赖云服务 REST API 的应用面对不透明后端与不稳定网络这一新的 fault model，而各云服务/SDK 在"返回什么错误、是否重试、是否向上传播"上没有标准且互不一致；即使只考虑**单次 REST 调用**上的 transient error，错误处理也会出严重问题。Rainmaker 在 HTTP 层按 4 条固定策略注入故障、复用现有测试套件与其断言作 oracle，做到"push-button"，在 11 个 .NET 应用里找到 73 个新 bug（55 confirmed、51 fixed）。
- study: 没有定量 study。动机部分（§2.2）是对 Azure / AWS 多个 SDK 的对比分析：Table 1 列出不同服务 SDK 的 retry policy（哪些 HTTP 状态码会重试、适用哪些 API、版本间差异），正文用具体例子说明三类不一致（未文档化的错误码；同一错误在不同服务用不同码；同厂商不同 SDK 对 404 一个抛异常一个吞掉）。§3 的 Bug Taxonomy 是一棵树（Figure 2）：No Error Handling / Buggy Error Handling ->（Throwing Unrelated Exceptions、Silent Semantic Violations、State Divergence），每类一小节，各配一个由工具自己发现的真实 bug 的代码+时序图（Figure 3/4/5）。taxonomy 的范围被明确限定："considers transient error(s) that occurred during one REST API call interaction ... It does not reason about multiple independent REST API calls."
- study->design: taxonomy -> 策略的映射用一张表完成：Table 2 "The mapping from the bug patterns and the error injection policies that can potentially expose each bug pattern"（四种 pattern × P1–P4）。原文句式："Rainmaker's fault injection policies are guided by a bug taxonomy we developed ..."；"Interestingly, we find that a small set of four policies (Figure 6) are sufficient to cover the taxonomized bug patterns, as shown in Table 2."
- design: 三个组件各自回答一个问题——fault injection policy（"what faults to inject" 与 "where ... to inject"，分别是 §4.2.1、§4.2.2，小节标题就是问句）、test oracle、diagnosis support。两个设计目标（effective：只注入 valid fault 且覆盖 taxonomy；efficient：少量 test run 达到高覆盖）。Figure 6 把 P1–P4 画成四个请求/响应箭头图；Table 3 定义四个 coverage metric C1–C4（以 SDK API 的 call site 为单位去重，C3 用 LP 求解）。关键工程点：HTTP proxy 看不到 call site，于是用动态插桩 + inheritable thread-local storage 把 call site 塞进 HTTP header。Oracle 两个：exception oracle（三个条件，核心是"测试失败的异常与注入的 fault **不一致**才报"，其直觉是"the fault was once handled ... but the handling is inappropriate"）与 assertion violation oracle；明确说 "the oracle is incomplete"。有明确的"不做什么"的设计决定（不编码 REST/SDK API 规约，因为规约"expensive to maintain and ... often incomplete and outdated"）。没有总体架构图，没有形式化。
- eval:
  - 三个问题（原文）："1) Can Rainmaker find new bugs in real-world cloud-backed applications? 2) Are Rainmaker's testing results trustworthy? 3) What is the tradeoff between running time and coverage?"，紧接着用三条 bullet 预告每个小节的答案。
  - 被测：11 个 .NET 应用（Table 4：使用的云服务、stars、LOC、被选中的测试数 2–420），6 种云服务；Azure 用 emulator，AWS 用真实服务。
  - Bug：73 new（29 no error handling、23 unrelated exception、4 silent semantic violation、17 state divergence），"reported 66 (out of 73)"，55 confirmed，51 fixed；Table 5 是应用 × pattern 矩阵；Table 6 是后果分类（每类一个带 issue 号的例子 + 计数）。
  - 去重方法写明：73 个 bug 对应 2,654 个 test failure，按"(a) 注入故障的 call site + (b) 应用命名空间内的异常栈或断言"聚类。
  - False positive：1.96%（52/2,654），并逐类解释 52 个误报的来源（10 个来自测试本身期待特定错误码，42 个来自 flaky 的小超时）；反向验证 oracle 的漏报：随机抽 100 个被 exception oracle 过滤掉的异常，"none of them indicates a bug"；若不过滤会多报 3.07 倍。
  - Ablation：Table 7 同时给出每条注入策略（P1 67 / P2 26 / P3 46 / P4 25）和每个 oracle（Exp-Unit 38 / Exp-Sys 29 / Assert 6）各自抓到的 bug 数，说明互补（"No policy detects all the bugs"）。
  - Baseline：只有"对所有 REST 调用穷举注入"这个自我基线（C4 平均减少 64.47% test run；Orleans 不去重要跑 588 天）；与随机注入的对比是用一个具体 bug 定性说明（某 call site 只占 900+ 请求中的 4 个）。没有与其他工具的实测对比。
  - 成本：Table 8，每个应用 0.57–212.77 machine hours。
- limits: 独立的 §6 "Discussion and Limitation"：依赖现有测试套件的充分性（Orleans 7,002 个测试里只有 155 个与云服务交互）、开销大、只考虑单次 REST 调用、bug 不一定好修、原型只支持 .NET。
- structure: 1 Intro (~13%) / 2 Background and Motivation (~15%) / 3 Bug Taxonomy (~14%) / 4 Rainmaker (~30%) / 5 Evaluation (~20%) / 6 Discussion and Limitation (~5%) / 7 Related (~5%) / 8 Concluding (~1%)。
- borrow:
  1. 与我们最接近的问题形态（应用 -> SDK -> 远端服务的 HTTP 层交互；SDK 行为"无标准、互不一致"作为根因）。可借：一张"各实现在同一行为上的差异对照表"（Table 1）作为动机；taxonomy 用工具自己找到的真实 bug 做图例；"pattern × 策略"映射表；以及"每条策略 / 每个 oracle 各抓到多少 bug"的双向 ablation 表。
  2. 误报评估的两面做法：报出的告警逐类解释 + 对被过滤掉的样本随机抽 100 个人工检查以估计漏报；以及把 test failure 聚类成 bug 的规则写明。

### UpFuzz: Detecting Data Format Incompatibility Bugs during Distributed Storage System Upgrade
- cite: Ke Han et al., NSDI 2026, https://www.usenix.org/system/files/nsdi26-han.pdf
- depth: full（§1–§10；附录 A–D 未读）
- type: tool（内嵌一个很小的 empirical study：12 个 DFI bug -> 35 条 property -> 模板 taxonomy）
- claim: 升级过程中的 data format incompatibility（DFI）bug 后果严重但升级操作极其昂贵，使 feedback fuzzing 的吞吐很低，而 branch coverage / 通用 state feedback 奖励不到真正相关的状态；UpFuzz 用"transitively persisted state（TPState）上的 data-format likely invariant + 版本间类定义 diff"作为反馈来挑选值得执行升级的测试，在 Cassandra / HBase / HDFS 最新稳定版中找到 15 个新 DFI bug（8 confirmed、3 fixed），其中 7 个只有开启该分析才能触发。
- study: 小型、服务于设计的 study（§5.2 内，约半页）："we sampled and studied 12 upgrade failures induced by DFI bugs across widely-deployed distributed systems, following the bug-collection methodology in [74] to collect bugs from 2018 to 2022"；对每个 case 把 bug-triggering 条件写成 TPState 上的谓词，得到 35 条 data format property，归纳成 6 类模板（Table 1：Boundary 8/23%、Special Value 13/37%、Equivalence 6/17%、Type 11/31%、Structural Conj 12/34%、Value Conj 4/11%；说明一条可属多类故总和超 100%）。坦承覆盖面："Note that our study cannot cover all possible data format properties"，并用"覆盖了通用 data description language 里几乎所有数据类型解析时检查的条件"（附录 D）来补强。问题的重要性不靠自己的 study，而是引用前作（DUPTester 的 study："accounting for almost two thirds of the distributed system upgrade failures"）加两起著名事故（2025 年 Google Cloud、2024 年 CrowdStrike）。
- study->design: 两层。(1) 一个真实 bug（Cassandra-13939）单独成节（§3 "A Real-World DFI Bug Example"），先讲 root cause，再用两个加粗小段 "Insufficiency of Coverage-Based Feedback." / "Insufficiency of State-Based Feedback." 说明现有反馈为何抓不到触发条件；(2) §4 用两条 "Observation" 引出方法，原文样式："Observation 1: Data format properties of persisted state that affect the deserialization process are typically preserved in their in-memory representations." 之后 "Our Approach. The observations inspire us to ..."。统计数字直接决定设计特性："structural conjunction is needed in 34% of our studied properties"。
- design: 三个以 "Selective" 开头的技术（Selective TPState Monitoring / Selective Property Inference / Selective Structural Conjunction），引言里用三个 bullet 各带小节号预告；每个设计小节开头用两个问句（"(1) how to identify TPStates, and (2) where to monitor TPStates"）。running example 贯穿全文（Cassandra-13939：Figure 3 触发测试、Figure 4 磁盘布局、Figure 5/6 新旧版本代码、Figure 7/8/9 属性与类定义 diff）。有 overview 图（Figure 2）和架构图（Figure 13，各阶段标注 LoC）。启发式参数给出具体值（优先级模型 P(N)=c·e^(−kN)、corpus 选择概率 70/20/10、upgrade skip 概率模型）。无形式化语义，算法细节放附录 C。
- eval:
  - RQ（原文）："(1) Bug detection: whether exploration of incompatibility-related format properties enables efficient detection of DFI bugs, (2) State exploration: how well our technique explores incompatibility related states and properties, as well as (3) Runtime overhead and false positive rate."
  - 被测：Cassandra、HDFS、HBase 的多个稳定版本之间的 full-stop upgrade。
  - Bug：15 个新 DFI bug（8 confirmed、3 fixed）；另有 23 个其他新 bug（7 个发生在升级过程、16 个单版本），放附录 B；合计 38 个未知 bug、18 confirmed。并用"这些系统平均每年只报告 1–2 个 DFI bug"来给 15 这个数字定标。
  - Table 2 是全文核心表：每个 bug 一行（Bug Id / Summary / Consequence / Status F/C/R / 在 7 种配置下的平均触发时间）——**bug 清单表与 ablation 表合二为一**。配置为 DUPTester、Base、Base+S、DF、DF+S、DF+VD、DF+VD+S（三个设计决策点各一个开关）；每个配置跑 24 小时、重复 3 次；× 表示 24 小时内未触发，* 表示不能稳定触发。
  - Baseline：DUPTester（SOTA 升级测试工具）与自己实现的"传统 coverage feedback"基线（脚注说明因 AFL / Syzkaller 不适用于分布式系统，所以自己从头实现，并列出采用的 SOTA 技术以示公平）。
  - "Findings." 段三条：全开最好（加速 73% 的 DFI bug）；47% 的 bug 只有用该技术才能检出；upgrade skip 只有在 TPState 分析引导下才有益。还诚实地写了基线更快的 case（"Bug #1: Reason for slowdown"）以及 DUPTester 的互补性。
  - 已知 bug 复现：Table 3 对 study 中的 10 个历史 DFI bug 做同样的 ablation（"2 out of 12 are not evaluated due to deprecated dependencies"）。
  - State exploration：Figure 14 三个系统上 distinct violation 随时间曲线；平均多 10.9%，达到同等数量快 4.7×。
  - Overhead：Table 4（启动 <12%，命令执行最高 23%）。False positive："typically below 1%"，解释来源（非确定性输出、版本相关的输出格式）及归一化缓解。
  - 另有 §7.5 "Applying UPFUZZ to New Systems"（"takes a graduate student two weeks"）。
- limits: 独立的 §8 "Limitations and Future Work"，只有一段（只测 full-stop upgrade、小集群，不含 rolling upgrade / 后台任务）。
- structure: 1 Intro (~17%) / 2 Background (~8%) / 3 Real-World DFI Bug Example (~12%) / 4 Motivation (~8%) / 5 TPState Analysis (~27%) / 6 Architecture and Implementation (~6%) / 7 Evaluation (~20%) / 8 Limitations (~1%) / 9 Related (~5%) / 10 Conclusion (~1%)。
- borrow:
  1. "每个新 bug 一行 × 每种配置的触发时间"的合并表（Table 2），加上对历史 bug 的同构复现表（Table 3）——同时回答"找到了什么""每个设计点值多少""能否复现已知 bug"。
  2. 用一个真实 bug 单独成节做 running example，并显式写出"为什么现有两类反馈都抓不到它"；以及用"该类 bug 的年均报告量"为新 bug 数量定标的写法。

### Themis: Detecting Distributed Concurrency Bugs through RPC-Driven Race-Directed Test Generation and Fuzzing
- cite: Hongchen Cao et al., NSDI 2026, https://www.usenix.org/system/files/nsdi26-cao.pdf
- depth: full（§1–§7；Table 4 的 bug 清单只看了一部分行；附录 A.1–A.8 未读）
- type: tool
- claim: 现有 distributed concurrency bug 检测全是动态方法，覆盖受限于手写 workload / 现有测试；Themis 采用 "LLM + guidance + checking"：先用静态分析（对"任意一对 public interface 可并发"做保守假设）找 RPC 相关的 race 候选，再让 LLM 生成能建立系统状态的 test harness，最后用 directed fuzzing 调参数并操纵 interleaving 来确认，8 个系统上检出 204 个 violation（198 新）对应 58 个 bug（52 新）。
- study: none。问题重要性靠一起事故（2025 年 10 月 DynamoDB 14 小时故障，带损失估计）和引用前人研究；七种 error pattern 是 "Building on prior work ... and our observed violations" 定义的，没有统计。
- study->design: 不适用。设计动机靠"现有方法的结构性缺陷"推演（动态 -> 覆盖低；静态 -> 误报多；LLM 一次性生成 -> 幻觉且过不了复杂路径条件），核心 insight 原文："distributed concurrency bugs cannot be reliably detected or exposed by one-shot or unguided test generation using an LLM alone. Instead, they require iteratively transforming potential races into concrete failing executions under strong structural guidance."
- design: 三个模块（static RPC-driven race detection / LLM-based holistic test generation / staged parameter fuzzing and interleaving exploration），overview 图（Figure 2）；§1.1 用一个由本工具发现并被确认的新 bug（MapReduce-7507）做 motivating example，带代码、生成的测试、以及"LLM 给的粗参数只能走到哪一行"的图，随后逐模块讲这个例子如何被处理。形式化：Table 1 符号表 + Table 2 五条 violation analysis rule（附录有 completeness proof）；7 个 error pattern（EO/EA 显式，NP/OB/UR/MR/TO 隐式）。LLM 部分写明 generation-repair workflow 及阈值（repair 上限 8 次、5 轮重启、失败后才把现有 test suite 加进 prompt）、prompt 由 instruction + context 两部分构成（全文在附录）。Fuzzing 分三阶段（到达 racy access -> 探索 interleaving -> 以 symptom 语句为目标继续 fuzz），并把隐式错误条件插桩成显式分支作为 fuzz 目标。每个阶段都说明它**剪掉哪类 false positive**（静态阶段故意过近似，把去误报的责任交给后续阶段）。
- eval:
  - 没有编号 RQ；按 "Detection Results" / "Module-Specific Result Analysis" / "LLM-Only and Prompt Variants Study" / "Discussion of False Negatives" 组织，并先用三个加粗段定义度量口径："Measurement of New Bug Discovery"、"New Bug Confirmation"、"Known Bug Detection"。
  - 被测：8 个系统的最新 release（Alluxio、Hadoop Common、HBase、HDFS、Hive、MapReduce、Tez、YARN），覆盖 4 种 RPC 框架；LLM 为 Claude-4；fuzz 预算 30 分钟。
  - 计数口径明确区分 violation 与 bug："the number of bugs counts groups of violations that could be fixed by the same patch"（例如 Yarn-11846 一个 bug 合并了 36 个 UR violation）。204 violations / 58 bugs，其中 52 个新 bug 全部上报，**只有 6 个被确认**；对未确认的 bug 用两条理由自证有效：(1) 能通过 public interface 在可行 interleaving 下触发并产生可观察症状；(2) 人工查注释/文档/手册确认用户不被要求自行保证顺序或原子性。
  - Table 3（系统 × 7 种 pattern 的 violation 数）、Table 4（58 个 bug 的清单：Bug ID / Pattern / #Vio，已确认的加粗）。
  - 已知 bug：从前人研究筛出 6 个（说明排除了 state-machine 类），全部检出。
  - Baseline：没有实测对比——"Because DCatch and CloudRaid are not open source, we cannot apply them to the latest versions"。替代的是与"LLM-only"设计的三组对照（§6.3）：LLM 直接在整个代码库找 bug（zero-shot / few-shot，一个都找不到）；prompt 变体（10 个随机 violation 上，无结构化指令 1/10，全代码库上下文 9/10 但 token 约 4 倍）；LLM 代替 fuzzer 调参（成功率 20%，平均 324K token）。
  - 漏斗式逐阶段数字（很细）：685 个 violation tuple -> error pattern 匹配后 239 个 -> 228 个生成出可运行测试 -> Stage I 剪 17（12 真阴性 + 5 假阴性）-> Stage II 暴露 167、剪 2 -> Stage III 暴露 37、剪 5 -> 204。每一步的被剪样本都做了人工归因。
  - 成本：静态分析平均 34.6 分钟/系统，测试生成 10.2 分钟/violation，fuzz 6.1 分钟/violation，487K token/violation。
- limits: 没有独立的 limitations 节；§6.4 "Discussion of False Negatives"（"No tool is perfect."；不覆盖 hang 与 silent failure；LLM 幻觉导致的假阴性；跨系统依赖留作 future work）。
- structure: 1 Intro（含 1.1 Motivating Example、1.2 Contributions）(~23%) / 2 Related Work（放在前面）(~6%) / 3 Static Race Detection (~28%) / 4 LLM-Based Test Generation (~8%) / 5 Staged Fuzzing (~14%) / 6 Evaluation (~20%) / 7 Conclusion (~1%)。
- borrow:
  1. 多阶段管线的"漏斗数字 + 每阶段被剪样本的人工归因（真阴性 / 假阴性 / 误报各多少、为什么）"写法；以及 violation 与 bug 的计数口径定义（按"同一 patch 可修"合并）。
  2. 用了 LLM 的系统如何自证设计必要性：LLM-only、prompt 变体、LLM 代替传统组件三组对照，各给成功率和 token 成本。反面提示：52 个新 bug 仅 6 个确认，论文不得不写一段"未确认 bug 的有效性论证"——我们应尽量争取更高确认率，或提前准备同类论证。

### Efficient Exposure of Partial Failure Bugs in Distributed Systems with Inferred Abstract States（Legolas）
- cite: Haoze Wu et al., NSDI 2024, https://www.usenix.org/system/files/nsdi24-wu-haoze.pdf
- depth: partial（全读：Abstract、§1 Introduction、§2 Overview、§3 Injection Points、§5 Testing Experiment、§6–§8 实现/评估/局限；§4 Abstract State 的推断算法与 bsrr 算法只读了开头，§9 Related 未读）
- type: tool
- claim: 导致 partial service failure 的 bug 只在"微妙的故障 + 罕见的时机"下触发，现有 fault injection（外部注入节点级故障或随机注入）既模拟不了系统内部特有的故障，也无法在海量注入点中高效选择；Legolas 用静态分析在系统内部语句级插桩注入，并自动推断"abstract state"来给注入点分组，用 budgeted-state-round-robin（bsrr）策略决定何时注入，在 6 个系统最新版本上找到 20 个新 partial-failure bug。
- study: none（没有自己的 failure study；动机来自真实生产事故例子——Figure 1 的 ZooKeeper 事故——和引用的 partial failure / gray failure 研究；Figure 2 用一张"每秒有上百到上千个可注入操作"的测量图来量化搜索空间）。
- study->design: 不适用。设计由一个 insight 驱动，原文："Our insight is that production bugs occur in unusual conditions—otherwise, existing testing likely has exposed it."；引言把目标 bug 的三个特征逐条列出（"First, ... Second, ... Third, ..."），每个特征对应一个设计要求（症状是部分失效 -> 需要专门 checker；触发条件是微妙故障 -> 需要系统内精细注入；需要挑时机地点 -> 需要 state 引导）。
- design: 两个关键想法（in-situ、语句级的故障注入插桩；自动推断的 abstract state + bsrr 决策算法）。有 workflow 图（Figure 3，带圈编号 1–5 与正文逐一对应）、插桩 hook 的代码例子、running example（Figure 1 的 ZooKeeper 事故贯穿）。§2 开头有明确的 "Scope." 段，用符号定义何为 partial failure（部分服务 R_f ⊂ R 失去 safety/liveness）。对"无效注入"问题有专门分析（给内存流注入 IOException 是不可能场景）。三个通用 failure checker（crash / client / log），client checker 用"差异可观测性"三条规则。每个设计选择都解释了为什么不选替代方案（例如为何一次 trial 只注入一个故障）。
- eval:
  - 四个问题（原文）："(1) does Legolas work on large distributed systems? (2) can Legolas expose new complex fault-triggered bugs? (3) does the abstract states Legolas infers significantly help the fault injection efficacy? (4) how does Legolas using the bsrr policy compare to other policies and state-of-the-art solutions?"；并有一段 "Measure." 说明为何以新 bug 为核心度量（"finding new bugs in their latest releases is not an easy task"）。
  - 被测：ZooKeeper、HDFS、Kafka、Cassandra、HBase、Flink 的近期稳定版；每个系统 2000 个 trial，实验时间 2.7–54.6 小时。
  - Bug：20 个新 bug，全部导致 partial failure；上报后 "Four reports are marked as critical, fourteen as major, and two as normal. Eleven reports have been explicitly confirmed"；还报告了讨论热度（"a median of 21 comments and a maximum of 42 comments"）和影响（促使 ZooKeeper 开发者采用 fault injection 测试）。bug 清单在附录 Table 8；正文有 2 个 case study（HDFS-15925、HDFS-15869），其中一个带代码图。
  - Ablation（"This paper's thesis is that ..." 开头）：在这 20 个新 bug 上比较决策策略——exhaustive 1 个、random 3 个（中位 208 分钟）、new-state-only 8 个、bsrr 20 个（中位 58.2 分钟）。
  - Baseline 两组：研究原型（FATE 1 个、CrashTuner 4 个、CORDS 0 个——前两者不可直接比，作者把它们的核心思想重新实现为 Legolas 内的策略，并说明原因）；流行工具（CharybdeFS、tcconfig、byte-monkey，各取 moderate / mild 两档参数，均 0 个）。
  - 已知 bug：Jira 关键词匹配 -> 随机抽 50 -> 按定义筛出 11 个，全部复现并给出各自暴露时间（Table 4）。
  - 其他：静态分析统计（Table 2：类数、ASM、ASV、注入点数）并对 ZooKeeper 的 36 个 ASM / 226 个 ASV 做人工检查；静态分析耗时 8.9–77.6 秒；人工成本如实报告（"takes a graduate student author one to two weeks per system to examine the testing results"）；false positive 区分两类来源（无效注入——用 Table 6 展示分析前后数量；checker 误判——明说 "Our current checkers are basic"，并给出 bug 确认流程）。
- limits: §8 "Discussion and Limitations"（ASV 推断粒度较粗；workload 规模小；单故障；不控制线程调度等非确定性）。
- structure: 1 Intro (~15%) / 2 Overview (~8%) / 3 Injection Points (~8%) / 4 Abstract State Guided Fault Injection (~25%) / 5 Testing Experiment (~8%) / 6 Implementation (~2%) / 7 Evaluation (~27%) / 8 Discussion and Limitations (~3%) / 9 Related (~4%)。
- borrow:
  1. "在本工具找到的新 bug 集合上"对比各策略与各 baseline（每个 baseline 找到几个、花多久），并对无法直接运行的 baseline 说明如何公平地重实现其核心思想；流行的工业工具也作为一组 baseline。
  2. 报告 bug 质量的多维证据：严重级别分布、明确确认数、讨论评论数、对上游实践的影响；以及把误报按来源拆成"输入无效"与"oracle 误判"两类分别讨论。

### MeshTest: End-to-End Testing for Service Mesh Traffic Management
- cite: Naiqian Zheng et al., NSDI 2025, https://www.usenix.org/system/files/nsdi25-zheng-naiqian.pdf
- depth: partial（读了 Abstract、§1 Introduction、§2.2 Testing Service Mesh Systems、§2.3 Challenges、§5 Evaluation 全部、§6 Discussion；§3 Overview 与 §4 Design 的技术细节、§7 Related 未读）
- type: tool
- claim: service mesh 的 traffic management 由多个需要精心"编排"才能连成端到端 service flow 的配置资源组成，现有项目几乎只有 unit test；MeshTest 以 service flow 为中心建模，自动生成具有端到端语义的输入配置（Service Flow Exploration + body filling），并用形式化方法（CFG 模型 + symbolic execution）生成真实请求作为 oracle，在 Istio 与 Linkerd 中找到 23 个新 bug（19 confirmed、10 fixed）。
- study: none。动机里有一个小的现状量化（§2.2 "The lack of existing end-to-end tests"）："Istio has 10891 unit tests ... However, it only has 168 end-to-end tests and 217 assertions"；Linkerd 只有 31 个简单的 end-to-end test。
- study->design: 不适用。gap 论证分两段加粗小标题："The lack of existing end-to-end tests." 与 "Difficulties on applying existing techniques."，后者逐个点名 fuzzing、symbolic execution、以及最近的 Kubernetes controller/operator 测试工作（Sieve、Acto）为何不适用（"these works rely on the state-centric property of Kubernetes, while service mesh traffic management is service flow centric"）。然后 §2.3 把目标写成 "(1) ... (2) ..." 两条并对应 "Challenge 1: End-to-end input generation." / "Challenge 2: Oracle for complex end-to-end inputs."。
- design: 两个挑战 -> 两个组件（input generator、Service Mesh Oracle）-> 四个阶段（service flow exploration / service flow filling / fine-grained service flow modeling / service flow execution），workflow 图（Figure 4）用颜色区分"人工部分 / 自动部分 / 系统输入输出"。引言里用工具发现的真实 bug 做开篇例子（Figure 2），并用"好编排 vs 坏编排"的配置片段对比图（Figure 3）解释为什么随机生成的输入不是端到端的。oracle 基于按文档手写的 service flow CFG 模型。实现约 8,300 行。
- eval:
  - 没有 RQ；评估开头用四条 bullet 概括结果（新 bug、coverage、efficiency、false positive），再分 5.1–5.4。
  - 被测：Istio 1.19–1.21 / dev、Linkerd 2.14 / dev。
  - Bug：23 new，19 confirmed，10 fixed。Table 1 是完整 bug 清单（Index + issue 引用 / Implementation 版本 / 一句话描述 / Status = Fixed / Confirmed / Reported），标题强调 "All bugs are newly discovered in supported versions or main branch ... All bugs had escaped from existing test suites."；Table 2 按阶段分类（entrance / routing / dispatching / internal / others）并逐类给一个带图的例子。主动解释了为什么大多数 bug 在 Istio 而不在 Linkerd（功能更复杂 + 自己对 Istio 建模更细）。
  - Coverage：声称对"单资源功能 + 资源两两交互"的功能覆盖 100%；代码覆盖如实给出绝对值与增量（单独 41.2% / 32.2%；与现有测试合并后 74.1% -> 78.8%、73.1% -> 77.0%；资源交互相关 70.9% -> 79.4%）。
  - Efficiency：每秒生成 2,500 个 test case，每个 case 平均 29 个请求、15 秒内检查完；Table 3 分解 oracle 各步耗时（99% 以上花在环境设置与请求收发）。
  - False positive："reports no false positives"，但前提写明——"under the assumptions of Service Mesh Oracle correctness"；说明模型是"跑测试 -> 判断违例来自被测系统还是模型 -> 修模型"迭代出来的，两个系统各不到两人周。
  - Baseline：**没有对比实验**，没有 ablation。
- limits: §6 Discussion 的 "Limitations and future work." 与 "Generality." 两段：不完备、依赖领域知识（邻接矩阵、CFG 模型）、结果 soundness 依赖模型正确性、不测性能/安全/拓扑/状态 reconciliation；推广到其他 mesh 需要重新建模，"inevitable due to the absence of a standard for service mesh systems"。
- structure: 1 Intro (~17%) / 2 Background and Motivation (~13%) / 3 Overview (~10%) / 4 Design and Implementation (~30%) / 5 Evaluation (~20%) / 6 Discussion (~3%) / 7 Related (~5%) / 8 Conclusion (~2%)。
- borrow:
  1. 完整的逐 bug 清单表（版本范围 + 一句话描述 + 状态），以及"现有项目 unit test 数 vs end-to-end test 数 / assertion 数"这种一行就能立住动机的现状数字——我们可以对各 agent framework / serving frontend 统计同类数字。
  2. 当 oracle 依赖手写模型时如何交代误报：明确前提、描述模型的迭代修正过程与人力成本。反面：没有 baseline / ablation，覆盖率增量很小，这类弱点我们应避免。

### SCALE: Automatically Finding RFC Compliance Bugs in DNS Nameservers（工具名 FERRET）
- cite: Siva Kesava Reddy Kakarla et al., NSDI 2022, https://www.usenix.org/system/files/nsdi22-paper-kakarla.pdf
- depth: partial（读了 Abstract、§1 Introduction、§3.1 SCALE Approach、§4 System Overview 后半、§5 Results 的 5.1–5.4 大部分；§2 的 DNS 背景与动机例子、§3.2–§3.6 模型细节、§6 Discussion、§7 Related 未读）
- type: tool
- claim: DNS nameserver 的测试输入是"zone file + query"的联合结构，fuzzing 过不了语义约束、symbolic execution 路径爆炸；SCALE 把 RFC 写成可执行的形式模型（Zen），对**模型**做 symbolic execution 来联合生成小规模的 zone file 与 query，再对 8 个实现做 differential testing，12.6K 个测试里 65% 出现实现间分歧，最终确认 30 个新 bug（20 个已修），含一个 BIND 高危 CVE。
- study: none（没有 bug study；但有一个支撑方法论的实验性论证——"small-scope property"）。
- study->design: 不适用。核心 insight 原文："we can use the existing RFCs to define a model of the logical behaviors of the DNS resolution process and then use this model to guide test generation"；并解释为何覆盖模型行为就能覆盖实现行为（"since they have the same goal, namely to implement the RFCs"）。Figure 1 用三联图对比 fuzzing / symbolic execution / SCALE 能到达的实现路径。
- design: 一个关键想法（对规约模型而非实现做符号执行）+ differential testing + 基于模型路径的 fingerprint 去重。三个要点：(1) 有界小输入（域名长度与记录数 ≤ 4），并承诺用实验验证 small-scope property；(2) compositional：只测单个 nameserver，并论证 DNS nameserver 无状态所以不会引入 false positive；(3) 除 valid zone file 外，还利用模型里的 well-formedness 条件系统地生成"恰好违反一条条件"的 invalid zone file。fingerprint = (模型决策树的叶子 case, 各实现响应的分组)；响应等价的判定规则写明（比较 flags、return code、answer、additional；authority 只在 answer 为空时比较）。有架构图（Figure 2）。
- eval:
  - 没有 RQ；§5 Results 分为 valid zone file、invalid zone file、example bugs、small-scope property validation 四小节。
  - 被测：8 个开源实现（BIND、PowerDNS、NSD、Knot、CoreDNS、YADIFA、TrustDNS、MaraDNS），"cloned the implementations' code as of October 1st, 2020"；Table 3 给语言与定位。
  - 漏斗：12,673 个 valid test（约 6 小时生成，每个 test 约 10 秒）-> 8,240 个出现多于一组响应 -> 76 个 fingerprint（"a reduction of more than two orders of magnitude"）-> 人工检查（≤4 个 test 的 fingerprint 全看，其余随机抽样）-> 24 个 bug；900 个 invalid zone file（每条条件 100 个）-> 573 个被多于一个实现接受 -> 6 个额外 bug。合计 30 个，"All of these have been confirmed as actual bugs (no false positives)"，20 个已修。
  - 诚实说明 fingerprint 既会 over-count 也会 under-count bug 数，所以最终数字来自人工归并。
  - Table 4 按模型 case 列 #Tests / #Failing / #Fingerprints；Table 6 是按实现分组的完整 bug 清单（描述 + issue 引用 / Bug Type / Status：已确认、已修复），并标注哪些只能靠 invalid zone file 发现。
  - Case study：若干 "Bug #N" 例子，给出最小触发输入（zone file + query）和开发者回复原文；其中一个例子展示了多数实现一致但其实多数都错的情形（differential testing 的少数派反而正确）。安全漏洞走了 responsible disclosure（CVE-2021-25215）。
  - 方法假设验证：Table 7 对 n = 2,3,4 给出路径数、测试数、fingerprint 数、bug 数，并抽样 n = 5 的路径没有发现新错误。
  - Baseline：没有与其他工具的实测对比（称是第一个此类方法）。
- limits: 在 §6 Discussion（未细读）；正文中自述的限制包括有界输入、只测 authoritative nameserver 的单机行为。
- structure: 1 Intro (~14%) / 2 Background And Motivation（含两个真实 bug 例子）(~17%) / 3 Methodology (~22%) / 4 System Overview (~7%) / 5 Results (~27%) / 6 Discussion (~5%) / 7 Related (~6%) / 8 Conclusion (~2%)。
- borrow:
  1. differential testing 的结果处理链：响应等价规则 -> 分组 -> fingerprint 去重 -> 人工归并，并报告每一级的数量与"会多算也会少算"的说明；这与我们跨 serving frontend / SDK 的差分测试直接对应。
  2. 用一张小表验证方法的关键假设（small-scope：n 增大时新 bug 数饱和）；以及引用开发者回复原文作为 bug 有效性和规约歧义的证据。

### MESSI: Behavioral Testing of BGP Implementations
- cite: Rathin Singha et al., NSDI 2024, https://www.usenix.org/system/files/nsdi24-singha.pdf
- depth: partial（读了 Abstract、§1 Introduction 大部分、§3.7 Implementation Testing、§4 Results 的 4.1–4.2 与 4.3 开头、§5 Limitations；§2 背景与动机 bug 例子、§3.1–§3.6 模型与 regex 生成算法、§6 Related 未读）
- type: tool
- claim: BGP 实现错误影响面极大但缺少自动化的行为测试；MESSI 把 SCALE（对 RFC 可执行模型做符号执行 + 黑盒差分）扩展到 BGP，解决三个新难点（协议有状态、配置像小程序且大量依赖正则、各厂商配置语言不同），生成约 15 万个测试，在 FRR、Quagga、GoBGP、Batfish 与一个闭源实现中找到 22 个 bug（8 个已修）。
- study: none。重要性用一条外部统计支撑（引用他人研究："36% of the significant and customer-impacting incidents in Microsoft's network are caused by software implementation bugs"）。
- study->design: 不适用。写法是"前作 + 新挑战"：先一段概述 SCALE，再 "The BGP setting introduces several new challenges for test generation. First, BGP is stateful ... Second, ... Third, ..."，随后 "First, we handle ... Second, we handle ... Finally/Third ..." 逐条对应解决方案（模块化分解；正则用枚举式组合生成 + 正/反例字符串并带自动机覆盖保证；厂商专属 translator）。
- design: 三个挑战对三个办法；BGP 被拆成四个模块（decision process、route filtering、route aggregation、dynamics），每个模块一个 Zen 模型。动态行为用"两个配置/路由相差单位距离且模型判定不同"的约束来生成。判定失败的规则是"实现的 RIB 与模型期望不同"（以模型为 oracle，而非纯多数表决）；失败测试按模型路径 tag 分桶，每桶人工看一个代表。
- eval:
  - 没有 RQ；§4 Results 按模块逐个报告。
  - 被测：FRR、Quagga、GoBGP、Batfish、Fastplane（闭源）、BIRD（Table 1 给语言与定位）。
  - Table 3 是"每模块一列"的统计表：Tests / Failed / Buckets / Bugs / Acked / Fixed；Table 2 是按实现分组的 bug 清单（一句话描述 + 状态 Fixed / Acked / Found）。
  - Bug：22 个；8 个已修。按模块：route filtering 142,916 个测试 -> 15 个 bug；dynamics -> 4 个；decision process 18 个测试 -> 1 个 bug + 4 个实现间差异；aggregation 128 个测试 -> 0 个。如实报告阴性结果并解释（BIRD 0 个 bug，因为其正则支持很初级、且配置变更时重启 daemon）。正则部分生成 4,686 个 regex、253,958 个测试。
  - 每个模块都把为可行性所加的输入约束逐条写明（prefix list 限 3 条、AS path / community list 限 1 条等）。
  - Case study：§2 与 §4.3 的 "Bug #N" 例子，给最小配置 + 路由。
  - Baseline：没有实测对比；没有 false positive 的定量数字（靠分桶后人工确认）。
- limits: 独立的 §5 Limitations：只管 RFC compliance，不含性能 bug 与内存类 bug；未覆盖 route reflector、confederation 等特性；模块化探索测不到多特性间的复杂交互；通过 CLI 配置路由器这一测试方式本身会影响能发现哪些 bug。
- structure: 1 Intro (~13%) / 2 Background & Motivation (~17%) / 3 Model Based Testing for BGP (~40%) / 4 Results (~17%) / 5 Limitations (~2%) / 6 Related (~6%) / 7 Future Work and Conclusion (~3%)。
- borrow:
  1. "把前作方法搬到新领域"的论文如何立贡献：明确列出新领域带来的 N 个新挑战并一一对应技术；我们若借鉴某个已有 pipeline，也应这样写。
  2. 按模块分列的统计表（tests / failed / buckets / bugs / acked / fixed），以及对"某模块或某实现 0 个 bug"的阴性结果给出解释。

### Collie: Finding Performance Anomalies in RDMA Subsystems
- cite: Xinhao Kong et al., NSDI 2022, https://www.usenix.org/system/files/nsdi22-paper-kong.pdf
- depth: partial（读了 Abstract、§1 Introduction、§2.2 Existing Approaches、§7.1–§7.2 与 §7.3 开头；§3–§6 的搜索空间、算法与实现细节、§8 Discussion、§9 Related 未读）
- type: tool（工业界：ByteDance 的生产经验）
- claim: RDMA 子系统（RNIC 与服务器其他硬件的组合）在厂商逐设备测试通过后仍会出现低吞吐、PFC pause frame storm 等性能异常，现有做法只测简单或已有的 workload；Collie 从开发者视角（verbs 抽象）构造 workload 搜索空间，用 simulated annealing 把性能与诊断 counter 推向极端值来找异常，并计算触发异常的 minimal feature set（MFS），在 8 个子系统上复现 3 个已知异常并发现 15 个新异常（厂商全部确认，7 个已修）。
- study: none（没有系统性 study；动机来自生产中遇到的三个异常的 bullet 列表，以及 §2.2 一个完整的"事后排查数周"的生产事故叙述）。
- study->design: 不适用。引言结构是"goal -> 第一个问题（如何形式化定义 anomaly）-> three challenges -> three ideas"，原文："Given this definition, we still need to address three challenges. The first challenge is ... The second challenge is ... The third challenge is ..."，然后 "Our first idea ... Our second idea ... Our third idea ..."。anomaly 被限定为两种可精确定义的情形（网络不拥塞时不应有 PFC pause frame；吞吐应只受 RNIC 规格的 bps/pps 限制）——即先把 oracle 收窄到可判定的定义。
- design: 三个想法（基于 verbs 的搜索空间；两类 counter 引导的 simulated annealing；MFS）；有系统 overview 图（Figure 2：workload generator / workload engine / anomaly monitor）。MFS 兼具两个作用：搜索时避开已知异常的邻域以去冗余，搜索后告诉应用开发者"打破哪个条件即可规避"。
- eval:
  - 标题是 "Evaluation and Experience"；没有 RQ。
  - 被测：8 个 RDMA 子系统（6 种 RNIC，NVIDIA Mellanox 与 Broadcom，25–200 Gbps）。
  - 结果：18 个异常（3 个已知 + 15 个新），"All of them are reported to our vendors and are acknowledged"，7 个通过固件升级或配置修复。Table 2 每个异常一行，列的是**触发条件的各维度**（RNIC、方向、transport、MTU、WQE、SGE、WQ depth、message pattern、QP 数）与症状——即 bug 表直接呈现 minimal trigger condition。
  - 与现有做法对比：用现有 workload generator（Perftest）精心调参只能复现 18 个中的 4 个，其余"outside the search space of existing approaches"。
  - 搜索效率 baseline：random（10 小时找到 7 个）、Bayesian Optimization（8 个，并分析了它为什么不行）、Collie（全部 13 个）；为公平起见给 BO 也加了 MFS。Ablation：只用性能 counter 的 Collie (Perf) 找到 13 个中的 11 个；有无 MFS 的对比（时间约减半）；Figure 6 用一个 counter 的取值轨迹解释"为什么把 counter 推高能找到异常"。
  - 两个 case study（Anomaly #4、#10）说明为何现有方法发现不了；§7.3 是把工具用于两个生产应用（RDMA RPC 库、分布式 ML 框架）设计与调试的经验。
- limits: §8 "Discussion and Future Work"（未细读；开头谈搜索空间主要集中在主机侧）。
- structure: 1 Intro (~12%) / 2 Background (~10%) / 3 Overview (~5%) / 4 Search Space and Workload Engine (~15%) / 5 Search for Performance Anomalies (~15%) / 6 Implementation (~4%) / 7 Evaluation and Experience (~25%) / 8 Discussion (~5%) / 9 Related (~6%) / 10 Conclusion (~2%)。
- borrow:
  1. bug 表按"触发条件的各维度"成列（minimal feature set），既证明 bug 需要多条件组合才能触发，也直接给出规避办法；我们的链路 bug 表可以按 framework / SDK / template / parser / streaming 等维度列触发条件。
  2. 先把"什么算 anomaly"收窄为可精确判定的定义再谈搜索；以及"现有工具精心调参也只能复现 N 个中的 M 个"这种对现有做法的可达性对比。

### Test Coverage for Network Configurations（NetCov）
- cite: Xieyang Xu et al., NSDI 2023, https://www.usenix.org/system/files/nsdi23-xu.pdf
- depth: partial（读了 Abstract、§1 Introduction、§6 Case Studies 的 6.1 大部分；§2–§5 的定义、IFG 模型与算法、§6.2 数据中心案例、§7 Performance、§8 与 data plane coverage 的对比、§9 Related 未读）
- type: tool（测试度量 / coverage 工具，不直接找 bug；选入是因为它是"测试质量如何度量"类论文在 NSDI 的代表）
- claim: 网络验证/测试工具已很强，但没人知道一个 test suite 到底测到了哪些配置行；NetCov 首次定义并计算 configuration coverage——用 information flow graph（IFG）建模配置元素对被测 data plane 元素的（非本地、非确定性的）贡献并惰性推断——发现 Bagpipe 为 Internet2 提出的三个测试只覆盖 26% 的配置行，按反馈再加三个测试可多覆盖 17%。
- study: none。动机用一次著名事故（Facebook 六小时宕机）说明"有自动化测试但 test suite 差"仍会出事，并指出现有工具 "have pushed the limits of what can be tested but left open the question of what needs to be tested"。
- study->design: 不适用。对最接近的前作（data plane coverage）的 gap 用一句可实证的断言立住："well-tested data plane does not imply well-tested configurations"，并预告 "We demonstrate this empirically via a scenario where testing all data plane elements leaves over half of configuration lines untested"（对应 §8 专门一节）。
- design: 一个核心模型（IFG：DAG，顶点是配置/数据面元素，边是贡献；非确定性贡献用 disjunctive node，引出 strong / weak coverage 之分）+ 一个可扩展性手段（惰性、按需物化 IFG，而非在数据面生成时主动追踪）。有形式化定义（§3.1 "Defining coverage"）与算法伪代码；§4.3 专门处理不确定性；§4.4 "Future Extensions"。实现 4,000 行 Python，基于 Batfish。
- eval:
  - 组织方式是 "Case Studies"（§6）+ "Performance Evaluation"（§7）+ "Comparison to Data Plane Coverage"（§8），没有 RQ、没有 bug 计数。
  - Case Study I（Internet2 骨干网：10 台 BGP 路由器、279 个外部 peer、96,672 行配置，其中 64,886 行纳入计算）：先交代数据局限与近似办法（没有真实 data plane state，用 RouteViews 近似，并说明 "a coarse approximation ... but it suffices to meet our goals"）；现有 test suite（Bagpipe 的三个测试）覆盖 26.1%，三个测试各自 0.6% / 0.9% / 24.7%；按设备（11.8%–40.5%）和按配置元素类型拆分；还发现 27.9% 的配置行是"dead code"。然后演示三轮 "Coverage-guided test development"（每轮：看报告发现缺口 -> 写新测试 -> 覆盖率提升），最终到 43%。
  - Case Study II：合成的数据中心网络（未读）。
  - 性能：最大网络上计算覆盖需 1.2 小时。
- limits: 分散在 §4.3（不确定性处理）、§4.4（Future Extensions）及案例里对数据近似的说明；没有独立 limitations 节（基于已读部分）。
- structure: 1 Intro (~12%) / 2 Background on Network Testing (~6%) / 3 Configuration Coverage: Overview (~12%) / 4 Design (~25%) / 5 Implementation (~4%) / 6 Case Studies (~20%) / 7 Performance Evaluation (~8%) / 8 Comparison to Data Plane Coverage (~5%) / 9 Related (~5%) / 10 Summary (~2%)。
- borrow:
  1. "现有 test suite 的覆盖缺口"作为一种证据形态：对真实项目现有测试量化"测到了什么 / 没测到什么"，再演示按反馈补测试的迭代过程；我们可对 agent framework / serving frontend 现有测试做同类"输入特征覆盖"统计来支撑 gap。
  2. 当评估用的是近似数据时，先正面说明近似方式及为何足以支撑结论。

### Smart Casual Verification of the Confidential Consortium Framework
- cite: Heidi Howard et al.（Microsoft），NSDI 2025，https://www.usenix.org/system/files/nsdi25-howard.pdf
- depth: partial（读了 Abstract、§1 Introduction 与 §1.1 Approach 开头、§6.5 Trace Validation Effort、§7 Results 全部、Lessons Learned 的前半；§2 CCF 架构、§3 TLA+ primer、§4–§5 两个 spec、§6.1–§6.4 trace validation 技术细节、§9 Related 未读）
- type: other（工业经验论文：verification-for-bug-finding，把 TLA+ 规约通过 trace validation 绑定到已有的 C++ 实现）
- claim: 对一个已在生产中运行、63 kLoC C++ 的系统（CCF，支撑 Azure Confidential Ledger）做完整形式化验证代价太高；"smart casual verification"——TLA+ 规约 + model checking / simulation + 把实现日志 trace 与规约对齐的 trace validation，并接入 CI——以可承受的成本在影响生产之前发现了共识协议设计与实现中的 6 个隐蔽 bug。
- study: none。
- study->design: 不适用。方法选择由五条编号的 requirement 驱动（引言逐条加粗列出："(1) Verify high-level distributed safety properties. (2) Document and communicate the behavior of the system. (3) Increased confidence in the implementation & design. (4) Integrates with the existing codebase. (5) Pragmatic and evolves with the implementation over time."），每条都用项目的具体数字佐证（63 kLoC；每周平均合并 16 个 PR；每 11 天一个小版本）。
- design: 两个 spec（distributed consensus spec、client consistency spec）+ trace validation（trace 采集、对齐"原子性粒度"、调试不一致、可扩展性、工作量各一小节）。trace validation 的不一致有三种来源要区分："bugs in the reverse-engineered spec, the implementation, or both"。consistency spec 的 trace validation 不需要插桩，直接通过系统的 REST API 观察状态。
- eval:
  - 标题是 "Results"，没有 RQ，没有 baseline。两张表：Table 1 "Scale of specifications and state coverage"（各 spec / 实现 / 测试的 LoC、变量数、每分钟与总探索状态数——用来论证"验证规约是获得 state coverage 的极高效方式"）；Table 2 列 6 个 bug（Name / Violation = Safety 或 Liveness / 一句话描述 + GitHub issue 号），5 个 safety + 1 个 liveness。
  - 每个 bug 一段叙事，写明**由哪种手段发现**（48 小时穷举 model checking、对齐实现与 spec 时的人工审视、trace validation、simulation 反例）以及如何确认（把 TLA+ 反例手工翻译成 functional test，例如"34-state counterexample ... manually translated into a 150 LoC functional test"）。还如实写了"第一次修复本身是错的，几个月后被 simulation 抓到"的过程。
  - 另报告一个非 bug 发现：规约帮助识别出文档里的歧义（只读事务不满足 linearizability），并决定不改行为。
  - 成本数据：trace validation 约两个工程师月（跨四个月），Trace spec 本身 400 LoC、88 次提交，consensus spec 因此改了 107 次；consistency spec 的 trace validation 约一个工程师周。
  - "All these bugs were fixed before they affected any end-users or resulted in customer bug reports."
- limits: 以 "Lessons Learned" 形式给出（已读前半）：很多 bug 是在写 spec 与对齐过程中被人先怀疑、再由验证确认的；trace validation 之前团队"not confident that our consensus spec matched the implementation"；承认 spec 中存在实现里没有的 safety violation、实现里也有 spec 验证发现不了的 bug；若干 bug 没造成生产事故"can be attributed to chance"。
- structure: 1 Intro（含 1.1 Approach）(~14%) / 2 CCF (~12%) / 3 Primer on TLA+ (~5%) / 4 Consensus Spec (~10%) / 5 Client Consistency Spec (~8%) / 6 Trace Validation (~17%) / 7 Results (~17%) / Lessons Learned (~6%) / 9 Related (~7%) / 10 Conclusion (~2%)。
- borrow:
  1. bug 表增加一列"由哪种手段/哪个阶段发现"，并把每个 bug 的发现—复现—修复过程写成短叙事；人力成本用"工程师月 / 周 + 提交数"量化。
  2. 用"项目节奏数字"（代码规模、PR 频率、发布间隔）论证方法必须轻量、可进 CI——可用于说明我们的工具为何要适配快速迭代的 serving / agent 生态。

### Characterization of Large Language Model Development in the Datacenter
- cite: Qinghao Hu et al.（Shanghai AI Laboratory / NTU 等），NSDI 2024，https://www.usenix.org/system/files/nsdi24-hu.pdf
- depth: partial（读了 Abstract、§1 Introduction 的前 2/3、§5 Failure Analysis 的 5.1–5.3、§6 开头与 §6.1 Fault-tolerant Pretraining 的 Motivation / System Design 前半；§2 背景、§3 Datacenter Characterization、§4 Workload Profiling、§6.1 的结果、§6.2、§7 未读）
- type: study+tool（生产 trace 的 characterization study + 两个已部署系统）
- claim: LLM 出现之前的 DL 集群 workload 分析结论不再适用于 LLM 开发；基于自有 GPU 数据中心 Acme（两个集群、共 4,704 张 A100）六个月（2023 年 3–8 月）的 trace，刻画 LLM 开发 workload 的特征、资源利用与 job failure，并据此介绍两个已部署系统：fault-tolerant pretraining（LLM 参与的故障诊断 + 自动恢复）与 decoupled scheduling for evaluation。
- study:
  - 数据源：调度器日志、基础设施监控数据、failure 日志、细粒度 profiling 数据；与三个公开的旧 DL trace（Philly、Helios、PAI）对比；并说明 trace 会公开。
  - 为何旧结论不适用，用三点差异论证（Paradigm Transition / Tailored Software Stack / Unified Architecture）。
  - Failure analysis（§5）：样本量写明——Kalos 32,500 个 task 的日志（96.3% inference、2.0% pretraining、1.7% debugging），Seren 675 个 pretraining task 的日志。分类方法："We employ a failure diagnosis system, leveraging a combination of rule-based and LLM techniques, to extract error information from the runtime logs ... manual checks and corrections are conducted"——即工具辅助标注 + 人工校正。分三大类（Infrastructure / Framework / Script），并承认 "these classifications may overlap, and the primary criterion ... is its most frequent occurrence"。Table 3 按 GPU time 占比排序，每类错误列 Num、Time to Failure、Time to Restart、GPU Demand、GPU Time、在两个集群的出现次数——**用"影响（GPU time）"而不只是"次数"来给 failure 排序**。
  - Finding 写法：不编号；引言用加粗短语开头的 bullet 汇总关键发现（如 "Shorter Job Duration and Unfair Queuing Delay."、"Imbalanced Resource Usage."），正文各小节用加粗小标题句陈述观察（如 "Infrastructure Failures Cause Most Severe Impact."：基础设施类失败只占失败 job 数的 11%，却占 82% 以上的 GPU time；"Many Failures Induced by Auxiliary Services."；"Evaluation Jobs Rarely Encounter Errors."：Kalos 中只有 6.7% 的 evaluation task 出错）。
  - 有效性处理：没有 threats 小节；靠"两个集群 + 与三个公开 trace 对比"以及对异常现象给出环境解释（高温月份）来增强可信度。
- study->design: 系统节开头一句回指 study："As highlighted earlier, the development process of LLMs presents significant obstacles yet unveils viable strategies for overcoming these issues."；每个系统小节以加粗 "Motivation." 开头并引用对应的 study 小节（"These failures can dramatically impede the training progress and lead to severe resource inefficiency (§5)."），再接加粗 "System Design."。
- design: fault-tolerant pretraining 三个模块（Asynchronous Checkpointing / Failure Diagnosis / Recovery），有 workflow 图（Figure 15：rule-based diagnosis + LLM failure agent、log filter / 压缩、向量库检索、自动生成新规则）。属"已部署系统介绍"风格，没有形式化，也没有挑战枚举。
- eval: 以 study 的图表为主体（大量 CDF 图、按 workload 类型的拆分图、Table 3 failure 统计、Figure 14 两个早期预训练 job 的人工恢复时间线）。§6 两个系统的定量结果未读，此处不记录。没有 bug 计数，不是找 bug 的论文。
- limits: 已读部分没有独立的 limitations；§7 Discussion（未读）把 related work 的详细比较放到了附录（"Due to the page limit"）。
- structure: 1 Intro (~10%) / 2 Background（pipeline、数据中心、trace 概览）(~12%) / 3 Datacenter Characterization (~22%) / 4 Workload Profiling (~15%) / 5 Failure Analysis (~12%) / 6 Deployed LLM Systems (~18%) / 7 Discussion (~5%) / 8 Conclusion (~2%)。
- borrow:
  1. failure 统计表同时给"次数"和"影响量（GPU time、恢复时间）"，并按影响排序；我们的 failure study 可以同样给出"issue 数"之外的影响度量（受影响的 framework / 模型数、是否 silent、修复耗时）。
  2. 大样本 failure 标注采用"规则 + LLM 自动抽取 + 人工校正"并在方法里写明——若我们用 LLM 辅助给 issue 分类，这是可引用的先例与写法；同时注意它没有报告自动标注的准确率，我们应补上。

---

## Dropped / 未选入

- 没有因为打不开而放弃的论文：13 篇的 PDF 全部成功下载并抽取文本（slug 见各条 cite 对应的 `s4-*.txt`）。
- 深度说明：5 篇 full（Watchers、One-Size-Fits-None、Rainmaker、UpFuzz、Themis），8 篇 partial（Legolas、MeshTest、SCALE、MESSI、Collie、NetCov、Smart Casual、LLM Characterization）；partial 的各篇已在 `depth` 字段写明读了哪些节，未读部分的内容没有写进笔记。
- 在 NSDI'22–'26 程序里看到、符合主题但因名额未读的候选（仅列标题，未读，不作任何内容陈述）：
  - NSDI'26：Eywa: Automating Model-Based Testing using LLMs；Feedback-guided Adaptive Testing of Distributed Systems Designs；Iceberg: Automated Verification of DNS Authoritative Engines via Just-in-Time Summarization；CrossCheck: Input Validation for WAN Control Systems；Pilot Execution: Simulating Failure Recovery In Situ for Production Distributed Systems；FLARE: Anomaly Diagnostics for Divergent LLM Training in GPU Clusters of Thousand-Plus Scale。
  - NSDI'25：Runtime Protocol Refinement Checking for Distributed Protocol Implementations；Minder: Faulty Machine Detection for Large-scale Distributed Model Training；Evolution of Aegis: Fault Diagnosis for AI Model Training Service in Production。
  - NSDI'24：ExChain: Exception Dependency Analysis for Root Cause Diagnosis；Netcastle: Network Infrastructure Testing At Scale；Finding Adversarial Inputs for Heuristics using Multi-level Optimization。
  - NSDI'23：Norma: Towards Practical Network Load Testing。
