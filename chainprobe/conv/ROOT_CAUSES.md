# Root causes of the observed behaviours (B1–B8)

Method: read-only tracing of the installed packages. Paths are relative to the venv's `site-packages`
(`venv` = `/bulk/agent-serving/venv/lib/python3.12/site-packages`, `venv2` = `/bulk/agent-serving/venv2/lib/python3.12/site-packages`).
Nothing was re-run against a server. The only code executed was the two pure partial-JSON helpers in B1 (to confirm their
return values) and `importlib.metadata.version`. For B8 the existing server logs under `/bulk/agent-serving` were read.

Versions: openai-agents 0.25.0, langchain 1.5.2, langgraph 1.2.24, langgraph-prebuilt 1.1.3, langchain-core 1.8.4,
langchain-openai 1.8.5, vllm 0.34.0 (venv); pydantic-ai-slim 2.71.0, autogen-agentchat / autogen-core / autogen-ext 0.7.5,
llama-index-core 0.14.26, llama-index-llms-openai 0.9.0, llama-index-llms-openai-like 0.9.0 (venv2).

## Corrections to the premises (read first)

1. **B8, "HTTP 500 with an empty message" is produced by the test harness, not by vLLM rendering the client's request.**
   In `/bulk/agent-serving/cp/llama33.log` all 547 `EngineGenerateError` tracebacks pass through
   `chainprobe/puppet_vllm.py`, line 296 (`text = self.wire.emit_text(action)` → `Wire._derive` → `tok.apply_chat_template`).
   The puppet engine renders the *scripted model output* with the model's own chat template, and the Llama template refuses a
   scripted two-call turn. A request whose own history has two tool calls never reaches the engine: vLLM answers it with 400.
   `chainprobe/conv/findings.py` lines 59–60 relabel these empty 500s as the contract finding "rejects a history built from
   server answers"; for those records that attribution does not hold.
2. **B5**: the installed Pydantic AI no longer uses `RetryPromptPart` here. The part is `RetryFeedbackPart(retry.cause='no_output')`,
   and sending it as a mid-conversation system message is documented design.
3. **B7**: Agents SDK and LlamaIndex *do* read `reasoning` / `reasoning_content`. LangChain reads neither (documented).
   AutoGen reads only `reasoning_content`.
4. **B2**: Agents SDK and Pydantic AI *do* consult `finish_reason == "length"`, but only when the response has nothing
   usable (Agents SDK) or when tool arguments fail to parse (Pydantic AI). A complete tool call is run in all five.

---

## B1. Truncated streamed tool call is executed with fabricated arguments

### LangGraph / LangChain — langchain-core 1.8.4, langchain-openai 1.8.5, langchain 1.5.2

`langchain_core/messages/ai.py` lines 507–572 (`AIMessageChunk.init_tool_calls`), parse at 555–569:

```python
        for chunk in self.tool_call_chunks:
            try:
                args_ = parse_partial_json(chunk["args"]) if chunk["args"] else {}
                if isinstance(args_, dict):
                    tool_calls.append(
                        create_tool_call(
                            name=chunk["name"] or "",
                            args=args_,
                            id=chunk["id"],
                        )
                    )
```

`langchain_core/utils/json.py` lines 60–150 (`parse_partial_json`), completion step at 113–134:

```python
    if is_inside_string:
        if escaped:  # Remove unterminated escape character
            new_chars.pop()
        new_chars.append('"')
    ...
            return json.loads("".join(new_chars + stack), strict=strict)
```

`langchain/agents/factory.py` lines 2018–2032 (`model_to_tools`), the only routing test:

```python
        if len(last_ai_message.tool_calls) == 0:
            return end_destination
        pending_tool_calls = [
            c
            for c in last_ai_message.tool_calls
            if c["id"] not in tool_message_ids and c["name"] not in structured_output_tools
        ]
        ...
        if pending_tool_calls:
            return [Send("tools", [tool_call]) for tool_call in pending_tool_calls]
```

Mechanism. With `streaming=True` the deltas become `tool_call_chunks` (`langchain_openai/chat_models/base.py` 575–588) and
are summed by `generate_from_stream` (`langchain_core/language_models/chat_models.py` 259–285). Every time an
`AIMessageChunk` is built, the validator above turns the accumulated argument text into `tool_calls` with
`parse_partial_json`, which closes the open string and brace, so `{"city": "` becomes `{"city": ""}` (confirmed by calling
the function). The validator runs on the final aggregated chunk too and cannot tell "not finished yet" from "cut off".
`finish_reason` is only copied into `generation_info` → `response_metadata` (`base.py` 1712–1714) and is not read by the
agent's routing edge. The non-streaming path differs: `_convert_dict_to_message` (`base.py` 224–266) parses strictly and
puts unparsable calls into `invalid_tool_calls`, which are not executed.

Confidence: high. Not verified: behaviour with `output_version="v1"` or the Responses API.

### LlamaIndex — llama-index-core 0.14.26, llama-index-llms-openai 0.9.0

`llama_index/llms/openai/base.py` lines 1054–1070 (`get_tool_calls_from_response`):

```python
            for tool_call in tool_calls:
                # this should handle both complete and partial jsons
                try:
                    if isinstance(tool_call.tool_kwargs, str):
                        argument_dict = parse_partial_json(tool_call.tool_kwargs)
                    else:
                        argument_dict = tool_call.tool_kwargs
                except (ValueError, TypeError, JSONDecodeError):
                    argument_dict = {}
```

`llama_index/core/llms/utils.py` lines 175–191 (`parse_partial_json`):

```python
    if is_inside_string and '"' in new_s and ":" not in new_s[new_s.rindex('"') :]:
        new_s = new_s[: new_s.rindex('"')]
    elif is_inside_string:
        new_s += '"'
    new_s = new_s.rstrip()
    if new_s.endswith(":"):
        new_s += " null"  # Add a default value for incomplete value
    ...
    for closing_char in reversed(stack):
        new_s += closing_char
```

`llama_index/core/agent/workflow/function_agent.py` lines 128–130, then `base_agent.py` lines 570 and 621–631:

```python
        tool_calls = self.llm.get_tool_calls_from_response(  # type: ignore
            last_chat_response, error_on_no_tool_call=False
        )
```

Mechanism. `FunctionAgent.take_step` applies the same partial-JSON parser to the *final* response that it uses for
intermediate stream events. The "incomplete key" test looks at the text after the last quote, which for an unterminated
string *value* is the opening quote of that value, so the value is dropped and ` null` is appended: `{"city": "` and also
`{"city": "Par` both give `{"city": None}` (confirmed by calling the function). If parsing fails entirely the arguments
become `{}` and the tool is still called. `base_agent.py` sends a `ToolCall` event for every selection; no
`finish_reason` is read anywhere in `llama_index/core/agent/workflow/` or `llama_index/llms/openai/base.py` (grep: no hits).
The same parser is used on the non-streaming path.

Confidence: high.

---

## B2. `finish_reason="length"` with a syntactically complete tool call: the tool is run

| Framework | Where tool calls become executions | Is the finish reason consulted? |
|---|---|---|
| Agents SDK 0.25.0 | `agents/run_internal/turn_resolution.py` 3810–3896 (`process_model_response`) | Only for an empty response |
| LangGraph (langchain 1.5.2) | `langchain/agents/factory.py` 2018–2032 (excerpt in B1) | No |
| Pydantic AI 2.71.0 | `pydantic_ai/_agent_graph.py` 4461–4467 | Only for empty responses or unparsable arguments |
| AutoGen 0.7.5 | `autogen_ext/models/openai/_openai_client.py` 739–774; `autogen_agentchat/agents/_assistant_agent.py` 1151–1200 | No; it is overwritten |
| LlamaIndex 0.14.26 | `function_agent.py` 128–130; `base_agent.py` 570, 621–631 | No |

**Agents SDK.** `agents/models/openai_chatcompletions.py` lines 349–364:

```python
            if (
                message is not None
                and first_choice is not None
                and first_choice.finish_reason == "length"
                and not message.content
                and not message.refusal
                and not message.tool_calls
            ):
                raise ModelBehaviorError(
                    "Chat Completions response terminated with finish_reason='length' "
                    "but produced no assistant text, tool call, or refusal."
                )
```

The streaming twin is `agents/models/chatcmpl_stream_handler.py` lines 1211–1230 (`saw_length and ... not state.function_calls`).
A length-terminated response is rejected only when it carries no text, refusal or tool call. Otherwise
`Converter.message_to_output_items` builds `ResponseFunctionToolCall` items and `process_model_response` appends a
`ToolRunFunction` for each one; `ModelResponse` (`agents/items.py` 706–730) has no finish-reason field, so the run loop
cannot see it. Confidence: high.

**Pydantic AI.** `pydantic_ai/_agent_graph.py` lines 1004–1023 (`check_incomplete_tool_call`):

```python
            and model_response.finish_reason == 'length'
            and model_response.parts
            and isinstance(tool_call := model_response.parts[-1], _messages.ToolCallPart)
            and (call is None or call.tool_call_id == tool_call.tool_call_id)
            and isinstance(tool_call.args, str)
            and tool_call.args
        ):
            # Only JSON that doesn't parse was cut off: complete JSON the schema rejects is retried like any other.
            try:
                pydantic_core.from_json(tool_call.args)
            except ValueError:
                raise exceptions.IncompleteToolCall(_output.incomplete_tool_call_message(self.last_max_tokens))
```

This check is reached only from failure paths (`_agent_graph.py` 1044; `_tool_execution.py` 657, 701, 777, 1528). When the
arguments parse, `CallToolsNode` goes straight to `self._handle_tool_calls(ctx, tool_calls, ...)` (4461–4467). The comment in
the excerpt shows the scope is deliberate. Confidence: high.

**AutoGen.** `autogen_ext/models/openai/_openai_client.py` lines 739–774 (non-streaming):

```python
        # We don't rely on choice.finish_reason as it is not always accurate, depending on the API used.
        ...
        elif choice.message.tool_calls is not None and len(choice.message.tool_calls) > 0:
            if choice.finish_reason != "tool_calls":
                warnings.warn(
                    f"Finish reason mismatch: {choice.finish_reason} != tool_calls "
                    "when tool_calls are present. Finish reason may not be accurate. "
        ...
            finish_reason = "tool_calls"
```

Non-streaming, `length` is replaced by `tool_calls` after a warning (stated design, see the comment). Streaming (lines
1031–1058) keeps `stop_reason` in `CreateResult.finish_reason`, but `_assistant_agent.py` never reads it (grep: no
`finish_reason` in the file); it branches only on `isinstance(current_model_result.content, str)` (line 1151). Confidence: high.

**LangGraph, LlamaIndex.** See the B1 excerpts: routing depends only on `AIMessage.tool_calls` / the `ToolSelection` list. Confidence: high.

---

## B3. Agent-as-tool reports a failed helper run as an ordinary result

### (a) OpenAI Agents SDK 0.25.0 — `agents/agent.py` lines 1114–1141 (`Agent.as_tool`)

```python
            if custom_output_extractor is not None:
                return await custom_output_extractor(run_result)
            if run_result.final_output is not None and (
                not isinstance(run_result.final_output, str) or run_result.final_output != ""
            ):
                return run_result.final_output
            ...
            for item in reversed(run_result.new_items):
                if isinstance(item, MessageOutputItem):
                    text_output = ItemHelpers.text_message_output(item)
                    if text_output:
                        return text_output
            ...
            return run_result.final_output
```

Mechanism. The tool output is the nested run's `final_output`, and nothing else from the run result is passed on. A
truncated text answer is a normal `final_output` (see B4), so it is returned as is. For an empty final output the code falls
back to the latest non-empty message or tool output of the nested run and finally to `""`; this fallback is documented in
the `as_tool` docstring (lines 682–686: "empty final outputs fall back to the latest nonempty message or tool output from the
nested run"). One exception: an empty response *with* `finish_reason="length"` raises `ModelBehaviorError` in the model
class (B2) and reaches the lead as `"An error occurred while running the tool."` (`agents/tool.py` 1997–2002).

Confidence: high for the conversion. Medium for which branch each observed case took (not re-run).

### (b) AutoGen 0.7.5 — `autogen_agentchat/tools/_task_runner_tool.py` lines 54–59

```python
    def return_value_as_string(self, value: TaskResult) -> str:
        """Convert the task result to a string."""
        if self._return_value_as_last_message:
            if value.messages and isinstance(value.messages[-1], BaseChatMessage):
                return value.messages[-1].to_model_text()
            raise ValueError("The last message is not a BaseChatMessage.")
```

Mechanism. `TaskResult` (`autogen_agentchat/base/_task.py` 9–16) has only `messages` and `stop_reason`, and a single agent's
`run()` builds it as `TaskResult(messages=output_messages)` (`agents/_base_chat_agent.py` 153), so `stop_reason` is `None`.
The helper's `TextMessage` carries `models_usage` but not the model's finish reason. The workbench marks the call
`is_error=False` unless an exception is raised (`autogen_core/tools/_static_workbench.py` 119–124), so truncated or empty text
becomes a successful `FunctionExecutionResult`.

Confidence: high.

---

## B4. Truncated answer is returned as the final output

| Framework | Where the final output is taken | Finish reason on the result object |
|---|---|---|
| Agents SDK | `agents/run_internal/turn_resolution.py` 1202–1206, 1326–1333 | Not available |
| LangGraph | driver reads `state["messages"][-1]`; loop ends at `factory.py` 2018 | `AIMessage.response_metadata["finish_reason"]` |
| Pydantic AI | `pydantic_ai/_agent_graph.py` 4484–4486 (`_handle_text_response`) | `result.response.finish_reason` |
| AutoGen | `autogen_agentchat/agents/_assistant_agent.py` 1151–1173 | Not available |
| LlamaIndex | `base_agent.py` 570–619; `workflow_events.py` 94–95 | Only inside `AgentOutput.raw` |

**Agents SDK.** `turn_resolution.py` lines 1326–1333:

```python
                if output_schema is None or output_schema.is_plain_text():
                    return await execute_final_output_call(
                        ...
                        final_output=potential_final_output_text or "",
```

`RunResult.raw_responses` holds `ModelResponse` objects with no finish-reason field, and the message item is built with a
hard-coded `"status": "completed"` (`agents/models/chatcmpl_converter.py` 208–213; streaming: `chatcmpl_stream_handler.py` 1322).
A caller cannot detect the truncation from the result. Confidence: high.

**LangGraph.** `langchain_openai/chat_models/base.py` lines 1712–1714 put `finish_reason` into `generation_info`, and
`langchain_core/language_models/chat_models.py` 2752–2766 (`_gen_info_and_msg_metadata`) merges it into
`response_metadata`; non-streaming does the same via `_create_chat_result` (`langchain_openai/chat_models/base.py`
2195–2199). Confidence: high.

**Pydantic AI.** Intended design. `pydantic_ai/exceptions.py` lines 1350–1358, docstring of `OutputTokenLimitExceeded`:
"The agent raises it when the response has no output it can use ... Plain text output that was cut off is the run's
output instead." The attribute is `ModelResponse.finish_reason` (`pydantic_ai/messages.py` 5808), reached through
`AgentRunResult.response` (`pydantic_ai/run.py` 1182–1188). Confidence: high.

**AutoGen.** `_assistant_agent.py` 1151–1173 wraps `current_model_result.content` in `TextMessage(content=..., models_usage=...)`.
`CreateResult.finish_reason` (`autogen_core/models/_types.py` 110) is dropped at this point. Confidence: high.

**LlamaIndex.** `AgentOutput.__str__` returns `self.response.content or ""` (`workflow_events.py` 94–95). `AgentOutput.raw`
(`function_agent.py` 135–145) is the dumped `ChatCompletion` (non-streaming: `raw["choices"][0]["finish_reason"]`) or the
last stream chunk. Confidence: high for non-streaming; medium for streaming, because the last chunk may be a usage chunk
with empty `choices` (not verified against the server's chunk order).

---

## B5. Pydantic AI: "Please return text or call a tool." as a mid-conversation system message

Package: pydantic-ai-slim 2.71.0. **Documented, intended design.**

Created in `pydantic_ai/_agent_graph.py` lines 4489–4502:

```python
                m = _messages.RetryFeedbackPart(
                    content=_messages._no_output_feedback_text(alternatives),  # pyright: ignore[reportPrivateUsage]
                    retry=_messages.RetryInfo(cause='no_output'),
                )
                raise ToolRetryError(m)
            except ToolRetryError as e:
                ...
                ctx.state.consume_output_retry(ctx.deps.max_output_retries, error=e, feedback=e.tool_retry)
                self._next_node = ModelRequestNode[DepsT, NodeRunEndT](_messages.ModelRequest(parts=[e.tool_retry]))
```

Translated in `pydantic_ai/models/__init__.py` lines 5722–5736 (`_translate_retry_parts.translate`):

```python
        text = part.model_response()
        if not _retry_feedback_speaks_for_the_harness(part):
            return UserPromptPart(content=text, timestamp=part.timestamp)
        if in_standing_run:
            return UserPromptPart(content=system_frame(text, sealed=sealed), timestamp=part.timestamp)
        return SystemPromptPart(content=text, timestamp=part.timestamp)
```

Mapped to a role in `pydantic_ai/models/openai/_chat_model.py` lines 1399–1402 and 212–219:

```python
            if isinstance(part, SystemPromptPart):
                yield system_prompt_message(self.profile.get('openai_system_prompt_role', None), part.content)
```

Mechanism. An empty response (and no `length` / `content_filter` finish reason, lines 4343–4373) falls through to the
retry prompt. The text is `f'Please {" or ".join(alternatives)}.'` (`pydantic_ai/messages.py` 3122–3124) with alternatives
`return text` and `call a tool`. The retry request is appended to the history (`_agent_graph.py` 3247) and
`all_messages()` returns `self._state.message_history` unchanged (`pydantic_ai/run.py` 1116–1131), so the part is re-sent on
every later turn. The OpenAI profile sets `supports_inline_system_prompts=True` (`pydantic_ai/profiles/openai.py` 701), so the
part is not degraded to `<system>`-tagged user text and goes out with role `system`.

Design statement, `pydantic_ai/messages.py` lines 2990–2998 (`RetryFeedbackPart` docstring): "each model translates it at
`prepare_messages` time into the part its `retry.cause` calls for — ... a mid-conversation `SystemPromptPart` for the
framework's fixed `'no_output'` text."

Confidence: high. The premise's `RetryPromptPart` is deprecated in this version and not used on this path.

---

## B6. LangGraph: tool exception leaves a dangling AIMessage in the checkpoint

Packages: langgraph-prebuilt 1.1.3 (`langgraph/prebuilt/tool_node.py`), langgraph 1.2.24, langchain 1.5.2. **Documented default.**

`langgraph/prebuilt/tool_node.py` lines 405–413:

```python
def _default_handle_tool_errors(e: Exception) -> str:
    """Default error handler for tool errors.

    If the tool is a tool invocation error, return its message.
    Otherwise, raise the error.
    """
    if isinstance(e, ToolInvocationError):
        return e.message
    raise e
```

`langchain/agents/factory.py` lines 1144–1148 construct the node without `handle_tool_errors`:

```python
        ToolNode(
            tools=available_tools,
            wrap_tool_call=wrap_tool_call_wrapper,
            awrap_tool_call=awrap_tool_call_wrapper,
        )
```

`langgraph/pregel/_loop.py` lines 1152–1158 (next `invoke` with new input):

```python
        elif input_writes := deque(map_input(input_keys, self.input)):
            ...
            # discard any unfinished tasks from previous checkpoint
            discard_tasks = prepare_next_tasks(
                self.checkpoint,
                self.checkpoint_pending_writes,
```

Mechanism. By default only `ToolInvocationError` (argument validation failures) becomes an error `ToolMessage`; the
`ToolNode` docstring (lines 712–716) says the default "Ignores tool execution errors (they will be re-raised)". The
`RuntimeError` is caught at lines 1011–1037, passed to the default handler, and re-raised, so the tools superstep fails.
The checkpoint written after the preceding model superstep already holds the `AIMessage` with `tool_calls`. On the next
`invoke` with new input the unfinished tool tasks are discarded and the new user message is appended after that
`AIMessage`.

Repair step: none built in. `_patch_invalid_tool_calls` (`factory.py` 695–711, called at 1525 and 1584) adds error
`ToolMessage`s only for `invalid_tool_calls`, not for valid calls without results. A grep for "dangling" /
"patch_tool_calls" in `langchain/agents/` and `langgraph/prebuilt/` finds nothing. Handling is opt-in through
`ToolErrorMiddleware` (`langchain/agents/middleware/tool_error.py` 37–46: "Handling is therefore opt-in").

Confidence: high for the default and the missing repair. Medium for one detail: that the successful sibling tool's
`ToolMessage` is also dropped (it is saved as a pending write and the tasks are then discarded). This matches the
observation but was traced only by reading `_first`, not by stepping through it.

---

## B7. Reasoning-only turn: is `reasoning` / `reasoning_content` read, and is it written back?

| Framework | Read on response | Written back in the next request |
|---|---|---|
| Agents SDK 0.25.0 | Yes, both fields | No for a reasoning-only turn |
| langchain-openai 1.8.5 | No | No |
| AutoGen 0.7.5 | `reasoning_content` only | No for a text or empty turn |
| LlamaIndex 0.9.0 | Yes, both fields | No |

**Agents SDK.** Read in `agents/models/chatcmpl_converter.py` lines 143–161 (streaming: `chatcmpl_stream_handler.py` 291–294, 743):

```python
        reasoning_content = getattr(message, "reasoning_content", "")
        raw_reasoning = getattr(message, "reasoning", "")
```

Replay is gated in the same file, lines 630–644 and 952:

```python
                if not current_assistant_msg.get("tool_calls"):
                    del current_assistant_msg["tool_calls"]
                    # prevents stale reasoning_content from contaminating later turns
                    pending_reasoning_content = None
                    pending_reasoning = None
```

A `ResponseReasoningItem` is created. With no message item and no tool call the turn resolves to `final_output=""`
(`turn_resolution.py` 1202–1206, 1333). On the next request the item only sets a pending value (`reasoning` only when
`model == item_model`; `reasoning_content` only when `default_should_replay_reasoning_content` holds, i.e. the model name
contains "deepseek", `agents/models/reasoning_content_replay.py` 41–58). The following user message calls
`flush_assistant_message()` (line 707), which clears it. So it is deliberately not replayed. Confidence: high for the
code; medium for the reasoning-only case end to end (not re-run).

**langchain-openai.** Intended design, module docstring of `langchain_openai/chat_models/base.py` lines 3–11:
"Non-standard response fields added by third-party providers (e.g., `reasoning_content`, `reasoning_details`) are
**not** extracted or preserved. If you are pointing `base_url` at a provider such as OpenRouter, vLLM, or DeepSeek, use the
corresponding provider-specific LangChain package instead". `_convert_dict_to_message` (224–266) and
`_convert_delta_to_message_chunk` (562–597) read only content, function_call, tool_calls, audio and refusal;
`_convert_message_to_dict` (480–) writes none of the reasoning fields. The result is `AIMessage(content="")`, which
`model_to_tools` treats as final. Confidence: high.

**AutoGen.** `autogen_ext/models/openai/_openai_client.py` lines 777–783 (non-streaming, no-tool-call branch only; streaming: 951–961):

```python
            content = choice.message.content or ""
            # if there is a reasoning_content field, then we populate the thought field. ...
            if choice.message.model_extra is not None:
                reasoning_content = choice.message.model_extra.get("reasoning_content")
                if reasoning_content is not None:
                    thought = reasoning_content
```

`reasoning` (the name vLLM uses) is never read. `thought` is stored on the `AssistantMessage`, but
`assistant_condition` (`autogen_ext/models/openai/_message_transform.py` 399–406) selects the `"text"` transformer for a string
content, which emits only `{"content": message.content}` (208–209); `thought` is sent back only next to tool calls, as
`content`. Confidence: high.

**LlamaIndex.** `llama_index/llms/openai/utils.py` lines 894–904 and 861–865 read both fields into a `ThinkingBlock`;
lines 504–507 drop it on the way out:

```python
        elif isinstance(block, ThinkingBlock):
            # ThinkingBlock is not supported in the Chat Completions API input;
            # skip it when converting messages back (round-tripping).
            continue
```

Stated design. `ChatMessage.content` joins only `TextBlock`s, so the run's answer is `""`. Side note, not verified at run
time: `_astream_chat` (`llama_index/llms/openai/base.py` 838–846) skips a first chunk that has neither `content` nor
`tool_calls`, so a reasoning delta in the very first chunk would be lost. Confidence: high for read/write; low for the side note.

---

## B8. vLLM, Llama 3 JSON tool calls: parser can return several calls, template accepts one

Package: vllm 0.34.0 (Python frontend; the puppet starts `vllm.entrypoints.launchers.api_server.entry.main`).

### (a) The parser can return more than one call

`--tool-call-parser llama3_json` maps to `LlamaJsonEngineToolParser` (`vllm/tool_parsers/__init__.py` 141–144;
`vllm/tool_parsers/llama_json_engine_tool_parser.py`), an adapter over `vllm/parser/llama_json.py`. Lines 104–107 and 70–74:

```python
        complete_tool_call_validator=_validate_complete_tool_output,
        stream_arg_deltas=False,
        tool_args_json=True,
        tool_call_body_collection=ToolCallBodyCollection.SEMICOLON_SEQUENCE,
```
```python
        if _has_only_output_end_token(text, position):
            return True
        if text[position] != ";":
            return False
        position += 1
```

`vllm/parser/engine/parser_engine_config.py` lines 101–103: "The engine emits one tool call per object. ...
SEMICOLON_SEQUENCE handles Llama's `{...}; {...}` format." So `{...}; {...}` yields two tool calls by design.

### Template line that raises

Cached copy: `/bulk/agent-serving/templates/unsloth__Llama-3.3-70B-Instruct/chat_template.jinja`, lines 70–71:

```jinja
        {%- if not message.tool_calls|length == 1 %}
            {{- raise_exception("This model only supports single tool-calls at once!") }}
```

This copy comes from the `unsloth/Llama-3.3-70B-Instruct` mirror (see `meta.json` next to it). It was not compared with the
`meta-llama` original (no network access).

### (b) Template exception → HTTP error: 400 with the template's message

`vllm/renderers/hf.py` lines 920–935 (`safe_apply_chat_template`):

```python
    try:
        plain = tokenizer.apply_chat_template(
            ...
    except Exception as e:
        # Chat templates reject invalid user input (e.g. an unsupported
        # `reasoning_effort` value) by raising from within the template.
        # Surface those as a 400 Bad Request carrying the template's own
        # reason ... instead of a 500 or any generic upstream wrapper message.
        logger.warning("Chat template rejected the request: %s", e)
        raise VLLMValidationError(_template_error_reason(e)) from e
```

`vllm/entrypoints/serve/exception_handling/error_response.py` lines 43–46 map `VLLMValidationError` to
`BadRequestError`, status 400, message = the template text. The logs agree: `/bulk/agent-serving/run/puppet_llama33.log`
lines 75–76 show `[hf.py:934] Chat template rejected the request: This model only supports single tool-calls at once!`
followed by `400 Bad Request`.

### Where the empty 500 comes from

`vllm/v1/engine/async_llm.py` lines 852–865:

```python
        except Exception as e:
            ...
            raise EngineGenerateError() from e
```

`EngineGenerateError` is a `VLLMServerError` raised with no message, so `create_error_response` returns 500
`InternalServerError` with message `""` (streaming: an in-stream error after HTTP 200). In
`/bulk/agent-serving/cp/llama33.log` the exception that triggers it is raised inside the harness (traceback at lines 170–219):

```
  File ".../vllm/v1/engine/async_llm.py", line 598, in _add_request
    await self.engine_core.add_request_async(request)
  File ".../chainprobe/puppet_vllm.py", line 296, in add_request_async
    text = self.wire.emit_text(action)
  File ".../chainprobe/puppet_vllm.py", line 158, in _derive
    full = self._render(hist + [msg], False, kw)
  ...
jinja2.exceptions.TemplateError: This model only supports single tool-calls at once!
```

Mechanism. The puppet derives the scripted model output by rendering it with the model's own template (`Wire._derive`). A
scripted action with two tool calls cannot be rendered by the Llama template, so the stand-in engine raises and vLLM
wraps it as an empty 500. Counts in that log: 547 `EngineGenerateError` tracebacks, all 547 through `puppet_vllm.py` line
296; 255 renderer rejections (the genuine 400 path); 667 HTTP 500 lines in total (the other 120 were not classified, they
may be scripted engine faults). Two consequences:

- The empty 500 would not occur with a real engine, which does not render templates. The requests that got it had a
  history the template accepted; otherwise they would have been answered with 400 before reaching the engine.
- With structured `tool_calls` actions this harness cannot make the Llama-3.3 backend emit two calls at all; `conv/*.py`
  uses no `raw` actions. Two-call histories that hit the 400 therefore come from another backend (cross-chain), which matches
  the T4 note in the study README. That the Llama parser *can* return two calls is shown above statically only.

Confidence: high for (a), (b) and the origin of the empty 500 (code plus logs). Not verified: a live two-call output
from the Llama parser, and the cause of the 120 unclassified 500s.
