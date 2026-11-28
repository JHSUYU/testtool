# 第三轮 issue study：finding → implication → 设计

数据：serving 侧 620 条在范围内的 issue、client 侧 203 条、216 个在范围内的 fix commit（漏斗见 `README.md`）。
数字全部来自 `v3/analysis/results.json`；百分比是 LLM 编码的估计值，待人工复核。

| # | Finding | Implication | chainprobe 里对应的设计 |
|---|---|---|---|
| F1 | 62.7% 的 serving 侧缺陷在"解释或约束模型输出"的三个组件：tool parser 36.9%、reasoning parser 13.7%、constrained 路径 12.1%；template + 请求归一化合计 13.4% | 主要精力放在响应路径 | 前端层测试以响应侧为主体；请求侧（拼写等价）是扩展 |
| F2 | 长尾：96 个不同的 parser 组件、55 个模型家族；最多的一个只占 11.0%，71 个组件各自不超过 3 条 | 给单个 parser 写的测试无法摊销 | 输入按后端自动派生；同一份行为目录跑在所有 parser 上 |
| F3 | 77.4% 静默；35.3% 是调用丢失或调用出错，其中 98.6% 静默；parser 类组件 84.1% 静默 | oracle 必须知道模型实际输出了什么 | 傀儡给出真值（关系 T）；整链层用探针工具看实际执行（关系 A） |
| F4 | 能判定触发条件的 489 条里 95.1% 只需"请求 + 模型输出文本 + 分片 + 截断点"即可确定性复现；只有 24 条依赖负载/采样/引擎状态 | 复现这些 bug 最难的是模型，而模型并不需要 | 傀儡引擎：只替换引擎，保留整个真实前端 |
| F5 | 77.1% 需要某种模型输出才会出现，51.3% 需要特定形态：reasoning 102、格式的合法变体 76、参数类型/结构 46、数据里出现格式标记 37、多个调用 25、截断或空 18、调用旁有文字 14；只有 10.8% 是"普通请求 + 普通输出" | 一个小的行为目录能覆盖多数触发条件；真实模型很少按需产生它们 | 41 个行为的目录 |
| F6 | 写明 delivery 的 362 条里 32.6% 只在流式、11.3% 只在非流式：43.9% 只存在于本应一致的两条路径之一；118 条仅流式的里有 33 条依赖分片 | 每个行为两种方式都跑并比较；每步一个 token 的常见测试设置会漏掉四分之一的流式缺陷 | 关系 M、K（9 种分片） |
| F7 | 请求侧条件：约束（tool_choice / response_format）11.3%、thinking 开关 10.5%、tool schema 7.7%、历史 8.9% | 同一份输出要在这些请求变体下重放；constrained 路径是一等目标 | 关系 G（语法认证）、关系 S（schema 等价写法）、模板开关 |
| F8 | 可识别根因的 464 条里第一位是 path divergence（25.2%）：逻辑在一条路径上对、在兄弟路径上缺失；29.0% 的报告自己就指出了兄弟路径 | 兄弟路径是免费的 oracle，不需要规范 | "一份真值，多条路径"：M、K、G、S、P、E、三个 API 端点 |
| F9 | 其余根因：format drift 14.9%、composition 13.6%、incremental state 9.9%、lossy conversion 9.1%、in-band 8.2%、end of stream 8.2% | 每个模式对应一类要脚本化的行为 | 数据里的标记、类型/空白敏感的参数、reasoning×调用×文字、多 token 一步、逐 token 截断（关系 X） |
| F10 | 修复是局部的且带测试，但缺陷照样复发：80.1% 的修复改了测试；78 个 parser 修复里 38 个只改一个模型专用文件、13 个把同一改动应用到多个 parser | 缺的不是测试，而是与 parser 无关的测试 | 格式从前端自身的 template 和 grammar 派生 |
| F11 | client 侧不同：25.6% 需要前面的轮次（serving 侧 10.2%）；49.8% 是响亮的；最常见症状是请求被服务端拒绝（28.1%，57 条里 39 条只在后续轮次出现）；首要根因是只对某一家 provider 成立的假设（26.1%） | 后果在一轮或多轮之后、在另一个项目的 issue tracker 里出现 | 接真实框架整链运行，多看一轮（关系 R） |

## 这一轮对之前判断的修正

- 第二轮说"前端 bug 主体是单轮、响应侧、按模型分的 parser 缺陷"，第三轮在 5 个 serving 项目上成立。
- 新出现、之前没有重视的两点：**path divergence 是第一根因**（之前把它分散在"流式独有""API 特有"里）；
  **constrained 路径占 12.1%**（之前因为误报把这类测试删掉了）。两者直接导致了工具本轮的新设计：
  兄弟路径等价作为组织原则，以及用前端自己的 grammar 给合成输出"认证可达性"。
- **format drift（14.9%）是工具目前覆盖不到的**：工具的格式来自前端自己的 template，生成不了 template 不会打印的合法变体。
  召回实验（论文 §6.4）的漏报主要来自这里。这是下一步最值得做的方向。

## 各项目的差异（提示：不要把总体比例套到单个项目上）

| 项目 | 在范围内 | 静默 | path divergence | 仅流式 |
|---|---:|---:|---:|---:|
| vLLM | 259 | 82.6% | 26.6% | 28.2% |
| llama.cpp | 130 | 56.2% | 6.9% | 6.9% |
| SGLang | 104 | 87.5% | 19.2% | 25.0% |
| Ollama | 95 | 83.2% | 18.9% | 8.4% |

llama.cpp 明显不同（更多响亮失败、很少 path divergence），可能与它用统一的 PEG 解析器、流式与非流式共用一套实现有关；这是一个值得在论文里讨论、但目前没有验证的解释。

---

# 第四轮（v4）：对话级 finding → implication → 设计（论文 §3 的来源）

| # | Finding（v4，304 个 in-scope issue） | Implication | `chainprobe/conv` 里对应的设计 |
|---|---|---|---|
| F1 | 对话坏在**事件**上：能判断 onset 的里面 62.5% 紧跟事件，13.5% 在第二个 turn，只有 14.2% 需要很长的对话 | 长度不是正确的测试轴；含有正确事件的短对话更有效 | `scenarios.py`：每个场景围绕一个注入事件 |
| F2 | 事件种类很少：compaction、resume、subagent、replay、retry 占 83.9%；五分之一涉及多个 agent | 少数几个算子就能覆盖大部分情境 | 拓扑 single / tool / handoff / switch（=resume）+ 框架自带的历史裁剪 |
| F3 | 最常见的后果是永久性的：22.0% wedge；66.1% 静默 | 事件之后必须再跑一个 user turn；需要"模型应该看到什么"的 ground truth | 每个场景事件后至少再有一个 turn；puppet 记录 prompt 与 emission |
| F4 | 两条不变量占近一半且可见性相反：log 27.3%（90% 静默）、accept 19.4%（93% 有报错）；wedge 的 60% 依赖后端 | 同一段历史要给多个后端；log 要和模型真实输出比 | LOG / ACCEPT；`replay.py` 把历史发给所有后端 |
| F5 | 出错位置在框架自己的机制里：orchestrate 31.6%、store 30.9%、serialize 16.1%、translate 5.6% | mock client 不够，要跑未修改的框架 | `drivers.py` 只用公开 API，会话用框架自己的机制保存 |
| F6 | 委派坏在边界：47 个 subagent 缺陷里 22 个是委派本身（任务没到、结果没回、失败被当成成功） | 需要两个脚本化的模型，比较一个吐出的和另一个收到的 | 每个 agent 一个 puppet 脚本；DELEGATE |
| F7 | 87.2% 可脚本化复现 | 换掉模型，保留其余一切 | puppet engine，无 GPU |
| serving 侧（v3 的 63 个） | 回传的 reasoning 被忽略/放错；参数在历史里被重新序列化；常见消息形状被拒绝或按字面渲染；server 自己分配的 id 下一轮被自己的 template 拒绝；解析依赖历史 | client study 看不到这些 hop | CARRY、CLOSURE；faithful client（`echo.py`）；三种方言 |

设计里**不是**从 study 直接来、而是在迭代中从工具自身的错误里学到的东西（写进了论文 §6–§7）：

- faithful client 作为归因基准（最初把"框架丢了 reasoning 导致的 prompt 变化"错记在 server 头上）；
- puppet 拼不出动作的对话要丢弃（最初把 puppet 自己触发的空消息 HTTP 500 当成了 Llama 3.3 前端的拒绝）；
- 文档写明的行为列出但不计数（子代理读源码后指出 Pydantic AI 的 retry system 消息、`run_stream` 提前结束等是文档行为）。
