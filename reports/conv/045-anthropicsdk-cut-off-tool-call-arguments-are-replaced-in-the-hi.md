# anthropicsdk: cut-off tool-call arguments are replaced in the history that is sent back (the call is not run)

- **Component**: agent framework / SDK — `anthropicsdk` 2.14.0
- **Invariant violated**: LOG: the history a client sends is the log of what the server answered
- **Seen on**: 7 model format(s) (deepseekv31, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3); topologies single, switch, tool; dialects anthropic; streaming only; 118 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats hermes3, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one anthropicsdk@anthropic single deepseekv31 deepseekv31 --stream --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "log:arguments-changed",
 "agent": "P",
 "turn": "1",
 "got": "{'city': 'Tokyo'}",
 "expect": "('invalid', '{\"city\": \"Tokyo\", \"')"
}
```

## Expected

the history a client sends is the log of what the server answered.
