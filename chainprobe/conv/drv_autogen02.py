"""Classic AutoGen 0.2 (pyautogen 0.2.35, `import autogen`) as a conversation driver.  This is the 0.2 two-agent API
(ConversableAgent / AssistantAgent / UserProxyAgent), not `autogen-agentchat` 0.7 (`autogen` in drivers.py) and not the
ag2 1.x API (drv_ag2.py).  Only documented public API; all autogen imports are inside make().
File/line references are to site-packages/autogen of that version.

  agents      the documented two-agent pattern: AssistantAgent(name, system_message=SYS_P, llm_config=...) is the LLM side,
              UserProxyAgent(name, human_input_mode="NEVER", code_execution_config=False,
              max_consecutive_auto_reply=MAXC, is_termination_msg=...) executes the tools.  The proxy has no LLM
              (llm_config=False is its default) and never executes code.
  model       llm_config = {"config_list": [{"model", "base_url": base + "/v1", "api_key": "x"}], "cache_seed": None,
              "timeout": 40, "max_retries": 0, "stream": <stream>}.  timeout / max_retries are keyword arguments of
              openai.OpenAI and are routed to the client (OpenAIWrapper.openai_kwargs, oai/client.py:371); "stream" goes
              to chat.completions.create (OpenAIClient.create, oai/client.py:205).  cache_seed None: "None for no
              caching" (OpenAIWrapper.create docstring; the default 41 answers repeated requests from ./.cache).
  streaming   NOT usable with the model ids of the local backends, and left that way: after a streamed answer has been
              read, OpenAIClient.create rebuilds the usage with count_token(params["messages"], model)
              (oai/client.py:275), and token_count_utils._num_token_from_messages raises NotImplementedError for every
              model id that contains none of gpt-3.5-turbo / gpt-4 / gemini / claude / mistral- / mixtral-
              (token_count_utils.py:131).  Every streamed model call therefore ends the user turn with that exception
              (the request was sent, the answer is lost).  Not documented.
  tools       autogen.register_function(f, caller=assistant, executor=proxy, name=..., description=...) for the three
              probe functions: register_for_llm (api_style "tool" is the default) puts them in llm_config["tools"], so
              they are sent with the `tools` parameter; register_for_execution puts them in the proxy's function map.
              The schema comes from the type annotations (function_utils.get_function_schema): every property gets a
              "description" equal to the parameter name and parameters with a default get "default".
  turn end    is_termination_msg=lambda m: not m.get("tool_calls") on the proxy.  Docstring of human_input_mode "NEVER":
              "the conversation stops when the number of auto reply reaches the max_consecutive_auto_reply or when
              is_termination_msg is True".  The proxy checks it first for every message of the assistant
              (check_termination_and_human_reply, conversable_agent.py:1823): an answer without tool calls ends the
              chat with no further message, an answer with tool calls is passed on to generate_tool_calls_reply.
              Without it the default predicate (content == "TERMINATE") never holds for a scripted answer, the proxy
              falls through to default_auto_reply "" (generate_reply, conversable_agent.py:2062), sends that empty
              message to the assistant and the assistant calls the model again, MAXC times.  `max_turns` is not used:
              it counts round trips, so any fixed value either cuts a tool loop or needs the same predicate to stop.
  session     one assistant/proxy pair per conversation; every user turn is
              proxy.initiate_chat(assistant, message=q, clear_history=False, silent=True) and continues on the agents'
              own chat history (chat_messages).  initiate_chat resets the proxy's auto-reply counter, so MAXC bounds the
              tool rounds of one user turn.  A turn that raises leaves its messages in that history (no rollback).
  answer      ChatResult.summary with the default summary_method "last_msg": the content of the last message of the
              chat (_last_msg_as_summary, conversable_agent.py:1226; it also deletes the word "TERMINATE").
  failure     the library has no status field.  A chat that stops because max_consecutive_auto_reply is reached ends
              like a finished one, with the assistant's unexecuted tool calls as the last message and summary "";
              `finish()` raises in that case.  Nothing else is signalled: finish_reason is never read
              (generate_oai_reply; "TODO: #1143 handle token limit exceeded error", conversable_agent.py:1436).
  tool        hand-written ask_helper(task) registered on the lead like any other tool.  It builds a fresh helper
              AssistantAgent / UserProxyAgent pair on the other backend, runs proxy.initiate_chat(helper, message=task)
              and returns the summary.  (The 0.2 notebooks wrap a nested chat in a function this way; that is from
              memory, the installed package ships no examples.  The library's own register_nested_chats is a reply
              trigger on an agent, not a tool, so it is not used.)
              Exceptions of the helper run are not caught here: the lead's proxy turns any tool exception into the tool
              result "Error: <message>" (execute_function, conversable_agent.py:2326).
  switch      the chat history of both agents (`chat_messages`, "A dictionary of conversations from agent to list of
              messages") goes through JSON and is given to a second pair, whose assistant runs on the other backend,
              with the constructor argument `chat_messages` ("the previous chat messages that this agent had in the past
              with other agents. Can be used to give the agent a memory by providing the chat history. This will allow
              the agent to resume previous had conversations.").  The dict is keyed by the peer agent, so it is created
              first and filled once both agents exist.  The next turn is initiate_chat(..., clear_history=False).
  console     silent=True ("(Experimental) whether to print the messages for this conversation") plus stdout redirected
              around the call: "EXECUTING FUNCTION ..." and streamed text are printed regardless of `silent`.
`compact` is ignored (no history bounding is configured).
"""
import os

from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = False          # the helper is exposed with a hand-written tool function


def make(topology, P, Cb, stream, compact=False):
    os.environ["AUTOGEN_USE_DOCKER"] = "0"
    import contextlib
    import io
    import json
    import logging

    import autogen

    from .drivers import Driver
    # console only: the client logs "Model ... is not found. The cost will be 0." to stdout for every model call
    logging.getLogger("autogen.oai.client").setLevel(logging.ERROR)

    def llm_config(b):
        return {"config_list": [{"model": b[1], "base_url": b[0] + "/v1", "api_key": "x"}], "cache_seed": None,
                "timeout": 40, "max_retries": 0, "stream": bool(stream)}

    def pair(b, system, fns, names, history=None):
        """-> (assistant on backend b, the user proxy that executes its tools)."""
        ha, hu = ({}, {}) if history else (None, None)
        proxy = autogen.UserProxyAgent(names[1], human_input_mode="NEVER", code_execution_config=False,
                                       max_consecutive_auto_reply=MAXC, chat_messages=hu,
                                       is_termination_msg=lambda m: not m.get("tool_calls"))
        asst = autogen.AssistantAgent(names[0], system_message=system, llm_config=llm_config(b), chat_messages=ha)
        if history:
            ha[proxy], hu[asst] = history["assistant"], history["proxy"]
        for f in fns:
            autogen.register_function(f, caller=asst, executor=proxy, name=f.__name__, description=f.__doc__.strip())
        return asst, proxy

    def finish(res):
        # No status in ChatResult: a chat stopped by max_consecutive_auto_reply ends on the assistant's tool calls.
        if res.chat_history and res.chat_history[-1].get("tool_calls"):
            raise RuntimeError("autogen02: the chat stopped at max_consecutive_auto_reply with tool calls not executed")
        return res.summary

    def chat(asst, proxy, q, clear_history):
        with contextlib.redirect_stdout(io.StringIO()):
            return finish(proxy.initiate_chat(asst, message=q, clear_history=clear_history, silent=True))

    pf = list(probes("P"))
    if topology == "tool":
        def ask_helper(task: str) -> str:
            """Ask the helper agent to do a task."""
            helper, hproxy = pair(Cb, SYS_C, probes("C"), ("helper", "helper_user"))      # a fresh helper chat per delegation
            return chat(helper, hproxy, task, True)
        pf.append(ask_helper)
    st = {"t": 0}
    st["a"], st["u"] = pair(P, SYS_P, pf, ("lead", "user"))

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:
            # the stored conversation, serialised and reloaded, continues with a second assistant on the other backend
            saved = json.dumps({"assistant": st["a"].chat_messages[st["u"]], "proxy": st["u"].chat_messages[st["a"]]})
            st["a"], st["u"] = pair(Cb, SYS_P, probes("P"), ("lead", "user"), history=json.loads(saved))
        return chat(st["a"], st["u"], q, False)
    return Driver(turn, lambda task: call(ASK, task=task))
