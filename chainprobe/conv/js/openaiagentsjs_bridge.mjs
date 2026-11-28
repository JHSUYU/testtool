// OpenAI Agents SDK for JavaScript (npm `@openai/agents` 0.22.x, `openai` 7.x, zod 4.x) behind a JSON-lines bridge for
// conv/drv_openaiagentsjs.py.
//
// The packages live in /bulk/agent-serving/node/openaiagentsjs/node_modules.  ES modules do not use NODE_PATH and
// resolve bare imports from the importing file's directory, so the Python driver runs this file as
//     node --input-type=module -e "<this source>"        with cwd = /bulk/agent-serving/node/openaiagentsjs
// (an evaluated module resolves its imports from the working directory).
//
// Protocol (one JSON object per line; the same as conv/js/vercelai_bridge.mjs):
//   in   {"op":"init","topology","P":[base,model],"C":[base,model],"stream","sysP","sysC","maxSteps"}
//   in   {"op":"turn","q"}                       -> out {"op":"done","out"} | {"op":"error","err":"Name: message"}
//   out  {"op":"tool","id","agent":"P"|"C","name","args"}      -> in {"id","result"} | {"id","error"}
// Tools are not implemented here: `execute` forwards the call to Python and throws an Error on {"error"}.
//
// Only public API (the npm packages carry no guide pages; "documented" = the JSDoc of the .d.ts files in
// node_modules/@openai/agents-core/dist and agents-openai/dist):
//   model     new OpenAIChatCompletionsModel(new OpenAI({baseURL, apiKey, maxRetries, timeout}), name)   one per backend
//             ("A model that uses (or is compatible with) OpenAI's Chat Completions API", openaiChatCompletionsModel.d.ts)
//   agent     new Agent({name, instructions, model, tools})
//   loop      run(agent, input, {maxTurns, stream}); a streamed run is awaited with `result.completed` ("Await this
//             promise to ensure that the stream has been completed if you are not consuming the stream directly",
//             result.d.ts) and `result.error` ("Error thrown during the run, if any") is raised afterwards
//   tools     tool({name, description, parameters: z.object(...), execute}); optional fields are `.optional()`
//   session   `result.history` ("This can be used as inputs for the next agent run", result.d.ts): the next run gets
//             [...history, {role: 'user', content: q}]; a failed turn leaves the kept history as it was.  (The SDK
//             also has `session:` objects; its only bundled local one, MemorySession, is "intended for demos or tests".)
//   helper    helper.asTool({toolName: 'ask_helper', toolDescription}) with every other option at its default
//   switch    from the second user turn on the same history (through JSON once) runs with a lead agent on backend C
//   tracing   setTracingDisabled(true) (and OPENAI_AGENTS_DISABLE_TRACING=1 in the environment, set by the driver):
//             without it the SDK's default exporter posts every trace to api.openai.com
// Non-default settings: tracing disabled; OpenAI client maxRetries: 0 (default 2) and timeout: 40000 ms (default
// 10 min); maxTurns: maxSteps for the lead's run (default 10).  The helper's nested run keeps the default maxTurns.
// Failures: run() throws (HTTP errors, MaxTurnsExceededError, ModelBehaviorError, ...).  What the SDK reports through
// fields only is raised here: `error` of a streamed result, pending `interruptions`, a run without `finalOutput`.
// The SDK has no field for a model answer cut by the token limit, so nothing is raised for it (see the driver's notes).
import { createInterface } from 'node:readline';

import { Agent, OpenAIChatCompletionsModel, run, setTracingDisabled, tool } from '@openai/agents';
import OpenAI from 'openai';
import { z } from 'zod';

setTracingDisabled(true);

const send = obj => process.stdout.write(JSON.stringify(obj) + '\n');

let cfg = null;          // the init message
let lead = null;         // the lead agent on backend P
let lead2 = null;        // "switch": the same agent on backend C
let history = [];        // AgentInputItem[] of the lead's conversation, kept across user turns
let turnNo = 0;
let nextId = 0;
const pending = new Map();       // tool request id -> {resolve, reject}

// ---- tools: executed in Python
function remote(agent, name) {
  return input =>
    new Promise((resolve, reject) => {
      const id = ++nextId;
      // the arguments as the model sent them (after the SDK's schema validation); an optional field sent as null is dropped
      const args = Object.fromEntries(Object.entries(input ?? {}).filter(([, v]) => v !== null && v !== undefined));
      pending.set(id, { resolve, reject });
      send({ op: 'tool', id, agent, name, args });
    });
}

function probeTools(agent) {
  return [
    tool({
      name: 'get_weather',
      description: 'Get weather for a city.',
      parameters: z.object({ city: z.string(), unit: z.string().optional() }),
      execute: remote(agent, 'get_weather'),
    }),
    tool({
      name: 'lookup',
      description: 'Look something up.',
      parameters: z.object({ query: z.string(), limit: z.int().optional(), exact: z.boolean().optional() }),
      execute: remote(agent, 'lookup'),
    }),
    tool({
      name: 'ping',
      description: 'Ping.',
      parameters: z.object({}),
      execute: remote(agent, 'ping'),
    }),
  ];
}

function init(m) {
  cfg = m;
  const model = ([base, name]) =>
    new OpenAIChatCompletionsModel(new OpenAI({ baseURL: base + '/v1', apiKey: 'x', maxRetries: 0, timeout: 40000 }), name);
  const tools = probeTools('P');
  if (m.topology === 'tool') {
    const helper = new Agent({ name: 'helper', instructions: m.sysC, model: model(m.C), tools: probeTools('C') });
    tools.push(helper.asTool({ toolName: 'ask_helper', toolDescription: 'Ask the helper agent to do a task.' }));
  }
  lead = new Agent({ name: 'lead', instructions: m.sysP, model: model(m.P), tools });
  if (m.topology === 'switch') lead2 = new Agent({ name: 'lead', instructions: m.sysP, model: model(m.C), tools });
}

async function turn(q) {
  turnNo += 1;
  let agent = lead;
  if (cfg.topology === 'switch' && turnNo >= 2) {
    if (turnNo === 2) history = JSON.parse(JSON.stringify(history));        // the stored conversation, reloaded
    agent = lead2;                                                           // continues on the other backend
  }
  const input = [...history, { role: 'user', content: q }];
  let result;
  if (cfg.stream) {
    result = await run(agent, input, { maxTurns: cfg.maxSteps, stream: true });
    await result.completed;
    if (result.error) throw result.error;          // a streamed run reports its failure here
  } else {
    result = await run(agent, input, { maxTurns: cfg.maxSteps });
  }
  // an unfinished run that the SDK reports through fields only
  if (result.interruptions?.length) throw new Error(`the run stopped with ${result.interruptions.length} pending interruption(s)`);
  if (typeof result.finalOutput !== 'string') throw new Error(`the run ended without a final output (finalOutput: ${JSON.stringify(result.finalOutput)})`);
  history = result.history;                        // a failed turn leaves `history` as it was
  return result.finalOutput;
}

// "Name: message"; the errors of the `openai` client all have name "Error", so their class name is used (e.g. InternalServerError)
const describe = e =>
  e instanceof Error
    ? `${e.name !== 'Error' ? e.name : e.constructor?.name || 'Error'}: ${e.message}`
    : `Error: ${typeof e === 'string' ? e : JSON.stringify(e)}`;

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
        if (process.env.OAJS_DEBUG) console.error(e);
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
