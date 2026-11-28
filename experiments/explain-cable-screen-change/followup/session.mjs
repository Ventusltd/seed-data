import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { once } from 'node:events';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

const here = rel => fileURLToPath(new URL(rel, import.meta.url));
const metrics = ['before_length', 'after_length'];
const hash = value => createHash('sha256').update(value).digest('hex');

export function packet(flags, version = 'v1', scope = '') {
  const payloads = {}, subject = 'fictional-cable', time = '2026-11-28T00:00:00Z';
  const evidence = metrics.map(metric => {
    const row = { id: metric, metric, source: 'validated_case_input:' + hash(scope), state: 'missing' };
    if (!flags[metric]) return row;
    const path = metric + '.json';
    const raw = JSON.stringify({ subject, metric, observed_at: time, value: 1, unit: 'flag' });
    payloads[path] = raw;
    return { ...row, state: 'observed', path, observed_at: time, sha256: hash(raw), bytes: Buffer.byteLength(raw) };
  });
  const manifest = JSON.stringify({ schema: 'seed.synthetic-bench-evidence.v1', subject, evidence });
  return { version, manifest, digest: hash(manifest), payloads };
}

export async function open(mode) {
  const child = spawn(process.env.EXPLAIN_PYTHON || 'python', [
    '-u', here('worker.py'),
    here('../../economical-seeds/next-invention/reduction/sufficiency/identify_missing_evidence.py'), mode,
  ], { stdio: ['pipe', 'pipe', 'inherit'] });
  const reader = createInterface({ input: child.stdout });
  const replies = reader[Symbol.asyncIterator]();
  const exited = once(child, 'close');
  exited.catch(() => {});
  async function next() {
    const reply = await Promise.race([replies.next(), exited.then(() => ({ done: true }))]);
    if (reply.done) throw new Error('Persistent evidence adapter ended before replying');
    return JSON.parse(reply.value);
  }
  try {
    const ready = await next();
    if (ready.status !== 'ready' || ready.mode !== mode) throw new Error('Unexpected evidence adapter handshake');
  } catch (error) {
    child.kill();
    throw error;
  }
  return {
    async exchange(value) {
      child.stdin.write(JSON.stringify(value) + '\n');
      return next();
    },
    async close() {
      child.stdin.end();
      await exited;
      reader.close();
    },
  };
}
