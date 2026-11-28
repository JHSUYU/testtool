# study/ — issue study 的数据与管理

本目录是 issue study 的唯一存放处。三轮数据都在这里；论文只引用第三轮（v3）。
所有编码都由 LLM 子 agent 完成，**在投稿前需要人工抽样复核**（见 §5）。

## 1. 目录

```
study/
  README.md                  本文件
  findings.md                第三轮的 11 条 finding、implication 和它们对应的工具设计（中文）
  codebook/
    codebook-v1.md           第一、二轮用的 codebook（9 个维度）
    codebook-v3.md           第三轮 codebook（12 个维度 + fix commit 的 2 个维度）
  v1-seed/                   第一轮：人工挑选的 341 个 issue/PR，185 条编码（有选择偏差，不进论文）
  v2-vllm-population/        第二轮：vLLM 2026-05 至 11 月 bug issue 的总体样本（116 条）+ 第一轮的 κ
  v3/                        第三轮：论文用的数据
    collect/                 采集与抽样脚本（整个筛选流程就是这些脚本，没有人工挑选）
      fetch_issues.py        GitHub search API，17 个仓库，12 个月
      fetch_commits.py       5 个 serving 仓库 frontend 路径上的 fix commit
      filter_issues.py       机械筛选（去掉 feature request / 问题 / 文档 / 重复；客户端仓库要求出现链路关键词）
      make_batches.py        分层随机抽样（种子 20261125）并切成编码批次
    raw -> /bulk/agent-serving/study/raw      原始数据（符号链接；体积大，不放在家目录）
    sample/                  抽样结果：issues_00..15（每批 80 条）、commits_00..03、第二编码者的 issues2_*、commits2_*、PLAN.json
    coded/                   第一编码者的结果，与 sample/ 同名
    coded2/                  第二编码者（盲编）的结果
    CODER_BRIEF.md           给编码 agent 的任务说明
    analysis/
      validate.py            检查一个编码文件是否符合 codebook
      analyze.py             分布、交叉表、κ → results.json、tables.md
      results.json           论文里 study 部分所有数字的来源（paper/gen_numbers.py 读它）
      tables.md              可读版的表
      audit_sample_ids.json  我抽查的 24 条（见 §5）
```

仓库历史（用于 fix commit）：`/bulk/agent-serving/study/repos/{vllm,sglang,llama.cpp,ollama,mlx-lm}`（`--filter=blob:none` 的部分克隆）。

## 2. 第三轮的筛选漏斗

| 步骤 | issue | fix commit |
|---|---:|---:|
| 查询命中 / 在 frontend 路径上 | 7,928 | 2,583 |
| 机械筛选后 / 标题像 fix | 3,694 | 1,015 |
| 分层随机抽样并编码 | 1,254 | 320 |
| 在范围内 | 823（serving 620 + client 203） | 216 |
| 第二编码者重编 | 160 | 80 |

- 时间窗：2025-11-24 至 2026-11-23。
- serving 仓库（5 个）：vLLM、llama.cpp、Ollama、SGLang、mlx-lm——标题含链路关键词的全部 issue，每个仓库随机抽 55%（mlx-lm 全取）。
- client 仓库（12 个）：LiteLLM、LangChain、LangGraph、OpenAI Agents SDK、Pydantic AI、LlamaIndex、AutoGen、CrewAI、Codex、opencode、Cline、OpenHands——
  提到开源 serving 栈且含链路关键词的 issue，按仓库规模比例共抽 330 条，每个仓库至少 8 条。
- 各仓库的 kept / sampled 数在 `v3/sample/PLAN.json`。

## 3. 重新生成

```bash
cd study/v3/collect
python3 fetch_issues.py  /bulk/agent-serving/study/raw/issues          # 约 1 小时，受 search API 限速（10 次/分钟）
python3 fetch_commits.py /bulk/agent-serving/study/repos /bulk/agent-serving/study/raw/commits/fix_commits.json
python3 filter_issues.py /bulk/agent-serving/study/raw/issues /bulk/agent-serving/study/raw/frame.json
python3 make_batches.py  /bulk/agent-serving/study/raw ../sample    # 种子固定，结果可复现
# 编码：每个批次一个 agent，按 CODER_BRIEF.md；输出写到 ../coded/ 或 ../coded2/
python3 ../analysis/analyze.py                                         # → results.json, tables.md
```
注意：重新抓取会得到不同的总体（issue 在持续增加）；`raw/` 里保存的是 2026-11-25 的快照。

## 4. 编码一致性

第二编码者盲编 160 条 issue、80 个 commit。Cohen's κ：范围 0.93；component 0.92、symptom 0.91、silent/loud 0.98、
trigger_output 0.96、trigger_request 0.96、delivery 0.93、root_pattern 0.85、needs_history 0.96；
`scripted` 0.72、`sibling` 0.64（这两个维度更依赖判断）。完整表在 `v3/analysis/tables.md` 末尾。

**这个 κ 不能当作效度证据**：两个编码者是同一个语言模型的两次独立运行，κ 量的是流程的一致性。

## 5. 复核记录与待办

- 2026-11-25 我抽查了 24 条在范围内的 serving 侧记录（`v3/analysis/audit_sample_ids.json`）：silent/loud、触发条件、delivery 全部说得通；
  root_pattern 有 4 条可争议（如把"某一路径的回归"归为 path-divergence），component 有 2 条可争议。
- fix commit 的正文大多只有 sign-off，编码基本靠标题和文件列表；commit 的 `loud` 维度不可靠（codebook 里没有 unclear），论文没有使用。
- **待办（投稿前必须做）**：人工抽样复核（建议每个维度至少 100 条），并在论文 §3.1 的 threats 里把 "LLM-based coder" 那段换成实际的人工流程和数字。
- 标题关键词会漏掉只按症状描述的 issue（如"第二次请求 400"），所以 serving 侧"需要多轮历史"的比例（10.2%）是下界。

## 6. 三轮之间的关系

| 轮次 | 样本 | 用途 | 结论是否进论文 |
|---|---|---|---|
| v1 | 人工挑选的 341 条里编码 185 条 | 形成最初的假设 | 否（选择偏差） |
| v2 | vLLM 半年 bug 的机械筛选 116 条 + 随机 100 条 | 纠正 v1：前端 bug 主体是单轮、响应侧、按模型分的 parser 缺陷 | 否（单项目），但方向与 v3 一致 |
| v3 | 17 个仓库 12 个月，分层随机 1,254 条 + 320 个 fix commit | 论文的 study | 是 |

## 7. 第四轮（v4）：对话级缺陷 —— 论文现在的主 study

2026-11-25 起论文的重点改为**长程 / 多轮 / 父子 agent / 跨后端**，单次响应的 parser 不再是重点。v4 是为此新做的一轮，
v3 只保留一个数字被论文引用（"需要历史才触发"的 115 个 issue，其中 63 个在 serving 项目）。

| 路径 | 内容 |
|---|---|
| `codebook/codebook-v4.md` | 对话级 codebook：scope、situation、state_item、hop、effect、loud、onset、provider_dependent、scripted、invariant |
| `v4/collect/fetch_issues.py` | 12 个 client 仓库（7 个框架/SDK、4 个 coding agent、1 个 gateway），按 5 类情境的标题关键词取 12 个月的 issue；raw 在 `/bulk/agent-serving/study/raw/issues_v4/` |
| `v4/collect/make_batches.py` | 机械过滤 + 按（仓库 × 情境）分层随机抽样，seed 20261126，每仓库上限 150 |
| `v4/sample/`、`v4/coded/`、`v4/coded2/` | 样本、主编码、第二编码（160 个双编码） |
| `v4/CODER_BRIEF.md` | 给编码 agent 的说明 |
| `v4/analysis/analyze.py` → `results.json`、`tables.md` | 分布、交叉表、一致性；`paper/gen_numbers.py` 只读 `results.json` |

漏斗：取回 12,228 → 过滤后 8,843 → 抽样编码 582 → in scope 304。

主要结果（详见 `v4/analysis/tables.md`）：

- **onset**：59.2% 紧跟在一个事件之后（compaction / resume / retry / delegation / switch），只有 13.5% 需要"对话本身很长"。
- **situation**：compaction 26.3%、resume 18.4%、subagent 15.5%、replay 13.2%、retry 10.5%（前五类共 83.9%）。
- **effect**：wedge（会话再也无法继续）22.0%、lost-work 18.8%、silent-corruption 15.5%；66.1% 发生时是静默的。
- **invariant**：log 27.3%（90% 静默）、accept 19.4%（93% 有报错）；wedge 中 60%（能判断的里面）依赖具体 provider/后端。
- **hop**：orchestrate 31.6%、store 30.9%、serialize 16.1%、translate 5.6%。
- **scripted**：能判断触发条件的里面 87.2% 可以用"脚本化的模型输出 + client 操作"复现。
- 七条不变量覆盖 74% 的 in-scope 缺陷；最大的未覆盖组是 token accounting 导致 compaction 时机错误。

一致性（160 个双编码）：scope κ=0.95，其余维度 κ 在 0.79–1.00。**两个编码者是同一个模型的不同实例**，κ 只说明流程
稳定，不说明有效；人工审核仍然是待办（抽样清单可以直接从 `v4/coded` 随机抽）。

抽样框的局限：按"标题里出现情境关键词"取 issue，所以**情境之间的比例**部分是查询造成的；论文的结论主要取自查询
没有固定的维度（onset、effect、hop、invariant）。opencode 和 codex 两个仓库占 in-scope 的 53%。
