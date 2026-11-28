# Agent → Serving 链路：issue study、测试工具 chainprobe、论文草稿

## 当前状态（2026-11-25 晚，以本节为准；下面各节是 11-22/23 的过程记录，部分结论已被修正）

**重点已经改变（2026-11-25 的决定）**：论文和工具围绕**长程任务 / 多轮 / 父子 agent / 跨后端（cross-chain）**的整链交互；
单次响应的 parser 测试不再是重点（旧稿和旧数字保留在 `paper/v1-single-response/` 和 `chainprobe/README.md`）。

| 部分 | 位置 | 状态 |
|---|---|---|
| 论文草稿（OSDI 格式） | `paper/paper.tex` + `sec_eval.tex` + `sec_tail.tex` → `paper/paper.pdf`（`cd paper && ./build.sh`） | 新版 *The Conversation Is the State*，正文 12 页 + 参考文献；所有数字由 `paper/gen_numbers.py` 从结果文件生成 |
| issue study | `study/`（`README.md` §7 和 `findings.md` 后半是 v4） | v4：12 个 client 仓库 12,228 条 → 抽样编码 582 → 304 个对话级缺陷；**编码是 LLM 做的，人工审核未做** |
| 工具 | `chainprobe/conv/`（说明见 `chainprobe/conv/README.md`） | 七条对话不变量；27 个客户端、3 种 API 方言、LiteLLM 网关、fallback 拓扑；faithful client；跨后端 replay；48 个模型格式；上游已有报告核对 |
| 源码定位 | `chainprobe/conv/ROOT_CAUSES.md` | 8 个机制在已安装版本里的文件/行号；也指出了我们最初的两处错误 |
| 100 篇论文阅读笔记 | `paper/reading/` | 104 篇 |

### 结果（保守计数；我们没有向上游报告任何一条）

规模：27 个客户端（Python 和 JavaScript 的 agent 框架、SDK 自带的工具循环；8 个 Python 环境 + Node，见
`chainprobe/conv/README.md`）、3 种 API 方言、LiteLLM 网关、48 个通过准入规则的模型格式；78,834 段对话 + 533,676 次跨后端
replay；全部在 CPU 上。820 个任务复跑，818 个违规集合完全一致（不一致的 2 个在一个未通过准入规则的格式上；最后加入的
7 个客户端没有做复跑，它们的历史也没有进最后一次 replay）。

| 归属 | 数量 | 例子 |
|---|---:|---|
| 框架（27 个客户端，15 种机制） | 65 | 17 个会执行"被 token limit 截断、但前端补成完整调用"的 tool call（Strands、ADK、Vercel AI SDK、OpenAI Node 的 runTools 等是处理得当的反例）；LangGraph（Python 和 JS）/ LlamaIndex / AgentScope / smolagents 还会自己处理残缺参数后执行；15 个有内置 agent-as-tool 的框架里 14 个把失败的 helper 当成正常结果交给 lead；Strands / CrewAI / smolagents 并行委派会丢任务；CAMEL 重排历史；MS Agent Framework 把一个流式 turn 拆成多条；AG2 存下残缺调用后整个会话在客户端持续报错 |
| 模型格式（frontend 对自己的输出不是不动点） | 25（其中 18 个只是空白差异） | Gemma 把模型写在 tool call 旁边的文本返回给 client、再渲染时丢掉；Hermes 等 4 个模板对"有 tool call 的 turn"不打印文本 |
| 方言端点（Responses） | 4 | 并行调用渲染不一致；两种格式拒绝该端点自己返回的历史 |
| 网关（LiteLLM） | 1 | Responses 流式下历史被改写 |
| contract | 1 | Llama 3.3 模板拒绝含两个 tool call 的 turn → 切过来 / fallback 过来的会话永久不可用 |
| replay 新增的（格式，机制）对 | 10 | 3 个格式拒绝 Pydantic AI 插在对话中间的 system 消息；3 个格式拒绝 MS Agent Framework 拆出来的历史 |
| **合计** | **106** | |

**独立旁证（`chainprobe/conv/UPSTREAM_MATCHES_A.md`、`_B.md`，只读检索，没有发任何帖）**：对其中 65 个框架/端点/网关
finding 去各项目 tracker 查了已有报告——**13 个（10 个项目）已被别人独立报告且仍然 open，多数带着未合并的修复 PR**
（如 langchain#41285、llama_index#24102、smolagents#2951 / #1781、crewAI#7013、camel#4340、agentscope#3194、ag2 PR#3404、
Qwen-Agent PR#917、semantic-kernel PR#14839）；15 个查不到任何报告；其余只有相关讨论。**没有一个已被修复。**
检索还让计数变少了：`finish_reason=length` 仍执行完整调用，在 4 个项目里被讨论后保留（其中 Agents SDK 的维护者说方向合理但要真实
provider 的证据）；LangGraph 工具异常后的悬空调用被作为"有意的默认行为"关闭——这 5 个已移到"文档/上游认定为有意"一组，不计数。
两个已有报告用的是公开的小型 harness（脚本化的假 OpenAI 兼容 server 测截断），说明这条路别人也在走；**论文相关工作里还没有引用它们，需要你补**。

**真实模型输出的复现（`python -m conv.realcut`，结果 `/bulk/agent-serving/cp/conv_realcut.json`）**：puppet 只是照脚本说话，所以对
"tool call 被 token limit 截断"这一族发现，改用真实模型：对每个客户端和 5 个有小权重的格式（Gemma-4-e2b、Hermes-3-3B、LFM2-1.2B、
Granite-4.0-micro、Qwen3-0.6B），抓取客户端+前端实际生成的 prompt，离线贪心生成，再把真实输出的前 n 个 token（n 落在调用参数内部）
回放——这正是真实 server 在 max_tokens=n 时返回的内容。256 次回放与真实 token 完全一致，**39 个截断类 finding 里 33 个在真实输出下复现**
（其余 6 个是 prompt 每次不同无法精确回放，或在现有权重上没出现）。Agents SDK 维护者在关闭那个 PR 时要的正是"具名模型的可复现案例"。

**这个 106 是怎么数的（请务必读）**：finding = (归属方, 机制)。65 个框架 finding 只有 15 种不同的机制——同一机制在不同
框架里是各自独立的代码，所以各算一个；说"不同的毛病只有十几种"也成立。25 个格式 finding 里 18 个只是空白差异，且依赖
"puppet 按模板拼写输出"的假设。没有计入的：28 个文档写明或上游认定为有意的行为、19 个客户端上的 reasoning 接口缺口、87 个不满足
复现规则的候选、7 个人工排除的、被准入规则挡掉的 165 个（客户端，格式，模式）组合。数字略过 100，是把客户端从 5 个一路
加到 27 个、同时不断把重复和有意行为剔出去之后的结果；它对计数口径敏感，不应被当作一个精确的量。

每条计入的 finding 都有一份报告草稿：`reports/conv/`（`INDEX.md` 是目录；含复现命令、观察与预期、影响范围、上游是否已有报告）。**都没有提交。**

22 个较晚加入的客户端的 driver（含 3 个 Node 桥接）是子代理写的并各自自测过，**我没有逐行复核**；BeeAI 的 driver 因为要关掉多个库默认设置才能跑通，
没有采用。Anthropic SDK 的工具循环默认依赖服务端 thread 状态，而 vLLM 的兼容端点静默忽略该字段（对话直接丢失）——这条按文档
行为处理、未计数，但写进了论文，计数用的是文档提供的全量历史模式（`ASDK_THREAD=0`）。

### 工具自己犯过的错（都已修正并写进论文 §7.4）

- 把 puppet 自己触发的"空消息 HTTP 500"当成 Llama 3.3 前端的拒绝（子代理读 vLLM 日志后指出）；
- 把"框架没回传 reasoning"造成的 prompt 变化记在 server 头上（引入 faithful client 后暴露）；
- Pydantic AI `run_stream` 按文档就是"见到文本即结束"，最初被当成 bug（改用 `run(event_stream_handler=…)`）；
- hand-off 拓扑下按下标对齐比较历史是错的（已关闭）。

### 投稿前必须由人完成的事

1. study v4 编码的人工抽样复核（κ 是同一模型两次运行的一致性）。
2. 决定是否向上游报告（2026-11-23 的决定是暂不提交）；不报告，评估只能停留在"可复现 + 源码定位"。
3. 人工复核 `conv_final.json` 里的 106 个 finding、22 个子代理写的 driver，以及 `UPSTREAM_MATCHES_*.md` 里的 13 个匹配（issue 编号和引文是子代理查的，我没有逐条打开核对）。
4. whitespace 类 serving finding 依赖"puppet 按 template 拼写"这一假设，最好用真实模型输出抽查几个格式。
5. PDF 没法在这台机器上渲染成图片检查版面（没有 pdftoppm），只看了 LaTeX 日志（无 undefined、无 overfull）。

---

# （历史记录）Agent → Serving 链路的多轮交互 bug：insight、三个方案、小 trial

日期：2026-11-22。范围：agent framework → SDK → gateway → serving frontend（chat template / tool parser / reasoning parser / streaming / 多套 API）→ 再回到 agent 的多轮闭环。**不含**推理后端（KV cache、调度、GPU）。

## 0. 一句话结论

这条链上最有价值、也最没人做的，不是"某一层的 parser 写错了"，而是三件事：

1. **对话历史是唯一的持久状态，却没有事务**：一次瞬时故障会被写进历史、每轮重放，变成永久故障或被"洗白"成成功。
2. **模型既是链路里唯一不可控的部分，也是 agent 的调度器**：把它在 token 边界换成脚本，agent 的动态行为（并行调用、委托、截断）就变成可枚举的输入，而整条链保持真实。
3. **"合法历史"是相对后端而言的，委托/回退是运行时的 schema 迁移**：能不能 handoff 成功，取决于模型五轮之前碰巧做了什么。

单层的一致性测试（parser 流式一致、gateway 翻译不丢信息）在 2026 年下半年已经有人做了（见 §5），**整链 + 多轮 + 委托 + 故障 + 归因到层** 目前没看到。

## 1. Issue study（341 个 issue/PR，四路）

| 文件 | 范围 | 读过 | 完整记录 |
|---|---|---|---|
| `study/v1-seed/vllm-frontend.md` | vLLM OpenAI/Anthropic/Responses 前端 | 66 | 45 |
| `study/v1-seed/other-frontends.md` | llama.cpp、Ollama、SGLang、TGI、模型格式（Harmony、Kimi K2…） | 79 | 45 |
| `study/v1-seed/gateway-sdk.md` | LiteLLM、langchain-openai、Vercel AI SDK、pydantic-ai、Agents SDK 适配层 | 97 | 45 |
| `study/v1-seed/agent-frameworks.md` | LangGraph、Agents SDK、AutoGen、CrewAI、ADK、Codex、opencode、Claude Code、Cline… | 99 | 50 |

每个文件末尾有 Patterns 一节。样本按相关性挑选，**计数不是流行度估计**；根因多数来自 issue 讨论而非 diff。我抽查了 12 个关键编号（下文引用的），标题和状态都对得上。

跨四份都反复出现的现象：

| 现象 | 代表 issue |
|---|---|
| 上一轮输出不能原样当下一轮输入（第 1 轮必过，第 2 轮才坏） | vllm#55495（服务器拒绝自己的输出）、vllm#38488、litellm#33678 |
| 毒化会话：一条坏消息让之后每个请求都 400，重试/compact 重发同一份 | openai-agents#5642、codex#44604、llama.cpp#17702（Codex compaction 后孤儿 tool result） |
| 一个 turn 不是原子的：call 与 result 之间每条退出路径都是一个独立 bug | langgraph#5277、openai-agents#5642 |
| 故障被洗白成格式良好的成功（200、空内容、finish_reason 自相矛盾） | vllm#47903、langchain#41285 |
| 历史不能跨模型移植：handoff / fallback / 小模型 compaction | litellm#40364、langgraph#5277 |
| 流式与非流式是两套实现 | vllm#47903、litellm#33678 |
| 负载相关：delta 合并只在并发下触发 | vllm#54701（单流不复现，6–14 并发 agent 流 5–30% 失败） |
| 坏输出被重放成自激循环 | ollama#17617 |
| 每层都"没错"，修一层坏另一层 | goose#11318（maintainer："arguably correct behavior at every layer"） |

## 2. 五个 insight

**I1. 模型是调度器，而它与链路只有一个窄接口。**
agent 的控制流（调哪个工具、并行几个、何时委托、何时停）由模型输出决定，所以链路的可达状态既巨大又无法按需触发；在 SDK 层 mock 模型又会绕过整条链。但模型只通过 token id 进出。在这个边界（template/parser 之下、GPU 之上）替换模型，行为就成了可枚举输入，链路其余部分全是真的。而且**模型自己的 chat template 就是生成器**：渲染一条"想要的 assistant 消息"，得到的就是模型被训练去输出的线格式。这相当于并发测试里接管调度器、分布式模型检查里接管网络。

**I2. Token 边界是唯一有 ground truth 的地方，oracle 不需要懂语义。**
链路 bug 不关心模型说得对不对，只关心链路是否忠实搬运。忠实性有与模型无关的守恒律：
- *append-only*：下一轮 prompt = 上一轮 prompt ⊕ 模型上一轮真实输出（历史是日志，改写过去要么是 bug 要么是声明过的策略）；
- *delivery*：agent/工具放进去的东西到达了模型的 token；
- *fidelity*：每个被执行的副作用都对应模型完整发出的一个调用；
- *chain-equivalence*：同一个 agent 程序走两条链，模型看到的 token 应相同——每次只换一层，差异就归因到那一层。
这是端到端论证的用法：只在两端检查，不去给 60 多个 parser/方言各写规约。它正好覆盖 gateway 研究里"请求合法、损害在模型读到什么"那类没有显然检查手段的 bug。

**I3. 对话历史是没有事务的持久状态。**
无状态 API 让历史成为唯一状态，它在每层有一份副本、每轮被重新编码；一个 turn 是多步提交（call + N 个 result + 可能的 handoff），退出路径很多（取消、截断、超时、5xx、max_turns、子 agent 失败）。于是存储系统的故障类别原样重现：torn write（悬空 tool call）、poison pill（永久 400）、日志压缩破坏引用完整性（孤儿 result）、静默数据损坏（洗白）、执行了半条写入（幽灵执行）。瞬时故障 → 永久故障。

**I4. 合法性是相对后端的，委托是运行时 schema 迁移。**
不存在统一协议。每个后端（template × parser × server × 方言）接受自己的一套历史语言 L_b，只由可执行产物定义（Jinja 里的 `raise_exception`、校验器），不认识的字段**静默丢弃**。框架按模型碰巧的行为生成历史；handoff / fallback / 小模型 compaction 把 L_A 下写出的历史在运行时送进 L_B。静态配置测试看不到，必须把"行为历史"和"后端"交叉。反过来，template 是可执行规约，L_b 可以被自动抽取。

**I5. 没有哪一层是错的，错的是组合。**
vLLM 如实报告 `finish_reason=length`；LangChain 对流式参数做宽松的 partial-JSON 解析是给 UI 用的特性；tool node 执行任何解析出来的调用。组合起来就是执行模型没说完的调用。这件事的两半分别在两个仓库各有一个 issue（vllm#47903、langchain#41285），没有人看到组合。这是"整链测试 + 归因到层"相对单层 conformance 的立论点。

## 3. 三个可行方案

三者共用一个底座（傀儡模型 + 边界观测），可以合成一篇，也可以各自成篇。我的建议排序见 §3.4。

### 方案 A：傀儡模型驱动的整链行为探索（testing / 实现级 model checking）
- **Insight**：I1 + I2 + I5。
- **设计**：只替换 vLLM 的 `EngineCoreClient`，其上全部真实（校验、template、tokenizer、detokenizer、delta 合并、reasoning/tool parser、SSE、chat / responses / anthropic 三套端点）。脚本规定模型每一步"决定做什么"，由模型自己的 template 生成线格式；记录每个请求的 prompt token。搜索空间 = 模型步骤字母表 × 分块（delta 合并，模拟负载）× 链路配置。反馈 = 新的违例签名 / 前端 parser 分支覆盖 / 新的历史形状。归因 = 一次换一层做差分。
- **已有 trial**：T2、T5（§4）。
- **风险**：(1) "真实模型不会这么输出"——template 派生的输出按构造就在分布内；截断由 max_tokens 强制，不是模型的选择；最终用真实模型 + 强制解码回放确认。(2) 单轮 parser 部分与已有的 parser conformance 工具重叠，卖点必须放在多轮、整链、归因。

### 方案 B：对话的 crash consistency（fault injection + 可恢复性不变式）
- **Insight**：I3 + I5。与你做 CrashFuzz / GraphChecker 的背景最接近。
- **设计**：在每个边界、turn 事务的每一步注入故障——模型边界（在每个 token 处截断、空输出、流中出错）、网络边界（断流、超时、429/5xx）、agent 边界（取消、max_turns、工具异常、子 agent 崩溃、进程被杀后从 checkpoint 恢复）。不变式：
  - R1 原子性：没说完的调用不被执行；
  - R2 不洗白：故障要么上报要么重试，不能当成功返回；
  - R3 可恢复：下一轮用户请求仍被后端接受——**要对多个后端的 L_b 检查**，因为宽松的 Qwen 会掩盖 Mistral / gpt-oss 会拒绝的毒化；
  - R4 无重放风暴、无重复副作用。
- **已有 trial**：T3 系列（§4）。
- **风险**：单点现象很多已有 issue；贡献在于系统化的故障模型、通用不变式、跨后端的毒化判定。

### 方案 C：历史可移植性（抽取每个后端的接受语言，检查委托边；偏 verification）
- **Insight**：I4。
- **设计**：(1) 抽取：对 template + 前端归一化，用带 canary 的历史形状（或对 Jinja AST 做符号执行拿到精确条件）得到每个后端的接受自动机和逐字段 delivery map；(2) 框架侧：用方案 A 的探索在 gateway 边界收集框架能产生的历史形状；(3) 对每条委托边 A→B 检查包含关系，反例 = 一个让 handoff 失败的具体模型行为序列，用傀儡合成；(4) 可选：从 L_b 自动合成修复适配器（例如给 Llama-3.x 把并行调用串行化），取代现在按模型名子串手写的补丁。
- **已有 trial**：T1、T1b、T4（§4）。
- **风险**：最近的工作是 gateway 翻译信息丢失的测试和 template linter；差异在"相对后端的语言 + 动态委托边 + 依赖行为的反例"。

### 3.4 建议
以 **B 为主线故事**（"conversation is state without transactions"，SOSP/OSDI 读者一听就懂，也最贴你的积累），**A 作为使能机制**（没有它 B 的故障无法确定性注入、也没有 ground truth），**C 作为异构性一章**（给 R3 提供"对谁而言是毒化"的定义）。

**2026-11-23 修订**（与用户讨论、补跑 T6 之后）：
- 主线改为**委托边**：跨模型的历史可移植性 + agent 边界的状态丢失（T4、T6）。故障注入降为一个输入维度。
  理由：随模型数量自然增长，与已有单层 conformance 工作重叠最少。
- 技术路线选**系统化测试**（有界穷举模型行为调度 + token 边界 oracle + 换层差分归因），定位类似"agent 链路的 Jepsen"。
  fuzzing 只用在步内的连续维度（截断点、分片边界、参数里的带内标记）；verification 只用在 chat template 这一个小而纯的对象上，
  作为裁剪跨模型边空间的静态前置步骤。
- 这一判断的依据是 T5（长度 ≤2 的枚举就得到 9 类违例），样本只有 Qwen3 一个后端、5 条链，结论是否在更多后端成立未验证。

**2026-11-23 再修订**（issue 量化编码之后，见 `chainprobe/README.md` §1.1）：
需要第二个模型的只占 7.0%，需要故障的占 14.1%；而 60.5% 需要多轮，交互失败里 46.2% 出在"客户端发回前端的历史"这条边界。
跨模型边的实测也比预想干净（156 条边上普通形状全部通过）。因此主线应改为**模型输出作为历史回放时的保真度**，
委托边和故障注入都作为扩展维度。reasoning 相关行为占触发条件的 20.5%，是下一轮字母表要重点补的。

**2026-11-23 第三次修订（issue study 第二轮 + 工具第二轮之后）。** 新增了有明确定义的总体样本（vLLM 2026-05 至 11 月全部 1,557 条 bug，
其中标题涉及 tool/template/reasoning 的 116 条在范围内）和盲编的第二编码者（`study/v2-vllm-population/study-v2.md`）。结论再次修正：
在 serving 前端，主体是**单轮、响应侧、按模型分的 parser 缺陷**（tool parser 44%、reasoning parser 20%；47 个 parser 组件、44 个模型家族；
需要多轮的只有 2.6%；静默 63.8%，其中错误动作 25%）。"单层还是交互"这一维的编码一致性只有 κ=0.59，交互占比应报区间。
多轮问题主要报在下游框架。工具第二轮（`chainprobe/README.md`）据此把主体放到响应路径的保真上：54 个后端、保守去重 148 个候选缺陷；
整链实验显示非干净的格里 44.4% 执行了错误动作、50.3% 静默丢失、只有 5.3% 响亮失败，第一轮被静默错误处理后有 58.8% 把坏历史回放给模型。
请求侧拼写等价是反面结果（4,051 次检查只有 3 处异常）。

**第三轮（同日，确认 + 扩面）。** 候选缺陷从 148 增至 **317**（vLLM 162、SGLang 80、mlx-lm 42、Ollama 24、五个框架 9），314 个确定性复现，
23 个用真实模型输出复现，vLLM 的候选里 11 个与已报告的 bug 相同；`reports/` 有 21 份未提交的 issue 草稿。详见 `chainprobe/README.md` 开头的表和 §4.6。

### 3.5 这类 bug 难在哪、工具该有什么特点（2026-11-23）
| 难点 | 工具特点 | 现状 |
|---|---|---|
| 驱动者是模型：不可控、不可复现、要 GPU | 切在 token 边界，以下换成脚本，以上全真 | vLLM 已做 |
| 没有崩溃、没有规范，输出看起来成功 | 用傀儡的 ground truth 做守恒类 oracle，按影响分级（执行了错的动作 > 丢信息 > 字节漂移） | oracle 有，分级没做 |
| 错在组合，没有单一责任方 | 多点观测 + 每次换一层做差分；流式/非流式、render∘parse 往返作为蜕变关系 | 演示过 |
| 多轮、路径依赖、多 agent、多模型 | 以"历史形状 / 行为调度"为输入单位，有界穷举 + 等价类裁剪 | 单 agent 有 |
| 模型、parser、框架每周在变 | 用例从模型自带的 template / tokenizer / parser 配置生成，加模型零成本 | 部分 |

未解决、也最值得写的两个问题：
1. **oracle 精度**：有意的有损变换（Qwen3 template 按设计丢旧 reasoning、compaction）和 bug 怎么区分。T2 里 10 条链全因一个换行违反 append-only，
   T1 的 174 格 DROP 里也含按设计丢弃的，原始违例数高估了问题。
2. **可达性**：傀儡发出的行为真实模型是否会发。需要用真实模型加前缀强制 / 约束解码来确认，或把生成器限制在 template 派生格式 + issue 里见过的偏差。

### 3.6 工具原型 chainprobe（2026-11-23，第一轮迭代）
见 `chainprobe/README.md`。13 个后端 × 8 条链 × 最多 85 个调度 = 7,536 次整链运行约 1 分钟，无 GPU。
设计流水线参照 NSDI'26 "Who Watches the Watchers?"（失败研究 → 触发条件统计 → 由统计驱动的简单工具 → 新 bug）。
触发条件的量化编码在 `study/v1-seed/coding.json` / `study/v1-seed/coding-summary.md`（子 agent 初编，引用前需人工复核）。

## 4. 小 trial 结果

环境：无 GPU 的 CloudLab 节点；vLLM 0.34.0、langgraph 1.2.24、langchain-openai 1.8.5、openai-agents 0.25.0、litellm 1.110.2。全部在 CPU 上、不加载任何模型权重。

**T1 — 历史形状 × chat template 矩阵**（`trials/t1_template_matrix/matrix.py`，纯 Jinja）
39 个热门模型的 template × 24 种 agent 会产生的历史形状，共 936 格：629 OK / 174 静默丢失 / 133 拒绝。32 个 baseline 正常的 template 有 **20 种不同的行为向量**；被所有 32 个都接受且完整送达的形状只有 2 个（baseline 和空 assistant）。例子：
- gpt-oss-20b 静默丢掉第二个并行调用；Llama-3.x 直接拒绝并行调用历史；
- gemma-4 静默丢掉孤儿 tool result，MiniMax-M2 / gpt-oss 拒绝它；
- Qwen3.5+ 拒绝对话中途的 system 消息，MiniMax / gpt-oss 静默丢掉它；
- Hermes-3 / Llama-3.x 丢掉工具调用前的 assistant 文本。
注意：形状 04（`reasoning` 字段名）和 06（arguments 为 JSON 字符串）会被前端归一化，裸 template 的数字偏高。

**T1b — 同样的形状发给真实 vLLM 前端**（`matrix_live.py`，三个傀儡服务器）
前端会抹平一部分（如 `developer` 角色、content 为 None），但 Llama-3.3 仍拒绝并行调用历史并丢失前导文本和 reasoning，gemma-4 仍静默丢孤儿 result。结论：必须过真实前端测，只测 template 不够。

**T2 — 同一个 3 轮 agent 程序走 10 条链**（`trials/puppet/t2_chain_oracles.py`）
- 10 条链在第 1→2 轮**全部**违反 append-only：模型发出 `…text\n<tool_call>`，下一轮它看到的是 `…text\n\n<tool_call>`（Qwen3 template 与 hermes parser 不是不动点；程度轻，但 oracle 首次运行就自动发现）。
- LangGraph（流式与非流式）和手写的流式循环把 reasoning 整个丢了，模型在 tool loop 里看不到自己上一步的思考；Agents SDK、LiteLLM、vLLM 的 Responses / Anthropic 端点保留了。同一服务器、同一模型输出，模型看到的 prompt 因 SDK 和是否流式而不同。
- LiteLLM 流式重组比非流式多一个换行；LangGraph 自身流式与非流式也不同。

**T3 — 故障持久性**（`t3_fault_persistence.py`，10 种故障 × 5 条链 = 50 格）
- 22/50 格**洗白**：截断的调用、坏 JSON、空输出、只有思考，run 都"成功"返回，结果是原始 `<tool_call>` 标记或空串。
- 9/50 抛异常。Qwen3 后端上 0 格毒化——Qwen3 template 很宽松；这些被提交进历史的形状在 T1 里会被别的后端拒绝，严格后端上的毒化还没跑（见 §6）。

**T3c — 截断扫描**（`t3c_truncation_sweep.py`）
把一段合法输出（两个并行调用）在每个 token 处截断：58 个截断点里 **44 个流式与非流式结论不同**。非流式把已经完整的第一个调用也丢掉，整段标记进 content；流式给出参数残缺的调用。两条路径都如实报告 `finish_reason=length`。

**T3d — 幽灵执行**（`t3d_truncated_exec.py`）
模型想调 `delete_path(path="/home/u/proj/build/tmp", recursive=False)`，输出被截断：
- LangGraph 流式：29 个截断点里 **21 个执行了工具**，其中包括 `delete_path('/', True)`、`delete_path('/home', True)`、`delete_path('/home/u', True)`——路径是截断前缀，没说完的参数取了默认值；
- Agents SDK 流式：6/29（4 个是空参数 → 全默认值）；
- 两者非流式：2/29，都是 JSON 已完整只差结束标记的良性情况。
这是为演示构造的工具（参数有默认值）；现实触发条件是 max_tokens 截断长参数，例如写文件。它是 vllm#47903 与 langchain#41285 的组合，属于**复现已知问题**而非新 bug。

**T4 — 跨后端委托 / 回退**（`t4_delegation.py`）
Agents SDK handoff 与 LiteLLM Router fallback，A=Qwen3，B ∈ {Qwen3, Llama-3.3, gemma-4}：
- A 的历史只有单个调用：6/6 成功；
- A 的历史有并行调用：B=Llama-3.3 时 handoff 和 fallback **都 400**（`This model only supports single tool-calls at once!`），其余成功。
fallback 是否可用取决于模型之前是否并行调用过。fallback 失败时 LiteLLM 报给调用方的是主模型的 500，不是回退目标的 400。

**T5 — 行为调度枚举**（`t5_explore.py`）
7 种模型步骤的所有长度 ≤2 序列 × 5 条链 = **210 次运行，18 秒**，自动得到 9 类违例签名。枚举撞出一个我事先没写的：模型发出一个**完整合法**的调用，参数值里含字面量 `</tool_call>`（`"A </tool_call> B…"`）——
- LangGraph 流式执行了 `get_weather(city="A")`，并把历史改写成模型调用的就是 `{"city": "A"}`；
- Agents SDK 流式把参数变成 `{}`；
- 非流式把整段当成最终答案返回。
同一个合法输出，三条链三种结果。coding agent 编辑包含这类标记的文件时就会碰到。
vLLM 这一半已有人报（vllm#45167，open）；逐字节的整链复现见 `example_inband.py`。

**T6 — 父子 agent：子 agent 的故障能否越过 agent 边界**（`t6_parent_child.py`，2026-11-23 补）
父 agent 把子 agent 当工具调用（Agents SDK `as_tool`；LangGraph 子图包成 tool，子图流式/非流式），子 agent 的模型出一次故障。
看父模型下一轮 prompt 里的 tool result。6 种故障 × 3 种组合 = 18 格：
- **13 格静默**：故障变成一条普通的 tool result。例：子 agent 的答案 `…Do NOT book the outdoor venue: storm warning…` 被截断，
  父模型看到的是 `Paris is 21C. Do NOT book`；子 agent 那次请求的 `finish_reason=length` 在 agent 边界被丢弃。
  子 agent 只输出思考时，父模型看到 `\n\n`；子 agent 的畸形调用，父模型看到一段 `<tool_call>` 原文。
- 1 格以文本形式可见（Agents SDK 把引擎错误变成 `An error occurred while running the tool.`，无细节）；2 格在顶层抛异常；
- 2 格子 agent 继续运行并给出了脚本里的答案（LangGraph 流式把残缺调用补全后执行；傀儡的回答是脚本定的，不能当作真的恢复）。
- Agents SDK 在子 agent 最终输出为空时，父模型看到的是子 agent 的**原始工具输出**
  （`agents/agent.py:1117-1141`：`final_output` 为空时依次回退到最后一条消息文本、最后一条工具输出）。
结论：serving 边界有带外状态（`finish_reason`、HTTP 状态码），agent 边界的返回类型是 `str`，没有状态通道。
示例句子是我为演示构造的；父子同为 Qwen3，跨模型的父子组合还没跑。

**T7 — oracle 精度：template-relative oracle**（`t7_oracle_precision.py`，2026-11-23 补）
傀儡知道真实的结构化历史 H_true（模型真正发了什么、工具真正返回了什么）。用**同一个 chat template** 渲染它得到期望 prompt
`T(H_true)`，与模型实际收到的 prompt 比较。template 按设计丢弃的东西两边都丢，剩下的差异就是链路改掉且模型看得见的部分。
两个用户轮次、5 条链、共 10 个检查点：
- 朴素的 append-only：**10/10 报违例**（Qwen3 template 按设计删旧 `<think>`，加上一个换行）。
- template-relative：**2 个模型可见的丢失**（LangGraph 流式/非流式在轮内丢 reasoning），8 个仅空白漂移。
- LangGraph 到下一个用户轮次时不再报：它丢的 reasoning 此时 template 本来也会丢，属于被遮蔽的损失。
同一个"丢 reasoning"，是否算 bug 取决于 template 此刻是否会把它渲染给模型。局限：只在 Qwen3 上跑；比较时跳过了 system/tools 头部。

**T8 — 真实模型放在哪：录制 + 打分 + 重放**（`t8_record_score.py`、`t8_replay.py`，2026-11-23 补）
真实模型 Qwen3-0.6B，CPU，不经过 vLLM；只在离线环节使用。
- **录制**：让它保存一条含 `</tool_call>` 的笔记，贪心解码 131 token / 9 秒，发出的正是格式完好、参数含 `</tool_call>` 的调用。
- **重放**：把这段真实输出经傀儡送进 vLLM 前端 + LangGraph：非流式什么都没写、原文当答案返回；
  流式写入了 `"Hermes format: end every call with"`（半截），并向用户报告 `Saved.`。T5 的例子因此有了真实模型输出的佐证。
- **打分**：对傀儡的各种行为做 teacher forcing，读出真实模型给它的概率（一次前向）：
  含分隔符的完好调用 log10 P = -0.06；漏掉分隔符 -2.88；缺结束标签 -5.27；立刻 EOS -5.32；少一个括号 -7.17；
  编造工具名 -8.24；纯文本不调用 -17.10；并行调用 -27.53。
- 结论：测试循环里不需要 GPU 也不需要真实模型；真实模型只做离线的种子录制和可达性打分。
  "确定性推理"只能给出最可能的那一条路径，10⁻⁵ 量级的路径永远出不来。
- 局限：一个 0.6B 模型、一个 prompt；概率依赖模型和 prompt；录制用 0.6B，重放的前端配置为 Qwen3-8B（同 tokenizer / template / parser）。

### 工具设计草案（2026-11-23）
1. **Puppet 后端**：每个 serving 前端一个替换点（vLLM 已有），暴露脚本和 trace 接口。
2. **场景 = 拓扑 × 调度**：拓扑描述 agent、各自的模型后端和委托边（handoff / as_tool / fallback / compaction）；
   调度是每个模型每一步做什么（步骤字母表从 template 派生）加故障（截断点、分片、引擎错误）。
3. **观测点**：token 边界（傀儡）、HTTP 边界（记录代理）、工具执行（探针工具）。
4. **Oracle 分三级**：执行了模型没发出的动作 > 模型可见的信息丢失（template-relative）> 字节漂移；另加故障信号跨委托不丢、活性。
5. **探索**：先对短调度有界穷举，再对步内连续维度做变异；以新的违例签名为反馈。
6. **归因与最小化**：换一层重跑做差分；流式对非流式、render∘parse 往返作蜕变关系；输出最小调度 + 嫌疑层。
7. **可达性确认**（未做）：对报告的调度，用真实模型加前缀强制复现。

## 5. 已有工作与定位

详见 `related/related-work.md`（每条标了是否打开过原页；其中的具体数字经过自动摘要，引用前要对 PDF 核实）。要点：
- 性能侧（Parrot、Autellix/Agentix、Teola、KVFlow、Continuum…）很拥挤，都不管正确性。
- 正确性侧 2026 年 7–11 月出现了几项相邻工作，各管一跳或一层：gateway 翻译的信息丢失测试（arXiv 2611.15543）、template 与 parser 耦合影响评测的测量研究（arXiv 2609.03966）、跨 serving 栈探针、harness 对特定模型输出反应的 issue 研究（arXiv 2607.15684）、vLLM parser 的流式一致性套件、K2 Vendor Verifier。
- **不能声称**"首次发现 serving 接口会搞坏 agent"。**看起来还能声称**：首个跨层、多轮、带故障与委托、能归因到层的自动化测试。这一带半年内变化很快，投稿前要重新搜一遍，并通读最近的四五篇全文。

## 6. 还没做的 / 接手时先看这些

1. **新颖性**：T2–T5 里的每个现象都要对着 issue tracker 查是否已报；目前我只确认了 T3d 是已知问题的组合，其余未查。
2. **真实模型确认**：傀儡的输出要用真实模型（强制解码或录制回放）确认可达，尤其是 T5 的 in-band 标记和 T2 的空白漂移。
3. **严格后端上的毒化**：T3 只在 Qwen3 上跑；换成 MiniMax-M2、gpt-oss（Harmony 渲染器，`Wire` 的"template 差分"推导不一定适用）、Mistral 后再跑 R3。
4. **负载维度**：傀儡的 `chunks` 参数可以模拟 delta 合并，只做了冒烟（每步 7 token），还没系统扫。
5. **更多链路**：LiteLLM proxy 模式、Claude Code 走 vLLM `/v1/messages`、Codex 走 `/v1/responses`、OpenHands / Cline；coding agent 有 compaction 和 sub-agent，是 I3/I4 最密集的地方。
6. **其他前端**：llama.cpp / Ollama / SGLang 需要各自的 token 边界替换点，还没看。
7. **傀儡的局限**：忽略 grammar / structured output 约束和 stop 字符串；`tool_choice=required` 路径没覆盖。

## 7. 复现

```bash
source /bulk/agent-serving/venv/bin/activate
R=/bulk/agent-serving/run/start_puppet.sh        # <port> <logname> <vllm serve 参数…>
$R 18000 puppet_qwen3   --model Qwen/Qwen3-8B --enable-auto-tool-choice --tool-call-parser hermes --reasoning-parser qwen3
$R 18001 puppet_llama33 --model unsloth/Llama-3.3-70B-Instruct --enable-auto-tool-choice --tool-call-parser llama3_json
$R 18002 puppet_gemma4  --model unsloth/gemma-4-12b-it --enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4

cd ~/agent-serving-study/trials/t1_template_matrix && python matrix.py -v && python matrix_live.py
cd ~/agent-serving-study/trials/puppet
python t2_chain_oracles.py; python t3_fault_persistence.py; python t3c_truncation_sweep.py
python t3d_truncated_exec.py; python t4_delegation.py; python t5_explore.py
```

- 傀儡：`trials/puppet/puppet_vllm.py`（约 250 行；控制面 `POST /puppet/script`、`GET /puppet/trace`、`POST /puppet/reset`）。
- 环境在 `/bulk/agent-serving/`：`venv/`、`hf/`（只有 tokenizer 和 config）、`templates/`（39 个 chat template）、`src-vllm/`（v0.34.0 源码，只读参考）、`run/`（日志、pid、结果 JSON）。
- 停服务：`kill $(cat /bulk/agent-serving/run/puppet_*.pid)`。
