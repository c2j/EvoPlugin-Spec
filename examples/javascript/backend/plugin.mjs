#!/usr/bin/env node
// EvoBuddy external plugin reference backend — plain JavaScript (Node.js >= 18, zero dependencies).
// Contract: plugin.json + stdio NDJSON / JSON-RPC 2.0. See ../../../spec/plugin-protocol.md.
import { createInterface } from 'node:readline';
import * as fs from 'node:fs';
import * as path from 'node:path';

const REF_KEY = '$eb_file';
const CAPABILITIES = ['rpc.invoke', 'event.emit', 'host.action', 'file.ref'];
const PROGRESS_PCTS = [25, 50, 75, 100];
const PROGRESS_DELAY_MS = 400;

function writeFrame(frame) {
  process.stdout.write(JSON.stringify(frame) + '\n');
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function hasRef(value) {
  if (Array.isArray(value)) return value.some(hasRef);
  if (value !== null && typeof value === 'object') {
    return Object.prototype.hasOwnProperty.call(value, REF_KEY) || Object.values(value).some(hasRef);
  }
  return false;
}

function resolveRefs(spoolDir, value) {
  if (Array.isArray(value)) return value.map((item) => resolveRefs(spoolDir, item));
  if (value !== null && typeof value === 'object') {
    if (Object.prototype.hasOwnProperty.call(value, REF_KEY)) return readRef(spoolDir, value);
    const resolved = {};
    for (const [key, member] of Object.entries(value)) resolved[key] = resolveRefs(spoolDir, member);
    return resolved;
  }
  return value;
}

function readRef(spoolDir, members) {
  const body = members[REF_KEY];
  if (body === null || typeof body !== 'object' || Array.isArray(body)) {
    throw new Error('malformed $eb_file reference');
  }
  if (typeof body.path !== 'string') throw new Error('malformed $eb_file reference: no path');
  if (typeof body.bytes !== 'number' || !Number.isInteger(body.bytes) || body.bytes < 0) {
    throw new Error('malformed $eb_file reference: no bytes');
  }
  let root;
  try {
    root = fs.realpathSync(spoolDir);
  } catch (err) {
    throw new Error(`spool dir is unusable: ${err.message}`);
  }
  let full;
  try {
    full = fs.realpathSync(body.path);
  } catch (err) {
    throw new Error(`cannot resolve ${body.path}: ${err.message}`);
  }
  if (full !== root && !full.startsWith(root + path.sep)) {
    throw new Error(`${body.path} is outside the spool dir`);
  }
  const meta = fs.statSync(full);
  if (!meta.isFile() || meta.size !== body.bytes) {
    throw new Error(`${body.path} is not the declared ${body.bytes} bytes`);
  }
  const text = fs.readFileSync(full, 'utf8');
  let value;
  try {
    value = JSON.parse(text);
  } catch (err) {
    throw new Error(`${body.path} is not JSON: ${err.message}`);
  }
  fs.unlinkSync(full);
  return value;
}

function spill(spoolDir, inlineLimit, value) {
  const text = JSON.stringify(value);
  const bytes = Buffer.byteLength(text, 'utf8');
  if (bytes <= inlineLimit) return value;
  fs.mkdirSync(spoolDir, { recursive: true });
  const file = path.join(spoolDir, `plugin-${process.pid}-${process.hrtime.bigint()}.json`);
  fs.writeFileSync(file, text, 'utf8');
  return { [REF_KEY]: { path: file, bytes } };
}

let spoolDir = '';
let inlineLimit = 1024 * 1024;
const workers = new Set();

function startProgressJob(jobId, name) {
  const worker = (async () => {
    for (const pct of PROGRESS_PCTS) {
      await sleep(PROGRESS_DELAY_MS);
      writeFrame({
        jsonrpc: '2.0',
        method: 'event.emit',
        params: { topic: 'job.progress', payload: { jobId, name, pct } },
      });
    }
  })();
  workers.add(worker);
  worker.finally(() => workers.delete(worker));
}

async function waitForWorkers() {
  await Promise.allSettled([...workers]);
}

function respond(id, result) {
  writeFrame({ jsonrpc: '2.0', id, result });
}

function respondError(id, code, message) {
  writeFrame({ jsonrpc: '2.0', id, error: { code, message } });
}

function hostAction(params) {
  writeFrame({ jsonrpc: '2.0', method: 'host.action', params });
}

// Returns true when the read loop should stop (system.shutdown).
async function handleLine(line) {
  let req;
  try {
    req = JSON.parse(line);
  } catch {
    return false;
  }
  if (req === null || typeof req !== 'object' || Array.isArray(req)) return false;
  const hasId = Object.prototype.hasOwnProperty.call(req, 'id');
  const id = req.id;
  const method = typeof req.method === 'string' ? req.method : '';
  const params = req.params !== null && typeof req.params === 'object' ? req.params : {};

  if (method === 'system.init') {
    if (typeof params.spool_dir === 'string') spoolDir = params.spool_dir;
    if (typeof params.inline_limit === 'number') inlineLimit = params.inline_limit;
    if (hasId) {
      respond(id, {
        ok: true,
        supported_protocol: 1,
        capabilities: CAPABILITIES,
      });
    }
    return false;
  }

  if (method === 'rpc.invoke') {
    const cmd = typeof params.cmd === 'string' ? params.cmd : '';
    const rawArgs = params.args === undefined ? null : params.args;
    const spilled = hasRef(rawArgs);
    let args;
    try {
      args = resolveRefs(spoolDir, rawArgs);
    } catch (err) {
      if (hasId) respondError(id, -32602, err.message);
      return false;
    }
    const argsObj = args !== null && typeof args === 'object' ? args : {};
    switch (cmd) {
      case 'job.start': {
        const name = typeof argsObj.name === 'string' ? argsObj.name : 'demo';
        const jobId = `JOB_${process.pid}`;
        if (hasId) respond(id, { jobId });
        startProgressJob(jobId, name);
        break;
      }
      case 'blob.echo': {
        const bytes = Buffer.byteLength(JSON.stringify(args), 'utf8');
        if (hasId) respond(id, { bytes, spilled });
        break;
      }
      case 'blob.generate': {
        const wanted = typeof argsObj.bytes === 'number' ? argsObj.bytes : 12 * 1024 * 1024;
        const payload = { blob: 'a'.repeat(wanted) };
        try {
          const result = spill(spoolDir, inlineLimit, payload);
          if (hasId) respond(id, result);
        } catch (err) {
          if (hasId) respondError(id, -32603, err.message);
        }
        break;
      }
      case 'action.jump': {
        hostAction({
          type: 'open_eb_action',
          uri: 'eb-action://workbench/hello-workbench?from=backend',
        });
        if (hasId) respond(id, { ok: true });
        break;
      }
      case 'action.unknown': {
        hostAction({ type: 'toast', text: '宿主不认这个动作' });
        if (hasId) respond(id, { ok: true });
        break;
      }
      default:
        if (hasId) respondError(id, -32601, `unknown cmd: ${cmd}`);
    }
    return false;
  }

  if (method === 'system.shutdown') {
    if (hasId) respond(id, { ok: true });
    return true;
  }
  return false;
}

async function main() {
  // argv (--stdio) is informational; the channel is always stdin/stdout.
  const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
  let stopped = false;
  for await (const line of rl) {
    if (!line.trim()) continue;
    if (await handleLine(line)) {
      stopped = true;
      break;
    }
  }
  if (stopped) {
    rl.close();
    process.stdin.destroy();
  }
  // stdin EOF / shutdown: let progress workers flush before exiting.
  await waitForWorkers();
}

await main();
