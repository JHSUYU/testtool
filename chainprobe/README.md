# chainprobe

> **2026-11-25：重点已转到对话级（多轮 / 父子 agent / 跨后端）。请先看 [`conv/README.md`](conv/README.md)。**
> 本文件以下内容是单次响应层（parser / template / grammar 关系）的第四轮状态，代码仍可用（puppet engine、
> 后端 zoo、标定都被 `conv/` 复用），但论文不再围绕它。

# chainprobe — 当前状态（第四轮，2026-11-25）

整链测试工具：真实 agent 框架 → 真实 SDK/网关 → 真实 vLLM 前端 → 傀儡（代替引擎）。无 GPU、不加载权重。
**以 §0 为准**；§1 之后是第二、三轮的记录，其中的数字（392 / 148 / 317 等）已被本轮取代。

## 0. 第四轮：改了什么、现在的结果

入口：`python cli.py <stage>`（`python cli.py --help` 列出全部阶段；`python cli.py all` 约 20 分钟）。

### 0.1 新增的关系（都来自 `../study/findings.md` 的 finding）

| 关系 | 来自 | 做法 | 文件 |
|---|---|---|---|
| G 约束路径 | F7：12.1% 的缺陷在 constrained 路径 | `tool_choice=required/named` 时前端会给引擎附一个 grammar（structural tag 或 JSON schema）。傀儡把它记下来；测试器按 grammar 打印行为，再用 xgrammar 判定文本确实在语言里（只用被接受的文本），然后要求 parser 读回来。被 grammar 接受的文本不存在"模型会不会这样写"的问题 | `constrain.py` `fc.py` `fc_report.py` |
| S schema 等价写法 | F7：7.7% 由 tool schema 触发；F9：lossy conversion | 同一份模型输出，参数类型分别写成 `{"type":..}`、可空类型数组、`anyOf`、`allOf`、`$ref`，返回的参数不应变化 | `fe.py`（`SC1/SC2`） |
| P token 拼写 | 审计发现的问题 | 模型"引用"一个标记时，可能发出控制 token，也可能用普通 token 拼出同样的字符。傀儡对标了哨兵（U+E000…U+E001）的数据区段改用普通 token 编码。带内标记类候选只有在普通拼写下仍出错才计入 | `puppet_vllm.py`（`_encode`）、`fe.py`（`plainify`，`TP` 记录） |

### 0.2 新增的防护（都来自两次抽样审计）

- **template 单射性**：把行为里的一个带类型的值换成"长得一样的字符串"（`2` ↔ `"2"`）再打印一次；若两次打印相同，任何 parser 都无法恢复类型，该行为在这个后端上丢弃，不再怪到 parser 头上。
- **正文/思考可区分**：有的格式把调用前的文字打印进 reasoning 通道；这种后端上"调用旁的文字"类行为丢弃。
- **截断类按症状拆分**：只有"返回了参数为合法 JSON、但与真值不同的调用"才算"截断的调用被当作调用返回"；截断后报 4xx/5xx 单列；
  `finish_reason` 不是 `length` 单列（且因为是共享代码只计一次）；非流式返回残缺参数 + `length` 是 API 规定的行为，不计。
- **schema 等价类按症状签名合并**：类型转换是共享代码，一个症状签名只计一次，不按 parser 计。
- **旧结果文件不再混入**：`fe.py all` / `fc.py all` 全量运行前会删掉本次没启动的后端的旧文件（之前 magistral 的旧文件被报告脚本读进去了）。

### 0.3 结果（`python tally.py` + `fc_report.py`；论文里的数字由 `../paper/gen_numbers.py` 从同一批文件生成）

| 系统 | 层 | 候选 |
|---|---|---:|
| vLLM 0.34.0 | tool / reasoning parser，auto 路径（53 个通过校准的后端） | 139 |
| | 只在 constrained 路径出现 | 3 |
| | 仅在真实模型输出下出现 | 4 |
| | Responses / Anthropic 端点 | 5 |
| | 请求侧 | 3 |
| SGLang 0.5.23 | 检测器 | 75 |
| mlx-lm 0.32.2 | 解析器 | 38 |
| Ollama 0.40.17 | 解析器 + 共用的参数解码 | 20 |
| 五个 agent 框架 | 对响应和历史的处理 | 9 |
| **合计** | | **296**（另有 9 个有歧义的不计） |

证据分档（互有重叠）：确定性复现 292（vLLM 的 150 个有自包含记录）；触发文本被前端自己的 grammar 接受 39；
真实模型输出原文复现 23；与别人后来报的 issue 相同 11；旧版本上找到、现在已消失 17（7 个对上修复提交）；
vLLM 的 139 个 parser 候选在 main（`51bb4b5844`）上 139 个仍在。**维护者确认：0（没有提交）。**

哪条关系找到了什么（vLLM auto 路径 139 个，`ablation.json`）：只看报错 6；无真值的流/非流差分 75；
真值 + 非流式 89 → +流式逐 token 101 → +其他分片 107 → +逐 token 截断 133 → +schema 写法 137 → +模板开关 139。

constrained 路径：65 个后端里 33 个给 structural tag、23 个给 JSON schema、9 个不加约束或直接拒绝；生成并认证了 1,803 个测试；
42 个候选 = 39 个与 auto 路径相同 + 3 个新增（其中一个是"6 个 parser 在 required/named 下既不加约束也不报错"）。
7 个 parser 的 template 打印结果不被自己的 grammar 接受（只报告，不计数）。14 个（后端, 模式）没过基线被隔离。

整链（`chain_report.txt`、`chain_report2.txt`，两组结果用同一个基线门控）：52,934 次运行、48 个后端；非干净格 4,289 个中
44.5% 执行了错误动作、51.5% 静默丢失、4.0% 响亮；第一轮被静默错误处理且进入第二轮的会话里 60.3% 把坏历史回放给模型。

### 0.4 审计记录（工具自己错在哪）

- 第一次（上一版结果里随机 40 个 vLLM 候选，`/bulk/agent-serving/cp/audit_ids.json`）：26 个明确成立；5 个不成立
  （2 个是 template 把整数/对象打印成字符串，3 个归错了类）；9 个依赖"被引用的标记是控制 token"。→ 0.2 的前三项防护和关系 P。
  修正后：5 个里 4 个消失、1 个有了正确的见证；9 个里 8 个在普通 token 拼写下仍然成立。
- 第二次（修正后的结果里随机 20 个，`audit2_ids.json`）：19 个成立；1 个不成立（gpt-oss 的 template 把调用前的文字打印进
  analysis 通道，parser 把它当 reasoning 返回是对的）。→ "正文/思考可区分"防护。
- 两次审计都只覆盖 vLLM。SGLang / mlx-lm / Ollama 的候选**没有审计**，它们用的是同一套推导（带上述防护），但没有逐个看过。

### 0.5 召回：工具能否找到 study 里被修掉的 bug

study 的 commit 样本里有 18 个 vLLM 0.30.0 → 0.34.0 之间的 parser / constrained / 流式修复。在 0.30.0 上跑工具，找到 3 个
（InternLM2 流式丢字符 #60709；named + 空参数 #45290；DeepSeek V3 多行 JSON 参数 #60362——最后一个是靠 grammar 允许的排版变体找到的）。
没找到的 15 个：范围外 5（Rust 前端 2、logprob、derender、schema 嵌套上限）；行为目录里没有 7；被基线门控或校准遮住 2；
看到了但按规则不计 1（调用后的文字）。匹配按"组件 + 症状"人工判定，没有逐提交 bisect。判定记录在 `../paper/eval_manual.json`。

### 0.6 还没做 / 已知问题

1. 没有提交 issue，没有维护者确认。
2. 行为目录是召回的瓶颈：template 不会打印的合法格式变体、`response_format` × tools、参数名里的空白等都生成不了。
   study 里 format drift 占可识别根因的 14.9%，是下一步最该补的。
3. 基线门控会把"某条路径整体坏掉"当成推导错误隔离掉（召回实验里 #47512 就是这样漏的）。
4. `magistral` 后端会让 `fe.py` / `fc.py` 卡住，全量运行前先停掉它的傀儡。
5. 整链层的行为目录还是 21 步，没有并入前端层新增的行为；整链只跑两轮对话。
6. 其他三个 serving 系统只测到 parser 一层，没有走它们的 HTTP 前端；llama.cpp 没接。
7. `../reports/` 里的 21 份 issue 草稿是第三轮生成的，没有按本轮口径重新生成。

---

# （第二、三轮记录）chainprobe — 第二轮迭代（2026-11-23）

整链测试工具原型：真实 agent 框架 → 真实 SDK/网关 → 真实 vLLM 前端 → 傀儡（代替 GPU）。无 GPU、不加载权重。
第一轮的记录在本文件 §7；issue study 的第二轮在 `../study/v2-vllm-population/study-v2.md`。

**当前结果（第三轮，同日）**：四个 serving 系统 + 五个 agent 框架，保守去重后 **317 个候选缺陷**（另有 9 个按规范有歧义的不计入）。

| 系统 | 层 | 候选数 |
|---|---|---:|
| vLLM 0.34.0 | tool / reasoning parser（54 个后端） | 150 |
| vLLM 0.34.0 | 仅在真实模型输出下出现 | 4 |
| vLLM 0.34.0 | Responses 端点（普通调用返回 500 / 调用丢失，chat 端点正常） | 4 |
| vLLM 0.34.0 | Anthropic Messages 端点（模型输出问题被答成 HTTP 400） | 1 |
| vLLM 0.34.0 | 请求侧（历史拼写） | 3 |
| SGLang 0.5.23 | 工具检测器 75 + reasoning 检测器 4 + 仅真实输出 1 | 80 |
| mlx-lm 0.32.2 | 工具解析器 | 42 |
| Ollama 0.40.17 | 模型解析器 23 + 共用的参数解码 1 | 24 |
| LangGraph / Agents SDK / pydantic-ai / LlamaIndex / AutoGen | 框架 | 9 |

这些数字的可信度分三档，**没有一个经过维护者确认，也没有提交任何 issue**：

| 档 | 数量 | 含义 |
|---|---:|---|
| 确定性复现 | 314 / 317 | 重跑 3 次结果一致；vLLM 的每个候选有一份自包含记录（`/bulk/agent-serving/cp/repros/NNN.json`，只需模型输出原文 + 分片/截断参数） |
| 用真实模型输出复现 | 23 | 真实模型在 CPU 上贪心解码得到的输出原文，回放后出错（§4.4）；`../reports/` 里有 21 份可供审阅的 issue 草稿 |
| 与已报告的 bug 相同 | 11（仅 vLLM 做了比对） | 工具独立重新发现了已有人报告的问题，可视为这类发现"确实是 bug"的旁证 |

| 上游已修复（独立重新发现） | 2（当前版本）+ 27（回溯旧版本，§4.8） | SGLang v0.5.23 上的 Gemma4 检测器两个候选，在 main 上被两个标为 `[Fix]` 的提交修掉（#51592、#51616，2026-11-20） |
| 在今天的 main 上仍可复现 | vLLM 148/150、mlx-lm 42/42、Ollama 29/29（合并前口径）、SGLang 其余全部 | 用各项目 2026-11-21 至 23 的 main 源码重跑同一批用例（§4.7）。说明这些不是已被修掉的旧问题 |

其余约 280 个只有"确定性复现"这一档：输入是由 template 推导出的模型输出，真实模型是否会这样输出没有逐个验证。
请把 317 读作"可复现的候选"，不是"确认的 bug"。

## 1. 设计流水线（参照 NSDI'26 "Who Watches the Watchers?"）

失败研究 → 触发条件统计 → 已有工具的缺口 → 由统计驱动的工具 → 新 bug。对应到这里：

| issue study 的发现（`../study/v2-vllm-population/study-v2.md`） | 工具里对应的设计 |
|---|---|
| 前端 bug 的主体是按模型分的 parser 缺陷：47 个 parser 组件、44 个模型家族，长尾 | 后端库覆盖全部 parser；行为字母表从每个后端自己的 template **自动派生**，不为单个 parser 写用例 |
| 58.6% 需要特定模型行为（reasoning 25.9%、非预期格式 12.9%） | 傀儡后端：只替换 `EngineCoreClient`，让"模型"按脚本输出；37 种行为，其中 9 种与 reasoning 有关 |
| 38.8% 只在流式出现 | 每个行为跑非流式 + 9 种流式分片；流式结果必须与分片方式无关 |
| 63.8% 静默，其中 25.0% 是错误动作 | oracle 以傀儡的真实输出为 ground truth，不依赖报错；整链层看工具实际执行了什么 |
| 多轮问题报在下游（框架 50 条里 41 条），vLLM 自己只有 2.6% | 整链实验把前端缺陷接到真实框架上，并多看一轮：下一轮模型实际看到的 prompt 对不对 |
| 请求侧（客户端发回的历史）在第一轮样本里占 46.2% | `spell.py`：同一段对话的 36 种合法写法，渲染结果必须一致 |

## 2. 五条关系（oracle）

傀儡控制了模型边界，HTTP 边界和工具执行也都可观察，所以可以不靠"崩没崩"来判定：

| 关系 | 含义 | 实现 | 是否需要论证可达性 |
|---|---|---|---|
| T 真值 | 前端返回的调用/正文/思考 == 模型实际输出的 | `fe.py` | 行为由模型决定的需要（§4.4） |
| M 模式 | 非流式 == 流式 | `fe.py` | 同上 |
| K 分片 | 流式结果与引擎每步吐几个 token 无关 | `fe.py`，9 种分片 | **不需要**：分片由负载决定 |
| X 截断 | 没输出完的调用，在**任何**截断点都不能被当成完整调用返回 | `fe.py`，逐 token 扫描 | **不需要**：`max_tokens` 可在任意位置截断 |
| E 拼写等价 | 同一段历史的不同合法写法，渲染出的 prompt 相同 | `spell.py` | **不需要**：只涉及请求 |
| R 往返（多轮） | 第 N+1 轮模型看到的历史 == 用同一前端渲染"真实历史"得到的 | `core.py` 的 template-relative oracle | 取决于第 N 轮的行为 |
| A 动作 | 工具实际执行的 == 模型完整发出的 | `core.py`，探针工具 | 同上 |

## 3. 组件

| 文件 | 作用 |
|---|---|
| `puppet_vllm.py` | 傀儡。本轮新增：自动去掉 template 的轮次结束标记、template 开关（knob）发现、按请求的 `chat_template_kwargs` 生成输出 |
| `backends.py` + `zoo_candidates.json` | 后端库：74 个（模型 template, tool parser, reasoning parser）组合。67 个能启动，54 个通过校准 |
| `fe.py` / `fe_report.py` | **本轮新增**。前端层测试：关系 T/M/K/X + template 开关；去重成候选缺陷 |
| `spell.py` | **本轮新增**。请求侧拼写等价（关系 E） |
| `record.py` / `delims.py` | **本轮新增**。真实模型离线录制 + 回放，验证可达性；按分隔符的 token 类型给带内类候选分层 |
| `core.py` `drivers.py` `explore.py` `chain_report.py` | 整链：8 条链（手写循环、LiteLLM、LangGraph、Agents SDK × 流式/非流式）× 调度；关系 R/A |
| `edges.py` | 跨模型委托边（第一轮） |

去重规则（`fe_report.py`）：
- 原始计数 = parser 模块 × 行为家族 × 代码路径（流式/非流式）。同一模块的别名（glm45/glm47 等）算一次。
- **保守计数 = parser 模块 × 根因类别**，流式/非流式合并；同一类的多个行为（如"结束标签在参数里""起始标签在参数里""像调用的片段在参数里"）合并；
  若某 parser 的普通单次调用在某些分片下就坏了，它所有流式独有的发现都并入"分片"这一个根因。
- 不计入：模型格式偏差类（调用后还有文字、不存在的工具名）；基线没过的后端路径（13 个，多半是傀儡推导格式与真实格式不符）。

## 4. 第二轮结果

### 4.1 前端层（`fe.py`，约 1 分钟，22,141 条记录）

原始 392 → 合并流式/非流式 246 → **保守 148**（涉及 65 个 parser 组件；110 个两条路径都有，24 个只在流式，14 个只在非流式）。
392 个原始候选里 115 个与分片方式有关。

| 根因类别 | 数量 | 说明 |
|---|---:|---|
| 工具分隔符出现在参数里 | 37 | 参数值含本格式的起始/结束标签或一段像调用的文本 → 调用被丢、参数被截断、或多出一个没人请求的调用 |
| 被截断的调用仍被当作调用返回 | 27 | `max_tokens` 截在调用中间，前端返回 `finish_reason=length`，但 `tool_calls` 里有一个参数是合法 JSON 的调用（parser 自己补全的）；有的连工具名都是半截（`get`） |
| reasoning 结束后又出现 think 标签 | 25 | 正文或参数里提到 `</think>` → 正文丢失、参数里的标签被删 |
| 正文里提到工具标签 | 21 | 标签之后的回答被静默丢掉 |
| 多个调用 | 9 | 并行/重复调用被合并或丢失 |
| 调用旁边的文字 | 8 | 调用前的说明文字丢失或混入 |
| 参数类型保真 | 5 | 数字/null 变字符串等 |
| 单次调用（分片） | 4 | deepseek_v3、deepseek_v31、jamba、xlam：每步多个 token 时普通调用就出错（参数重复、丢失） |
| 工具名字符 | 3 | `mcp__fs__read-file` 这类带连字符的名字解析不了，调用静默消失 |
| 参数空白保真 | 3 | 字符串首尾的空格/换行被去掉（对"精确匹配替换"类编辑工具是静默错误） |
| 其他 | 6 | 转义 2、enable_thinking 开关 2、零参数调用 1、思考+正文+调用组合 1 |
| （不计入）调用标记出现在思考里 | 9 | 思考里提到的调用被当真执行；按规范有歧义 |

### 4.2 请求侧（`spell.py`，4,051 次检查，49 秒，首批 13 个后端）

vLLM 0.34 的请求归一化相当稳。真正的异常只有 3 处：MiniMax-M2 的 template 静默丢弃第二条 system 消息；
Gemma 4 的 template 静默丢弃孤儿 tool 结果；gpt-oss 的历史里参数字符串不做归一化。
（"新增 user 消息后丢 reasoning"是 template 的设计，不算。）**这是一个反面结果**，和 issue 总体样本一致：问题在响应侧。

### 4.3 整链（`explore.py`，33,869 次运行；基线不干净的 6 个后端剔除后 48 个后端、30,248 次）

单步行为在 agent 层的后果（格 = 后端 × 链）：

| 模型行为 | 格数 | 干净 | 执行了错误动作 | 静默丢失 | 响亮失败 |
|---|---:|---:|---:|---:|---:|
| I 参数里有像调用的文本 | 384 | 40 | **344** | 0 | 0 |
| M 参数里有结束标签 | 344 | 151 | **192** | 1 | 0 |
| X2 调用在 75% 处被截断 | 384 | 121 | **135** | 116 | 12 |
| XP 并行调用被截断 | 368 | 154 | **150** | 56 | 8 |
| F 正文提到起始标签 | 344 | 228 | 0 | 115 | 1 |
| E 空输出 / K 只有思考 | 384 / 216 | 0 / 0 | 0 | **384 / 216** | 0 |
| G 引擎报错 | 384 | 0 | 0 | 0 | **384** |
| C 普通单次调用（对照） | 384 | 383 | 0 | 1 | 0 |

- 除"引擎报错"外的 2,445 个非干净格：**44.4% 执行了错误动作，50.3% 静默丢失，5.3% 响亮失败**。四种客户端都不看 `finish_reason`。
- **多轮传播**：第一轮被静默错误处理、且会话进入第二轮的 2,904 次运行中，**58.8% 把被破坏的历史原样回放给模型**
  （模型看到自己"调用过"一个它没调用的工具、或参数已被改写的调用），39.1% 无进一步可见影响，1.5% 第二轮响亮失败。
  这把"单轮 parser 缺陷"和"下游报告的多轮会话问题"连了起来。
- 客户端侧在几乎所有后端上都成立的：空输出/只有思考被当作成功返回（52–53 个后端）；截断的调用被执行
  （LangGraph 47 个后端，Agents SDK 31 个，LiteLLM 和手写循环各 27 个）；LangGraph 丢 reasoning（28 个后端）。

### 4.4 可达性：用真实模型的输出复现（`record.py`，CPU，贪心解码）

| 类别 | Qwen3-0.6B（hermes + qwen3） | LFM2-1.2B（lfm2） |
|---|---|---|
| 参数里有结束标签 | **复现**（三种模式） | 模型没有抄出标签 |
| 参数里有起始标签 | **复现**（三种模式；非流式把思考内容当正文返回） | 模型没有抄出标签 |
| 正文提到起始标签 | **复现**（流式） | 模型没有抄出标签 |
| 带连字符的工具名 | 前端正确 | **复现**：非流式把原始标记当正文返回；流式返回空 |
| think 标签在参数/正文里 | 模型没有抄出 `</think>` | 不适用 |
| 字符串首尾空白 | 模型没有保留原样 | 模型没有保留原样 |

要点：**带内标记类（共 83 个候选）的可达性取决于模型**。Qwen 的 `<tool_call>` 是普通 added token，模型会照抄；LFM2 的分隔符是
特殊 token，1.2B 模型抄不出来。所以这三类不能按 83 个算已确认，需要逐个后端用真实模型验证，或至少按"分隔符是不是特殊 token"分层。
分片（K）、截断（X）和请求侧（E）不受这个问题影响。

静态分层（`delims.py`，看每个后端的分隔符在 tokenizer 里是什么）：83 个带内候选里，66 个的分隔符是普通文本或非特殊的 added token
（和 Qwen 的 `<tool_call>` 同类），15 个是特殊控制 token，2 个未知。这只是代理指标：Qwen3 的 `</think>` 也是非特殊 added token，
但 0.6B 模型没有抄出来。

### 4.5 与已有 issue 的重合

子 agent 把 157 个候选（148 + 9 个有歧义的）与 2026-05 至 11 月的 1,557 条 vLLM bug issue 做了匹配（`/bulk/agent-serving/cp/novelty.json`）：

| 匹配程度 | 数量 | 含义 |
|---|---:|---|
| same | 11 | 同一个 parser、同一个触发条件已有人报过（hermes 的三类、olmo3、internlm、deepseek_v41/glm47/qwen3_coder 的截断、gemma4 类型、qwen3 reasoning 的 think 标签） |
| related | 77 | 同一个 parser 的相邻症状，或同一根因报在共享实现/同格式的兄弟 parser 上 |
| none | 69 | 这个池子里没找到 |

- 被引用最多的是 vllm#61206（31 次）、#62051（19 次）、#63309（12 次）：**同一类缺陷在一个 parser 上被报告和修复，其他 parser 上原样存在**。
  这正是 issue study 的"长尾"发现在工具结果上的体现，也是这个工具相对于"等用户一个个报"的价值所在。
- 如果把"这一类在任何 parser 上被报过"都算相关，69 个 none 里有 61 个会变成 related；**类别本身从未被报过的只有 8 个**
  （参数空白 3、参数转义 2、enable_thinking 开关 2、gemma4 的思考+正文+调用组合 1）。
- 所以更准确的说法是：工具找到的大多是**已知缺陷类别在未被报告的 parser 上的新实例**，全新类别很少。
- "none"不等于新 bug：只查了一个仓库、一个时间窗，没查 PR 和更早的 issue；有 14 条引用的 issue 不在本地池里，只是从别的 issue 的提及中得知。
- 一个值得跟进的点：qwen3_coder/qwen3_xml 的"正文提到标签"据 #58227 说 10 月已修，但在被测的 v0.34.0 上仍能触发。

### 4.6 第三轮新增（确认 + 扩面）

**确认。**
- `confirm.py`：每个 vLLM 候选重跑 3 次，再只用"模型输出原文 + 分片/截断参数"回放一次。150 个里 147 个确定性且自包含。
- `realcheck.py` / `real_report.py`：11 个真实模型（Qwen3-0.6B/8B、Qwen2.5-0.5B、LFM2-1.2B、MiniCPM5-1B、Granite 4.0-micro、Granite 4.2-3B、
  xLAM-2-3B、Gemma-4-E2B、Olmo-3-7B、Hermes-3-3B）在 CPU 上各跑 13 个任务，把输出原文回放。"分片"和"截断"两条关系不需要人工真值，
  所以对真实输出也成立：
  - 截断的调用被当作调用返回：gemma4（非流式也会，工具名是半截的 `get`）、granite 4.2（`get_`）、minicpm5、hermes（Qwen2.5 / Qwen3）；
  - 流式分片：xlam（每步 ≥2 个 token 参数就重复）、minicpm5（整段一步到达时调用消失）；
  - 带内标记：hermes（Qwen3-0.6B、Qwen3-8B）、granite4、minicpm5；
  - 带连字符的工具名：lfm2、olmo3；类型：gemma4 把模型写的裸数字 `1.5` 返回成字符串。
  - 没复现的：Hermes-3-3B 在这些任务上根本不发调用；小模型抄不出 `</think>`；LFM2 抄不出自己的分隔符。
- `../reports/`：21 份 issue 草稿（含 prompt、模型输出原文、实际/期望），**未提交**。

**扩面。**
- `fe_api.py`：同一份模型输出走 chat / Responses / Anthropic Messages 三个端点。API 特有的问题很少但严重：Responses 端点在 hy_v4、internlm、
  minicpm5 三个 parser 上对普通调用返回 500，在 hy_v3 上丢调用；Anthropic 端点把 parser 产生的非法参数答成 400。
- `sg.py` / `sg_reason.py`：SGLang 的检测器是纯 Python，按它的 serving 层的调用方式直接驱动（`has_tool_call` + `parse_non_stream`；
  `parse_stream_chunk` + `parse_stream_end`）。25 个检测器基线干净，75 + 4 个候选。例子：DeepSeek V4 / MiniCPM5 去掉字符串参数首尾空白；
  MiniMax-M2 把字符串 `"null"` 变成 `null`；GLM 把 `"true"` 变成 `"True"`；Hermes / Qwen 检测器在整段输出一步到达时返回空参数
  （后者用真实的 Qwen2.5 输出复现）。
- `mlxp.py`：mlx-lm 的 13 个解析器，42 个候选。它的 server 会把没闭合的调用文本也送去解析（截断的调用被返回）；longcat 解析器在三种输入上抛
  `AttributeError`（server 只捕获 `ValueError` / `JSONDecodeError`）。
- `olp.py`：Ollama 的解析器是 Go 写的，在它的 `model/parsers` 包里放了一个探针测试（`zz_probe_test.go`），按 `Init` + 逐块 `Add(chunk, done)` 驱动。
  10 个解析器基线干净，24 个候选。其中一个是所有解析器共用的：工具参数里大于 2^53 的整数丢精度（解成 float64）。
  与其他系统不同，Ollama 对带内标记多数是**报错**（整次响应失败）而不是静默丢失。gemma4 解析器的截断问题用真实的 Gemma-4-E2B 输出复现。
- 新增三个框架（pydantic-ai、LlamaIndex、AutoGen，装在 `/bulk/agent-serving/venv2`）：25,323 次整链运行，结论与前四条链一致——
  非干净格里 42.9% 执行了错误动作、54.1% 静默丢失、3.0% 响亮失败；第一轮被静默错误处理后 64.7% 把坏历史回放给模型。
  计入的框架侧候选只有 9 个：五个框架都不看 `finish_reason=length`（5）；LangGraph、LlamaIndex、AutoGen 回放时丢 reasoning（3）；
  pydantic-ai 流式把调用前的文字当成最终答案（1）。"空输出/只有思考被当作成功返回"在五个框架上都成立，但更像设计缺口，没有计入。
- 新增三种 reasoning 行为（思考被 `max_tokens` 截断、只有思考、思考里有 JSON 文本）只多出 1 个候选：reasoning parser 在这几种情况下是稳的。

**计数口径。** `tally.py` 汇总。跨系统不去重（SGLang、mlx-lm 的很多解析器是 vLLM 对应 parser 的移植，但代码独立，修复也独立）。
没有计入：9 个有歧义的；框架的"空输出当成功"；mlx-lm 里依赖其自身 reasoning 处理的三类（测试器没有建模）；
SGLang 里基线没过的 7 个检测器；Anthropic 流式端点把截断调用的空参数呈现为 `{}`（协议本身如此）。

### 4.7 对照上游 main（不提交 issue 也能拿到的确认证据）

思路：把被测版本换成各项目当天的 main 源码，重跑同一批用例。候选在 main 上消失、且对应文件有修复提交 → 维护者已把它当 bug 修了。

| 项目 | 被测版本 → main | 结果 |
|---|---|---|
| SGLang | v0.5.23（11-02）→ `563813c0d6`（11-23） | Gemma4 检测器的"并行调用参数被拼接"和"调用旁的文字丢失"消失，对应提交 `[Fix] function_call: Use call order for Gemma4 streaming tool indices (#51592)`、`[Fix] function_call: Preserve text between and after Gemma 4 tool calls (#51616)`。前者我还用真实 Gemma-4-E2B 输出在 v0.5.23 上复现过。其余候选仍在 |
| vLLM | 0.34.0（11-16）→ `51bb4b5844`（11-23） | 傀儡可以直接从 main 源码启动（`VLLM_SRC=... python backends.py up all`）。150 个候选里 148 个仍可复现；消失的 2 个（hy_v4 多调用、xlam 截断）找不到对应的修复提交，不算确认 |
| mlx-lm | v0.32.2 → `1bf8da05a1`（11-21） | 42 个全部仍在 |
| Ollama | v0.40.17 → `318ee284aa`（11-22） | 29 个全部仍在 |

与已有 issue 相同的 11 个 vLLM 候选，对应的 issue 目前都是 open（其中一个另有一条相关 issue 已按 completed 关闭）。

所以"经维护者确认"的硬证据目前是：**2 个被上游独立修复，11 个与 open 的 issue 相同**。要让其余的进入这一档，只能提交给维护者。

### 4.8 回溯旧版本：工具能否找到"后来被维护者修掉"的 bug

同样的用例跑在各项目的旧版本源码上（`VLLM_SRC` / `SG_SRC` / `MLX_SRC` / `OLLAMA_SRC` + `TAG`），看哪些候选在旧版本存在、在当前版本和 main 上都消失。
这是不提交 issue 也能得到的"维护者确认"：这些是真实存在过、并被当作 bug 修复的问题。

| 项目 | 旧版本 | 旧版本上的候选 | 之后消失的 | 找到的对应修复提交 |
|---|---|---:|---:|---|
| vLLM | v0.30.0（09-22，37 个后端可校准） | 122 | 16 | internlm2 的 4 个 ↔ `[Bugfix] Fix InternLM2 tool parser dropping characters from streamed arguments (#60709)`；其余 12 个（其中 7 个 parser 的"截断的调用被返回"）没有逐个找到提交 |
| SGLang | v0.5.15（07-10） | 41 | 2 | GLM4.7 类型 ↔ `[Fix] Preserve GLM tool argument types across JSON Schema unions (#39136)`；LFM2 类型 ↔ `Fix LFM 2 tool parser (#27614)` |
| SGLang | v0.5.23 → main | 75 | 2 | Gemma4 两个 ↔ #51592、#51616（§4.7） |
| mlx-lm | v0.31.3（04-22） | 32 | 6 | mistral 多调用 ↔ `Fix Mistral tool parser dropping parallel/multiple tool calls (#1448)`；pythonic ↔ `fix: handle single-quoted values with commas in pythonic tool parser (#1796)` 等 |
| Ollama | v0.34.0（09-05） | 28 | 1 | 未找到明确的修复提交，不计 |

合计 **27 个**候选属于"旧版本有、现在没有"，其中约 **12 个**能对上标题明确的修复提交。文件 `/bulk/agent-serving/cp/fe_hist_fixed.json`、`hist_fixed.json`。
注意方向：这证明的是工具**能找到**会被维护者修复的那类问题，不是说当前版本上的 317 个已经被确认。

## 5. 工具自身的问题

- 新增后端一开始有大量误报，原因都在傀儡：把 template 的轮次结束标记（`<|im_end|>`、`</assistant>`）当成模型输出；
  回退路径把生成提示的尾巴带进了输出；`tool_choice=required/named` 的期望格式因 parser 而异。前两个已修，第三个本轮直接去掉了这项测试。
- 13 个后端没通过校准（template 渲染出的调用，parser 自己读不回来），7 个启动失败（模型配置校验、缺 `cohere_melody`）。
  没通过校准有两种可能：傀儡推导错了，或者 template 与 parser 确实不对称（Mistral、Phi-4-mini 属于后者）。没有逐个分辨。
- 13 个后端路径基线不过，被隔离不计。其中可能有真 bug（比如某个 parser 的流式路径整体不工作），也没有逐个看。
- "think 标签"类里，正文提到**起始**标签后内容被归入思考，对能中途思考的模型是否算 bug 有争议。
- 整链层的字母表还是第一轮的 21 步，没有并入本轮新增的行为（空白、类型、工具名等）。

## 6. 没做的

1. 逐条人工确认 + 提交。317 是可复现的候选数，不是确认数。**2026-11-23 的决定：暂不提交 issue**，现阶段按"可复现候选 + 回溯旧版本被修复的 27 个"表述。
2. 可达性：除 Qwen3、LFM2 外都没有真实模型验证。能在 CPU 上跑的小模型还有 Granite 4、MiniCPM5、Llama-3.2-1B、Gemma 4 小号等。
3. `tool_choice=required/named`、structured output 与工具的组合（issue 总体样本里占 9.5%）。
4. Responses / Anthropic Messages 端点（issue 里各有几条；Codex、Claude Code 走这两个端点）。
5. llama.cpp（C++）的解析器还没接；SGLang、mlx-lm、Ollama 只测了解析器，没有走它们完整的 HTTP 前端。
6. 多 agent 拓扑；`chunks` 的更细扫描；最小化。

## 7. 第一轮记录（13 个后端，保留备查）

7,536 次整链运行；发现：截断的调用被执行（与输出格式相关：JSON 格式靠"残缺 JSON 不合法"侥幸挡住，XML/键值格式的 parser 会补全）、
参数含带内标记、正文提到起始标签、gemma4 嵌套类型、gemma4 思考+正文+调用、DeepSeek-V3 默认 template 看不到自己的调用、
LangGraph 丢 reasoning、gpt-oss 非 ASCII 转义、跨模型边（并行调用历史被 Llama-3.3 拒绝）。跨模型边上 C/N/Z/U 四种形状在 156 条边全部通过。

## 8. 运行

```bash
source /bulk/agent-serving/venv/bin/activate && cd ~/agent-serving-study/chainprobe
python backends.py fetch all && python backends.py up all        # 约 2 分钟；7 个会启动失败
python fe.py all && python fe_report.py -v                       # 前端层，约 1 分钟
python spell.py qwen3 qwen25 hermes3 llama33 gemma4 qwen3coder deepseekv3 kimik2 glm45 minimaxm2 granite4 gptoss lfm2
python explore.py all --pairs && python chain_report.py          # 整链，约 15 分钟
HF_HOME=/bulk/agent-serving/hf HF_HUB_OFFLINE=1 python record.py Qwen/Qwen3-0.6B qwen3    # 真实模型复现
python fe_api.py all && python fe_api.py report                  # 三个 API 端点的等价性
python confirm.py                                                # 确定性 + 自包含复现记录
python sg.py && python sg_reason.py && python mlxp.py && python olp.py   # SGLang / mlx-lm / Ollama（源码和 Go 工具链在 /bulk/agent-serving/sut/）
python realcheck.py <hf-model> <backend> && python real_report.py && python real_cross.py     # 真实模型
CP_RES=/bulk/agent-serving/cp/results2 /bulk/agent-serving/venv2/bin/python explore.py all --pairs --drivers=pydanticai,pydanticai-stream,llamaindex,llamaindex-stream,autogen,autogen-stream
python tally.py && python mkreports.py                           # 汇总；生成 ../reports/ 草稿
python backends.py down all
```
结果目录 `/bulk/agent-serving/cp/`：`fe/*.jsonl`、`fe_bugs.json`、`fe_bugs_conservative.json`、`fe_report.txt`、`spell.json`、
`results/*.jsonl`、`chain_summary.json`、`recorded/*.json`、`novelty.json`。
