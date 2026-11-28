// LangChain.js / LangGraph.js (npm `langchain` 1.x createAgent on @langchain/langgraph 1.x, @langchain/openai 1.x)
// behind a JSON-lines bridge for conv/drv_langgraphjs.py.  The JavaScript counterpart of drivers.py `mk_langgraph`.
//
// The packages live in /bulk/agent-serving/node/langgraphjs/node_modules.  ES modules do not use NODE_PATH and
// resolve bare imports from the importing file's directory, so the Python driver runs this file as
//     node --input-type=module -e "<this source>"        with cwd = /bulk/agent-serving/node/langgraphjs
// (an evaluated module resolves its imports from the working directory).
//
// Protocol (one JSON object per line; the same as conv/js/vercelai_bridge.mjs):
//   in   {"op":"init","topology","P":[base,model],"C":[base,model],"stream","sysP","sysC","maxSteps"}
//   in   {"op":"turn","q"}                       -> out {"op":"done","out"} | {"op":"error","err":"Name: message"}
//   out  {"op":"tool","id","agent":"P"|"C","name","args"}      -> in {"id","result"} | {"id","error"}
// Tools are not implemented here: the tool functions forward the call to Python and throw an Error on {"error"}.
//
// Only documented API of the installed version (JSDoc in node_modules/langchain/dist/agents/{index,types,ReactAgent}.d.ts):
//   agent     createAgent({ model, tools, systemPrompt, checkpointer })              (types.d.ts, CreateAgentParams)
//   model     new ChatOpenAI({ model, apiKey, configuration: { baseURL }, maxRetries, timeout, streaming })
//   tools     tool(fn, { name, description, schema: z.object(...) })                  (index.d.ts, "Basic agent with tools")
//   session   checkpointer: new MemorySaver() + config.configurable.thread_id, the same for every user turn
//   run       agent.invoke({ messages: [{ role: "user", content }] }, { configurable, recursionLimit })
//   helper    ask_helper: a hand-written tool that invokes a second createAgent on the helper's backend with a fresh
//             message list and returns the text of its last message (sub-agent as a tool)
//   switch    a second createAgent on the other backend with the SAME checkpointer and thread_id, from user turn 2 on
// Non-default settings: maxRetries: 0, timeout: 40000, streaming (as asked), recursionLimit: 2 * maxSteps + 6
// (default 25).  Everything else is the library's default: createAgent version "v2" (one Send task per tool call),
// the ToolNode's default error handling, no middleware.
// The only check added on top of the library: a run whose last message still has tool calls is raised.
// Network: globalThis.fetch is wrapped so that only the two backends can be reached.  Reason: with `streaming: true`
// ChatOpenAI estimates token usage after every call (@langchain/openai chat_models/completions.js `_generate` ->
// getNumTokens) and @langchain/core then downloads the tokenizer table from https://tiktoken.pages.dev
// (@langchain/core/dist/utils/tiktoken.js).  The refused download makes the library fall back to its documented-in-code
// approximation (length / 4, a console.warn on stderr); the estimate is only reported in llmOutput.estimatedTokenUsage.
import { randomUUID } from 'node:crypto';
import { createInterface } from 'node:readline';

import { MemorySaver } from '@langchain/langgraph';
import { ChatOpenAI } from '@langchain/openai';
import { createAgent, tool } from 'langchain';
import { z } from 'zod';

const send = obj => process.stdout.write(JSON.stringify(obj) + '\n');

// ---- network guard: nothing but the configured backends (see the header)
const allowedHosts = new Set();          // host:port of the backends, filled by init
const realFetch = globalThis.fetch;
globalThis.fetch = (input, options) => {
  const url = new URL(typeof input === 'string' || input instanceof URL ? input : input.url);
  if (!allowedHosts.has(url.host)) {
    // "AbortError" is what @langchain/core's AsyncCaller does not retry (its default is 6 retries with backoff)
    const e = new Error(`AbortError: the bridge refuses the non-local request to ${url.host}`);
    e.name = 'AbortError';
    return Promise.reject(e);
  }
  return realFetch(input, options);
};

let cfg = null;          // the init message
let lead = null;         // the lead agent (backend P)
let lead2 = null;        // topology "switch": the lead on backend C, same checkpointer and thread
let runConfig = null;    // { configurable: { thread_id }, recursionLimit }
let turnNo = 0;
let nextId = 0;
const pending = new Map();       // tool request id -> {resolve, reject}

// ---- tools: executed in Python
function remote(agent, name) {
  return args =>
    new Promise((resolve, reject) => {
      const id = ++nextId;
      pending.set(id, { resolve, reject });
      send({ op: 'tool', id, agent, name, args });
    });
}

function probeTools(agent) {
  return [
    tool(remote(agent, 'get_weather'), {
      name: 'get_weather',
      description: 'Get weather for a city.',
      schema: z.object({ city: z.string(), unit: z.string().optional() }),
    }),
    tool(remote(agent, 'lookup'), {
      name: 'lookup',
      description: 'Look something up.',
      schema: z.object({ query: z.string(), limit: z.int().optional(), exact: z.boolean().optional() }),
    }),
    tool(remote(agent, 'ping'), {
      name: 'ping',
      description: 'Ping.',
      schema: z.object({}),
    }),
  ];
}

// The text of the last message of a finished run (what mk_langgraph returns: m.text, else str(m.content)).
function lastText(who, state) {
  const m = state.messages.at(-1);
  // The one check that is not the library's: the run "finished" although its last message asks for tools.
  if (m?.tool_calls?.length) throw new Error(`${who}: the run ended with ${m.tool_calls.length} pending tool call(s) in its last message`);
  return typeof m.text === 'string' ? m.text : String(m.content);
}

function init(m) {
  cfg = m;
  for (const [base] of [m.P, m.C]) allowedHosts.add(new URL(base).host);
  const model = ([base, name]) =>
    new ChatOpenAI({
      model: name,
      apiKey: 'x',
      configuration: { baseURL: base + '/v1' },
      maxRetries: 0,
      timeout: 40000,
      streaming: Boolean(m.stream),
    });
  const recursionLimit = 2 * m.maxSteps + 6;
  const tools = probeTools('P');
  if (m.topology === 'tool') {
    const helper = createAgent({ model: model(m.C), tools: probeTools('C'), systemPrompt: m.sysC });
    tools.push(
      tool(
        async ({ task }) => {
          // no checkpointer: every delegation starts a fresh helper conversation
          const result = await helper.invoke({ messages: [{ role: 'user', content: task }] }, { recursionLimit });
          return lastText('helper', result);
        },
        { name: 'ask_helper', description: 'Ask the helper agent to do a task.', schema: z.object({ task: z.string() }) },
      ),
    );
  }
  const checkpointer = new MemorySaver();
  lead = createAgent({ model: model(m.P), tools, systemPrompt: m.sysP, checkpointer });
  lead2 = m.topology === 'switch' ? createAgent({ model: model(m.C), tools, systemPrompt: m.sysP, checkpointer }) : lead;
  runConfig = { configurable: { thread_id: randomUUID() }, recursionLimit };
}

async function turn(q) {
  turnNo += 1;
  const agent = turnNo === 1 ? lead : lead2;
  const result = await agent.invoke({ messages: [{ role: 'user', content: q }] }, runConfig);
  return lastText('lead', result);
}

const describe = e => (e instanceof Error ? `${e.name}: ${e.message}` : `Error: ${typeof e === 'string' ? e : JSON.stringify(e)}`);

const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on('line', line => {
  if (!line.trim()) return;
  const m = JSON.parse(line);
  if (m.op === 'init') {
    init(m);
  } else if (m.op === 'turn') {
    turn(m.q).then(
      out => send({ op: 'done', out }),
      e => {
        if (process.env.LGJS_DEBUG) console.error(e);
        send({ op: 'error', err: describe(e) });
      },
    );
  } else if (pending.has(m.id)) {
    const { resolve, reject } = pending.get(m.id);
    pending.delete(m.id);
    if ('error' in m) reject(new Error(String(m.error)));
    else resolve(m.result);
  }
});
rl.on('close', () => process.exit(0));
