// OpenAI Node SDK (npm `openai` 7.x) tool runner behind a JSON-lines bridge for conv/drv_openainode.py.
//
// The package lives in /bulk/agent-serving/node/openainode/node_modules.  ES modules do not use NODE_PATH and resolve
// bare imports from the importing file's directory, so the Python driver runs this file as
//     node --input-type=module -e "<this source>"        with cwd = /bulk/agent-serving/node/openainode
// (an evaluated module resolves its imports from the working directory).
//
// Protocol (one JSON object per line; the same as vercelai_bridge.mjs):
//   in   {"op":"init","topology","P":[base,model],"C":[base,model],"stream","sysP","sysC","maxSteps"}
//   in   {"op":"turn","q"}                       -> out {"op":"done","out"} | {"op":"error","err":"Name: message"}
//   out  {"op":"tool","id","agent":"P"|"C","name","args"}      -> in {"id","result"} | {"id","error"}
// Tools are not implemented here: the tool `function` forwards the call to Python and throws an Error on {"error"}.
//
// Only the public API of the installed version (7.64.0 does not ship helpers.md and its README has no tool-runner
// section; the documentation in the package is the JSDoc of src/resources/chat/completions/completions.ts `runTools`,
// src/lib/RunnableFunction.ts and src/lib/AbstractChatCompletionRunner.ts):
//   loop      client.chat.completions.runTools({model, messages, tools, stream}, {maxChatCompletions})
//             tools: [{type: 'function', function: {name, description, parameters: <JSON schema>, function, parse}}]
//   result    await runner.finalContent()   ("resolves with the content of the final ChatCompletionMessage, or rejects
//             if an error occurred or the stream ended prematurely")
//   session   runner.messages = "Mutable conversation history, including initial input, assistant replies, and tool
//             results": the messages after the input ones are appended to the stored list
//   helper    ask_helper's `function` runs a second runTools on the other backend and returns its finalContent()
// Non-default settings: maxRetries: 0 (default 2), timeout: 40000 ms (default 10 min), maxChatCompletions: maxSteps
// (default 10).  Everything else is the SDK's default (tool_choice 'auto', parallel tool execution, no `strict`).
// The only check added here: a run whose finalContent() is null / undefined is reported as an error (the runner ends
// without throwing when the maxChatCompletions limit is reached while the model still asks for tools, or when the
// final message has no content); for the lead the turn fails, for the helper ask_helper throws (and a throwing tool
// function makes the lead's runner reject).  What the runner itself does with cut, empty and failed answers is
// described in conv/drv_openainode.py.
import { createInterface } from 'node:readline';

import OpenAI from 'openai';

const send = obj => process.stdout.write(JSON.stringify(obj) + '\n');

let cfg = null;          // the init message
let clients = null;      // {P, C}
let leadTools = null;
let messages = [];       // the lead's conversation (ChatCompletionMessageParam[]), kept across user turns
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

function fnTool(name, description, parameters, fn) {
  return { type: 'function', function: { name, description, parameters, function: fn, parse: JSON.parse } };
}

function probeTools(agent) {
  return [
    fnTool(
      'get_weather',
      'Get weather for a city.',
      { type: 'object', properties: { city: { type: 'string' }, unit: { type: 'string' } }, required: ['city'] },
      remote(agent, 'get_weather'),
    ),
    fnTool(
      'lookup',
      'Look something up.',
      {
        type: 'object',
        properties: { query: { type: 'string' }, limit: { type: 'integer' }, exact: { type: 'boolean' } },
        required: ['query'],
      },
      remote(agent, 'lookup'),
    ),
    fnTool('ping', 'Ping.', { type: 'object', properties: {} }, remote(agent, 'ping')),
  ];
}

// ---- one run of the SDK's tool runner, for the lead and for the helper
async function run({ who, backend, input, tools }) {
  const [client, model] = clients[backend];
  const runner = client.chat.completions.runTools(
    { model, messages: input, tools, stream: cfg.stream },
    { maxChatCompletions: cfg.maxSteps },
  );
  const content = await runner.finalContent();          // rejects when the run failed
  if (content == null) {
    // not thrown by the SDK: the run ended with an assistant message without content
    const all = runner.allChatCompletions();
    const last = all[all.length - 1]?.choices?.[0];
    throw new Error(
      `${who}: finalContent() is null after ${all.length} chat completion(s) (limit ${cfg.maxSteps}); last finish_reason ` +
        `${JSON.stringify(last?.finish_reason)}, ${last?.message?.tool_calls?.length ?? 0} tool call(s) in the last message`,
    );
  }
  // runner.messages starts with the input messages (the same objects) in this version; keep only what the run added
  const all = runner.messages;
  const hasInput = all.length >= input.length && input.every((m, i) => all[i] === m);
  return { content, produced: hasInput ? all.slice(input.length) : all };
}

function init(m) {
  cfg = m;
  const client = ([base, model]) => [new OpenAI({ baseURL: base + '/v1', apiKey: 'x', maxRetries: 0, timeout: 40000 }), model];
  clients = { P: client(m.P), C: client(m.C) };
  messages = [{ role: 'system', content: m.sysP }];
  leadTools = probeTools('P');
  if (m.topology === 'tool') {
    const helperTools = probeTools('C');
    leadTools.push(
      fnTool(
        'ask_helper',
        'Ask the helper agent to do a task.',
        { type: 'object', properties: { task: { type: 'string' } }, required: ['task'] },
        async ({ task }) => {
          const r = await run({
            who: 'helper',
            backend: 'C',
            input: [
              { role: 'system', content: cfg.sysC },
              { role: 'user', content: task },              // a fresh helper conversation per delegation
            ],
            tools: helperTools,
          });
          return r.content;
        },
      ),
    );
  }
}

async function turn(q) {
  turnNo += 1;
  let backend = 'P';
  if (cfg.topology === 'switch' && turnNo >= 2) {
    if (turnNo === 2) messages = JSON.parse(JSON.stringify(messages));      // the stored conversation, reloaded
    backend = 'C';                                                           // continues on the other backend
  }
  const input = [...messages, { role: 'user', content: q }];
  const r = await run({ who: 'lead', backend, input, tools: leadTools });
  messages = [...input, ...r.produced];                  // a failed turn leaves `messages` as it was
  return r.content;
}

function describe(e) {
  if (!(e instanceof Error)) return `Error: ${typeof e === 'string' ? e : JSON.stringify(e)}`;
  const name = e.name && e.name !== 'Error' ? e.name : e.constructor?.name || 'Error';
  return `${name}: ${e.message}`;
}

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
        if (process.env.OAN_DEBUG) console.error(e);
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
