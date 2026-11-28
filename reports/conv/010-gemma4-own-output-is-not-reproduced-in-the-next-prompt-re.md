# gemma4: own output is not reproduced in the next prompt (re-spelled)

- **Component**: vLLM frontend, model format — `gemma4` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (gemma4); topologies single, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 183 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one adk single gemma4 gemma4 --stream --only=rich-then-more
```

Scenario: a rich first user turn (parallel calls, text next to a call) followed by two more.

Scenarios in which it shows: empty-turn, rich-then-more.

## Observed (one violating check)

```json
{
 "scenario": "rich-then-more",
 "kind": "closure:respelled",
 "agent": "P",
 "turn": "1",
 "backend": "gemma4",
 "at": "20",
 "emitted": "66_XQZ\"}<|\"|>}<tool_response|>think CANARY_r2_XQZ\n<channel|>done CANARY_f1_XQZ<turn|>\n",
 "replayed": "66_XQZ\"}<|\"|>}<tool_response|>think CANARY_r2_XQZ\ndone CANARY_f1_XQZ<turn|>\n<|turn>user\nsecond CANARY_u2_XQZ<turn|>\n<|turn>model\n<|channel>thought\n<ch"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
