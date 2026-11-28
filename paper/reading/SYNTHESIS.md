# 104 篇论文的阅读综合（2026-11-25）

八路并行阅读，每路 13 篇，逐篇笔记在同目录 `s1`–`s8`。**阅读深度不均**：104 篇里约 35 篇全文读完，其余只读了
引言、study/motivation、evaluation、discussion（各篇的 `depth` 字段写明读了哪些节）。笔记由子 agent 写成，引用其中的
数字前请对照 PDF 文本（`/bulk/agent-serving/papers/txt/`）。

| 文件 | 范围 | 最值得看的几篇 |
|---|---|---|
| `s1-osdi24-25.md` | OSDI'24、'25 | T2C、TrainCheck（study+tool，各用约 2 页 study）；EET、SEV（oracle 写成性质） |
| `s2-osdi20-23.md` | OSDI'20–'23 | Oathkeeper（Finding/Implication 框）、PQS、Sieve、TxCheck（Design Choice Analysis） |
| `s3-sosp.md` | SOSP'19–'25 | Upgrade failures（双人标注、对比前人）、Fawkes（finding→requirement→challenge→component）、Acto |
| `s4-nsdi.md` | NSDI'22–'26 | **Who Watches the Watchers?**（我们流水线的原型，扩展笔记含 16 条 finding）、Rainmaker、UpFuzz |
| `s5-failure-studies.md` | 经典 failure study | Yuan OSDI'14、TaxDC、Lou NSDI'20（study→tool 最干净）、Humbatova ICSE'20（标注流程最完整） |
| `s6-atc-eurosys-fast-asplos.md` | ATC/EuroSys/FAST/ASPLOS'22–'25 | Fail through the Cracks（CSI failure，"每个系统单独都对"）、Soft、ConfD |
| `s7-llm-systems.md` | LLM 系统与 bug study | 与我们最近的 7 篇相关工作 + 6 篇 LLM serving 系统论文 |
| `s8-differential-metamorphic.md` | differential / metamorphic | EMI、NoREC、TLP（oracle 论证）、T-Reqs、HDiff（组件对矩阵）、DiffStream |

## 1. 这类论文共同的做法

**Study**
1. 给出带数字的筛选漏斗（关键词 → 原始命中 → 过滤 → 样本），并说明是随机样本还是全量普查。
2. 先定义计数单位和范围，用一个反例说明什么**不算**。
3. 标注流程写一句到一段：两人独立标注、分歧讨论；系统会议很少报 κ（SE 会议报）。我们报 κ 是加分项。
4. Finding 是编号的一句话，带百分比和分数，指向一张表，后面跟一个真实 issue；最有力的 finding 是**触发条件统计**
   （"70.3% 必须由……触发"），因为它能直接变成"工具必须……"。
5. Threats to validity 紧跟方法学，每条偏差配一条缓解措施；不放在文末。
6. 样本量 40–400 很常见；小样本靠完整的逐条表格撑住。

**Study → Design 的桥**
1. 最干净的形式：`Finding N` + `Implication`，design 小节里写 "(Finding 8)" 回指。
2. Study 和 design 之间放一节"现有方法为什么漏掉这些 bug"，或"现有测试覆盖了多少"。
3. 一张映射表：缺陷模式 → 输入/故障策略（Watchers 表 6、Rainmaker 表 2）；评估里的 bug 表复用同一套分类列。
4. 连参数都从 study 来（Soft：测试长度 15，因为 98% 的 bug 不超过 15 条语句）。

**Design**
1. 2–3 个 key idea，对应 2–3 个编号的 challenge；一张带编号步骤的总览图。
2. 一个真实 bug 在前两页出现，贯穿到评估（常常就是工具自己找到的 bug）。
3. Oracle 写成一条性质（EET 的等式、SEV 的 Proposition、TLP 的三分），并用一小节交代它在哪些情况下不成立。
4. 早早划清范围：Goals / Non-goals / Assumptions；用一段"与 X 的区别"堵住"这不就是 fuzzing/differential testing 吗"。

**Evaluation**
1. 3–5 个 RQ：能否找到新 bug、各部分是否必要（消融）、结果是否可信（误报）、代价、对比 baseline。
2. 新 bug 表：按系统 × 状态（reported / confirmed / fixed / duplicate / won't-fix）× 类型；明确计数规则
   （按根因而非按触发输入）；按"是哪条 oracle 找到的"拆分，避免崩溃类 bug 给新 oracle 贴金。
3. 对已研究的历史 bug 做召回（34/48、196/207、39/43），逐个解释漏掉的。
4. 误报率给数字和原因；在已修复版本或无 bug 运行上测。
5. 没有可比工具时：自建变体当 baseline、手工把 bug 翻译成对方工具的输入、或与朴素 oracle（只看崩溃/日志）比。
6. 3–5 个 case study 追到根因；至少写一个工具漏掉的 bug。
7. 代价：机时、人工移植工作量（人时、配置行数）。

**Limitations**
引言里预告，专门一节以 "neither sound nor complete" 开头；负面结果直说。

## 2. 我们的论文按此对照

| 做法 | 我们现在的状态 | 要补的 |
|---|---|---|
| 筛选漏斗 + 随机样本 | v3：7,928 → 3,694 → 分层随机 1,254 条 issue + 1,015 → 320 个 fix commit | 编码完成后出表 |
| 双人标注 + κ | v2 有（60 条）；v3 第二编码者 160 + 80 条 | 报 κ，低于 0.6 的维度不用于论证 |
| 触发条件统计 → "工具必须" | codebook v3 的 `scripted`、`chunk_dependent`、`trigger_*`、`root_pattern` 就是为此设计 | 每条 finding 配 implication |
| "现有方法为什么漏掉" | 尚无 | 量上游测试对各根因类别的覆盖；朴素 oracle（只看报错）能发现多少 |
| key idea 2–3 个 | 傀儡边界；同一 wire 格式的三份独立编码（template / grammar / parser）互相校验；投递不变式（分片、截断） | 写成性质 |
| 新 bug 表 + 状态漏斗 | 320 个候选，**0 个已提交**（用户决定暂不提交） | 论文里如实写；状态列留给提交后填 |
| 历史 bug 召回 | 旧版本回溯有 27 个 | 用 v3 里已修复的 fix commit 做正式召回实验 |
| 误报 | 做过多轮排除，但没有数字 | 抽样人工审计给出比例 |
| 消融 | 无 | 按关系（T/M/K/X/G）和按 oracle（只看崩溃）拆 |
| 至少一个漏掉的 bug | 无 | 从召回实验的 miss 里取 |

## 3. 定位（与最近的工作的边界，来自 s7 的核对）

- **Liu et al., "A First Look at Bugs in LLM Inference Engines"**（arXiv 2506.09713）：929 个引擎 bug，in-/output 只占 4%，
  没有 template / tool-call parser / streaming / 多轮这些类别。我们研究的正是它没有展开的前端。
- **Zhang et al., "Understanding Bugs in Modern Agentic Frameworks"**（ASE'26）：409 个框架 bug，model integration layer 最易错。
  只看框架一侧。
- **Chen et al., "Agent-Reactive Bugs at the Model-Harness Boundary"**（arXiv 2607.15684）：特定 LLM 响应触发 harness 异常。
  与我们"特定模型输出触发 parser 缺陷"的视角相邻，但对象是 agent harness，没有工具。
- **GRIEF**（arXiv 2605.11202）：对 vLLM / SGLang 的并发与共享状态做 fuzzing，明确把 API 合规类 bug 排除在外。
- **isloss**（arXiv 2611.15543）：网关翻译这一跳的静默信息丢失，规则 oracle，不调用模型。已经占了
  "silent vs disclosed loss"和网关处的 stream 等价。我们不要在网关翻译上重复它，重点放在**模型输出 → 前端 → 客户端**。
- 写法上可借的框架：T-Reqs / HDiff / "Fail through the Cracks" 的"每个组件单独都对，组合起来错"；
  DiffStream 的"朴素相等太严、多重集太松"；EMI/TLP 的"由构造保证等价"。

## 4. 要避开的坑（阅读中看到的反例）

- 把工具自己找到的失败混进 study 样本（OSDI'18 的做法）。
- "无误报"靠把告警改名实现。
- 新 bug 里只有极少数被确认却仍以总数为主打（Themis 52 里 6 个）。我们目前是 0 个被确认，必须写明。
- 摘要、正文、表格数字互相矛盾：所有数字由脚本生成进 `numbers.tex`。
