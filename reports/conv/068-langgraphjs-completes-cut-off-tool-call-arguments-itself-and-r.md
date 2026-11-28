# langgraphjs: completes cut-off tool-call arguments itself and runs the tool

- **Component**: agent framework / SDK — `langgraphjs` 1.6.8
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them; LOG: the history a client sends is the log of what the server answered
- **Seen on**: 9 model format(s) (deepseekv31, glm45, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies single, switch, tool; dialects chat; streaming only; 266 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4, hermes3, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one langgraphjs single deepseekv31 deepseekv31 --stream --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "log:arguments-changed",
 "agent": "P",
 "turn": "0",
 "got": "{'city': 'Tokyo'}",
 "expect": "('invalid', '{\"city\": \"Tokyo\", \"')"
}
```

## Expected

tools run exactly when a model completed a call for them; the history a client sends is the log of what the server answered.
