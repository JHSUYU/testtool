# msagent: a streamed assistant turn with text and tool calls is replayed as several messages

- **Component**: agent framework / SDK — `msagent` 1.26.0
- **Invariant violated**: LOG: the history a client sends is the log of what the server answered
- **Seen on**: 5 model format(s) (deepseekv31, glm45, granite4, minimaxm2, qwen3); topologies single, switch, tool; dialects chat; streaming only; 557 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/microsoft/agent-framework/issues/8382, https://github.com/microsoft/agent-framework/pull/8405

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one msagent single deepseekv31 deepseekv31 --stream --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate-parallel, long-loop, reasoning-only-turn, rich-then-more.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "log:tool-result-missing",
 "agent": "P",
 "turn": "0",
 "n": "2"
}
```

## Expected

the history a client sends is the log of what the server answered.

## What the upstream tracker already says

> [comment in the installed agent_framework_openai/_chat_completion_client.py, citing issues/8382] Text and tool calls from one assistant turn belong in a single Chat Completions message

The tracker could not be read: github.com/microsoft/agent-framework (repository page, issue search, single issue/PR pages) and the REST API all returned HTTP 404 from this host on 2026-11-25, also through the web-fetch tool. Leads come from a web-search index only. The installed source itself cites issue #8382 in _build_openai_messages and merges adjacent text and function_call contents of one turn into one assistant dict; a web-search summary names PR #8405 ('preserve reasoning_content on tool-call follow-up messages') as that fix. So the split of a turn into two assistant messages was report
