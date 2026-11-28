# conv/ — conversation-level testing (the focus of the paper)

单次响应的 parser 测试（上一级目录的 `fe.py` / `fc.py` 等）不再是重点。这里的测试单元是**一整段对话**：
多个 user turn、每个 turn 里的 tool loop、父子 agent（可在不同后端）、注入的事件（截断、引擎错误、空响应、
工具异常、委派、hand-off、历史裁剪、会话重载、中途换后端），以及三种 API 方言。

## 思路

对话历史是长程 agent 唯一的持久状态，每一轮都要绕整条链一圈：
client store → SDK 重新序列化 → (gateway) → frontend 归一化 → chat template → model → parser → client。
没有任何组件"拥有"它。我们在链的两端同时观察（puppet 记录模型实际看到的 prompt 和实际吐出的文本；
probe tool 记录实际执行），检查七条不需要任何格式规范的不变量：

| 不变量 | 含义 |
|---|---|
| ACCEPT | 系统自己产生的历史不能被拒绝；拒绝后后续 turn 也失败 = wedge |
| LOG | client 发回的 assistant turn = server 当时的回答（文本、调用、参数、id、tool loop 内的 reasoning）；调用与结果配对 |
| CARRY | 请求里的每个 canary 都出现在模型的 prompt 里（reasoning 除外） |
| CLOSURE | 同一 agent 同一后端：prompt(k+1) 以 prompt(k) + 模型在 k 吐出的文本 开头（append-only） |
| ACT | 执行的工具 = 模型完整吐出的调用，恰好一次；被 token limit 截断的调用不得执行 |
| DELEGATE | 任务到达 helper，helper 的答案回到 lead，失败的 helper 不能被当成成功 |
| END | 每个 user turn 以模型的最终答案结束，模型调用次数与脚本一致 |

## 归因（三分法）

- **faithful client**（`echo.py`）：每种方言一个最小 agent loop，把 server 返回的东西原样发回，遇到 HTTP 错误、
  `finish_reason=length`、非 JSON 参数就老实报错。它也复现的违规 → **serving 侧**自己的问题
  （parse∘render 不是恒等，frontend 对自己的输出不是不动点）。
- LOG 显示 client 改了那一轮（丢 reasoning、改参数、改 id）→ **framework** 的问题。
- 只有 framework 触发、faithful client 干净、canonical 视图里请求又等于 server 的回答 → **interop**
  （template 对 client 不保留的 wire 细节敏感）。
- 只在非 chat 方言出现的 serving 侧问题 → 记在该**方言端点**（adapter）上，每个（端点，机制）只算一次。

## 计数（保守）

一个 finding = (owner, mechanism)。`findings.py` 把违规映射到固定的机制表，并且：

- 被拒绝请求、丢失的委派、提前结束的 run 之后的违规算**后果**，不归因；
- framework finding 需要在 ≥2 个后端格式上出现；serving 侧 finding 需要 faithful client 复现；interop 需要 ≥2 个框架；
- 库文档/代码明确写明的行为（`DOCUMENTED`，依据见 `ROOT_CAUSES.md`）**列出但不计数**；
- chat 方言没有 reasoning 字段导致的 "tool loop 内不回传 reasoning" 是接口缺口，单列不计数；
- puppet 自己拼不出某个动作（引擎报错且 message 为空）的对话直接丢弃；
- faithful client 上出现的 framework 类违规记为 anomaly，人工看，不计数。

**所有 finding 都未向上游报告，没有维护者确认。**

## 文件

| 文件 | 作用 |
|---|---|
| `common.py` | canary、probe tool、系统提示标记 |
| `scenarios.py` | 以事件为中心的短对话脚本（Table "Scenarios"） |
| `drivers.py` | 5 个框架的 driver（只用公开 API）+ 方言变体 `name@responses` / `name@anthropic` |
| `echo.py` | faithful client（chat / responses / anthropic） |
| `dialects.py` | 三种方言的请求/响应 → 统一的 chat 风格视图（检查器只看这个视图） |
| `run.py` | 跑对话、抓取每次模型调用（prompt、emission、请求、响应）、写结果；`one` / `batch` / `matrix` |
| `check.py` | 七条不变量 |
| `findings.py` | 违规 → finding（归因、去重、robust 规则）→ `conv_final.json` |
| `replay.py` | 把框架构造的历史原样发给所有其它后端（ACCEPT / CARRY / PARSE-after-history） |
| `truncprobe.py` | 每个后端在 tool call 被 token limit 截断时到底返回什么 |
| `determinism.py` | 随机抽任务重跑，比较违规集合 |
| `realcut.py` | 用真实模型输出复现截断类发现：`capture`（各客户端环境）→ `generate`（venv，真实权重，离线）→ `replay` → `report` |
| `mkreports.py` | 为每条计入的 finding 生成报告草稿 → `~/agent-serving-study/reports/conv/`（不提交） |
| `ROOT_CAUSES.md` | 8 个机制在已安装版本源码中的位置（子代理静态追踪，含对我们前提的更正） |

## 运行

```bash
cd ~/agent-serving-study/chainprobe
source /bulk/agent-serving/venv/bin/activate            # agents, langgraph(+anthropic), echo
python backends.py up all                               # puppet frontends（CPU，~1.3 GB/个）；magistral 会挂，别起
CORE=hermes3,qwen3,gemma4,llama33,kimik2,gptoss,glm45,minimaxm2,deepseekv31,granite4,lfm2,qwen3coder
python -m conv.run matrix --par=6 --be=$CORE --fw=agents,agents@responses,langgraph,langgraph@responses,langgraph@anthropic
/bulk/agent-serving/venv2/bin/python -m conv.run matrix --par=6 --be=$CORE \
    --fw=pydanticai,pydanticai@responses,pydanticai@anthropic,autogen,llamaindex,llamaindex@responses
python -m conv.run matrix --par=10 --fw=echo,echo@responses,echo@anthropic      # faithful client，全部格式
python -m conv.truncprobe
python -m conv.replay                                   # 全部后端；随后 python -m conv.replay report
python -m conv.findings [-v]                            # -> /bulk/agent-serving/cp/conv_final.json
python -m conv.determinism 150                          # 两个 venv 各跑一次
# 单个复现：
python -m conv.run one langgraph single hermes3 hermes3 --stream --only=fault-truncated-call
```

结果：`/bulk/agent-serving/cp/conv/<client>__<topology>__<lead>__<helper>__<n|s>[c].jsonl`（每行一段对话：违规 + 精简 trace）。

## 2026-11-25 晚的扩展（为把对话级发现做到 100+ 而加的真实覆盖）

**更多框架（共 27 个客户端）。** 除 `drivers.py` 里的 5 个，其余每个框架一个 `drv_<name>.py`（懒加载，接口：模块常量
`TOPOLOGIES`、`BUILTIN_DELEGATION`，函数 `make(topology, P, Cb, stream, compact)`）。这些 driver 由子代理编写并自测，
文件头里有各自依据的文档/源码行；**我没有逐行人工复核每个 driver**，但每个都必须满足"平凡场景按脚本跑通"的验收。

| 环境 | 框架 |
|---|---|
| `/bulk/agent-serving/venv` | agents, langgraph（+responses/anthropic 方言）, echo |
| `/bulk/agent-serving/venv2` | pydanticai, autogen, llamaindex |
| `/bulk/agent-serving/venv3` | strands, haystack, agno, adk, smolagents；LiteLLM 网关也从这里启动 |
| `/bulk/agent-serving/venv4` | semantickernel, msagent, camel, crewai, griptape, langroid（crewai 需要 protobuf≥6；装别的包会弄坏它） |
| `/bulk/agent-serving/venv5` | agentscope, lcclassic（LangChain 经典 AgentExecutor）；BeeAI 的 driver 未采用（`drv_beeai.py.not-used`：要关掉多个库默认设置才能跑通） |
| `/bulk/agent-serving/venv6` | ag2, qwenagent（原生工具调用路径在 8/12 个格式上因流式首个 delta 无 `arguments` 而崩溃，被准入规则排除） |
| `/bulk/agent-serving/venv7` | autogen02（经典 AutoGen 0.2；流式因 token 计数对未知模型名抛错被准入规则排除）, anthropicsdk（Anthropic SDK 的 tool runner，跑时设 `ASDK_THREAD=0`，名字写 `anthropicsdk@anthropic`）, vercelai（Vercel AI SDK，经 `conv/js/vercelai_bridge.mjs`，Node 在 `/bulk/agent-serving/node`） |
| `/bulk/agent-serving/venv8` | praisonai（需要 `praisonaiagents[llm]`；设 `HF_HUB_OFFLINE=1`，否则 litellm 会去 huggingface.co 取 tokenizer） |
| Node（`/bulk/agent-serving/node/<name>`，由 venv7 的 Python 驱动） | vercelai、openaiagentsjs、langgraphjs、openainode：`conv/js/<name>_bridge.mjs` 是桥接进程（JSON lines；工具执行回调到 Python 的 probe）。LangChain.js 流式时会去 `tiktoken.pages.dev` 下载编码表，桥接里已拦截非后端的请求 |

**框架自己的协议由脚本迁就，而不是 driver 改框架：** Driver 对象上可设
`final_call = (tool, arg)`（如 smolagents 必须以 `final_answer` 调用结束）、`tool_alias = {wire 名: probe 名}`
（Semantic Kernel 的 `tools-get_weather`、Griptape 的 `Probe_get_weather`）、`arg_unwrap`。`run.py` 据此改写脚本，
检查器仍按 probe 名工作。库用状态字段而非异常报告失败时，driver 负责 raise。

**网关这一跳。** `python -m conv.gateway` 生成 LiteLLM 配置并打印启动命令（本地开发模式、本地价格表，不外连）。
客户端名加 `+gw`（`echo+gw`、`echo@responses+gw`、`echo@anthropic+gw`）即经网关。归因：网关后出现、而直连的
faithful client 在该格式上没有的违规 → 网关的。

**fallback 拓扑。** 主后端出错时把同一请求转给另一种格式的后端，下一次请求又回到主后端（一个 tool loop 里混有两种
格式产生的 turn）。实现者：LiteLLM 的 router fallbacks（模型名 `a>b`）、Pydantic AI 的 `FallbackModel`、LangChain 的
`ModelFallbackMiddleware`。`python -m conv.run matrix --topo=fallback --fw=...`。

**准入规则（admission）。** `findings.py` 先看每个（客户端，格式，流式与否）组合上平凡的单 agent 对话
（long-loop / three-turns / rich-then-more）是否按脚本跑通；跑不通的组合整个不进入分析（多半是单次响应的 parser
问题，或客户端总是发 `stop` 序列把某些格式的流式解析弄坏）。被排除的组合记在 `conv_final.json` 的
`excluded_combinations` 里。

**新增的合并规则。** 同一框架里同一根因的多个症状只算一个 finding（agent-as-tool 的"截断/空"合并；CAMEL 的历史重排、
MS Agent Framework 的流式拆分各算一个）；"只有 reasoning 的 turn 消失"并入 reasoning 接口缺口不计数；共用同一个模型
模板的两个 zoo 条目只算一次；按设计用文本/摘要重放历史的框架（smolagents、Griptape、LangChain 经典）不做 LOG/CLOSURE 检查。

**上游已有报告的核对。** `findings_for_matching.json` 是导出的 finding 清单；`UPSTREAM_MATCHES_A.md` / `_B.md` 是两个子代理
只读检索各项目 tracker 的结果（13 个已被他人报告且仍 open，2 个被上游拒绝，15 个查不到）。`findings.py` 的 `DOCUMENTED`
里据此加入了被上游认定为有意的 5 条。

## 已知局限

- puppet 按"模型自己的 chat template 在 user 消息之后如何打印一个 assistant turn"来拼写输出；真实模型在空白上
  可能不同，这只影响 serving 侧的 whitespace 类 finding。
- 12 个格式 puppet 标定不出来（mistral、phi4mini、pythonic 等），未覆盖；functiongemma 标定时报错。
- compaction 下只检查任何裁剪都必须保持的东西（配对、接受、动作、终止）。
- gateway 这一跳只测了 LiteLLM + faithful client（框架没有经网关跑）；没有托管 provider；没有并发/竞态；token accounting 类缺陷不在不变量覆盖内。
- AutoGen 的 Anthropic client 与已装的 anthropic SDK 不兼容（`temperature` 参数），未测。
