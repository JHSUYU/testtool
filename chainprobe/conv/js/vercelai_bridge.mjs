// Vercel AI SDK (npm `ai` 7.x + @ai-sdk/openai-compatible 3.x) behind a JSON-lines bridge for conv/drv_vercelai.py.
//
// The packages live in /bulk/agent-serving/node/vercelai/node_modules.  ES modules do not use NODE_PATH and resolve
// bare imports from the importing file's directory, so the Python driver runs this file as
//     node --input-type=module -e "<this source>"        with cwd = /bulk/agent-serving/node/vercelai
// (an evaluated module resolves its imports from the working directory).
//
// Protocol (one JSON object per line):
//   in   {"op":"init","topology","P":[base,model],"C":[base,model],"stream","sysP","sysC","maxSteps"}
//   in   {"op":"turn","q"}                       -> out {"op":"done","out"} | {"op":"error","err":"Name: message"}
//   out  {"op":"tool","id","agent":"P"|"C","name","args"}      -> in {"id","result"} | {"id","error"}
// Tools are not implemented here: `execute` forwards the call to Python and throws an Error on {"error"}.
//
// Only documented API of the installed major version (docs = node_modules/ai/docs):
//   loop      generateText / streamText with `stopWhen: isStepCount(n)`      (03-ai-sdk-core/15-tools-and-tool-calling.mdx,
//             "Multi-Step Calls (using stopWhen)"; v7 renamed stepCountIs -> isStepCount, system -> instructions)
//   session   messages.push(user); run; messages.push(...result.responseMessages)     (same file, "Response Messages";
//             v7 name of result.response.messages; `await result.responseMessages` for streamText)
//   stream    `for await (const part of result.stream)`; `error` parts are how streamText reports errors
//             (03-ai-sdk-core/50-error-handling.mdx, "Handling streaming errors (streaming with `error` support)")
//   helper    a tool whose execute runs another generateText / streamText and returns `result.text`, with the
//             tool's abortSignal passed through   (03-agents/06-subagents.mdx, "Basic Subagent Without Streaming")
// Non-default settings: maxRetries: 0, timeout: { stepMs: 40000 }, stopWhen (the default is a single step).
// The SDK does not throw for a run that ends with finishReason "length" / "error" / "content-filter" or at the step
// limit (stoppedBy "stop-condition"); run() raises in these cases, for the lead (-> {"op":"error"}) and for the
// helper (-> the SDK turns the exception of ask_helper into a tool-error for the lead's model).
// No telemetry integration is registered (v7 emits telemetry only to registered integrations).
import { createInterface } from 'node:readline';

import { createOpenAICompatible } from '@ai-sdk/openai-compatible';
import { generateText, isStepCount, streamText, tool } from 'ai';
import { z } from 'zod';

const send = obj => process.stdout.write(JSON.stringify(obj) + '\n');
const INCOMPLETE = ['length', 'error', 'content-filter'];      // a run the SDK reports through fields, not by throwing

let cfg = null;          // the init message
let models = null;       // {P, C}
let leadTools = null;
let messages = [];       // the lead's conversation (ModelMessage[]), kept across user turns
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
  return {
    get_weather: tool({
      description: 'Get weather for a city.',
      inputSchema: z.object({ city: z.string(), unit: z.string().optional() }),
      execute: remote(agent, 'get_weather'),
    }),
    lookup: tool({
      description: 'Look something up.',
      inputSchema: z.object({ query: z.string(), limit: z.int().optional(), exact: z.boolean().optional() }),
      execute: remote(agent, 'lookup'),
    }),
    ping: tool({
      description: 'Ping.',
      inputSchema: z.object({}),
      execute: remote(agent, 'ping'),
    }),
  };
}

// ---- one multi-step run (the SDK's tool loop), for the lead and for the helper
async function run({ who, model, instructions, messages, tools, abortSignal }) {
  const options = {
    model,
    instructions,
    messages,
    tools,
    stopWhen: isStepCount(cfg.maxSteps),
    maxRetries: 0,
    timeout: { stepMs: 40000 },
    abortSignal,
  };
  let r;
  if (cfg.stream) {
    const s = streamText(options);
    let failed = false;
    let error;
    for await (const part of s.stream) {
      // streamText does not throw: "Errors become part of the stream" (05-generating-text.mdx); read to the end, then raise
      if (part.type === 'error' && !failed) {
        failed = true;
        error = part.error;
      }
    }
    if (failed) throw error instanceof Error ? error : new Error(typeof error === 'string' ? error : JSON.stringify(error));
    r = {
      text: await s.text,
      finishReason: await s.finishReason,
      stoppedBy: await s.stoppedBy,
      responseMessages: await s.responseMessages,
    };
  } else {
    const g = await generateText(options);
    r = { text: g.text, finishReason: g.finishReason, stoppedBy: g.stoppedBy, responseMessages: g.responseMessages };
  }
  // A run that did not complete is reported by the SDK through these fields only (nothing is thrown): raise it.
  if (INCOMPLETE.includes(r.finishReason)) throw new Error(`${who}: the run ended with finishReason "${r.finishReason}"`);
  if (r.stoppedBy != null && r.stoppedBy !== 'model') throw new Error(`${who}: the tool loop was ended by "${r.stoppedBy}" (step limit ${cfg.maxSteps})`);
  return r;
}

function init(m) {
  cfg = m;
  const model = ([base, name]) => createOpenAICompatible({ name: 'local', baseURL: base + '/v1', apiKey: 'x' }).chatModel(name);
  models = { P: model(m.P), C: model(m.C) };
  leadTools = probeTools('P');
  if (m.topology === 'tool') {
    const helperTools = probeTools('C');
    leadTools.ask_helper = tool({
      description: 'Ask the helper agent to do a task.',
      inputSchema: z.object({ task: z.string() }),
      execute: async ({ task }, { abortSignal }) => {
        const result = await run({
          who: 'helper',
          model: models.C,
          instructions: cfg.sysC,
          messages: [{ role: 'user', content: task }],        // a fresh helper conversation per delegation
          tools: helperTools,
          abortSignal,
        });
        return result.text;
      },
    });
  }
}

async function turn(q) {
  turnNo += 1;
  let model = models.P;
  if (cfg.topology === 'switch' && turnNo >= 2) {
    if (turnNo === 2) messages = JSON.parse(JSON.stringify(messages));      // the stored conversation, reloaded
    model = models.C;                                                        // continues on the other backend
  }
  const input = [...messages, { role: 'user', content: q }];
  const r = await run({ who: 'lead', model, instructions: cfg.sysP, messages: input, tools: leadTools });
  messages = [...input, ...r.responseMessages];          // a failed turn leaves `messages` as it was
  return r.text;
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
        if (process.env.VAI_DEBUG) console.error(e);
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
