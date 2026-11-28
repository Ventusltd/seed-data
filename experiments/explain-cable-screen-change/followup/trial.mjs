import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';
import { open, packet } from './session.mjs';

const contract = readFileSync(new URL('../original/acceptance.json', import.meta.url));
assert.equal(createHash('sha256').update(contract).digest('hex'),
  '0dc63a1b98d1606eaf642b681f153e660d9adfb0075c2327cc34c4c742adfcbf');
const cases = JSON.parse(contract);
const joint = cases.cases.find(row => row.id === 'joint');

async function acceptance(mode) {
  const { explain } = await import('./explain.mjs');
  const session = await open(mode);
  try {
    for (const {input, expected} of cases.cases) assert.equal((await explain(input, session)).text, expected);
    for (const input of cases.refusals) await assert.rejects(() => explain(input, session));
    const flags = { before_length: true, after_length: true };
    const v1 = packet(flags, 'v1', 'changed-evidence-control');
    const v2 = packet(flags, 'v2', 'changed-evidence-control');
    assert.equal(v1.digest, v2.digest);
    const first = await session.exchange(v1);
    assert.equal(first.full_verifications, 1);
    const repeat = await session.exchange(v1);
    assert.equal(repeat.cache_hit, mode === 'reuse');
    const differentVersion = await session.exchange(v2);
    assert.equal(differentVersion.full_verifications, 1);
    assert.equal(differentVersion.cache_hit, false);
    const changed = structuredClone(v1);
    const key = 'after_length.json';
    changed.payloads[key] = changed.payloads[key].replace('"value":1', '"value":0');
    assert.notEqual(changed.payloads[key], v1.payloads[key]);
    assert.equal(Buffer.byteLength(changed.payloads[key]), Buffer.byteLength(v1.payloads[key]));
    const refusal = await session.exchange(changed);
    assert.deepEqual(refusal, { status: 'refused', reason: 'Changed evidence payload' });
    const afterRefusal = await session.exchange(v1);
    assert.equal(afterRefusal.cache_hit, mode === 'reuse');
    assert.deepEqual(afterRefusal.coverage, first.coverage);
    return { golden: cases.cases.length, refusedInputs: cases.refusals.length,
      repeatWasHit: repeat.cache_hit, sameDigestNewVersionWasReverified: true,
      unchangedManifestSameSizeTamper: refusal, originalResultRecoveredAfterRefusal: true };
  } finally {
    await session.close();
  }
}

function work(rows) {
  const keys = ['full_verifications', 'manifest_bytes', 'payload_bytes_hashed', 'prototype_payload_bytes'];
  return Object.fromEntries(keys.map(k => [k, rows.reduce((sum, row) => sum + row[k], 0)]));
}

async function measurement(mode) {
  const init = performance.now();
  const { explain } = await import('./explain.mjs');
  const session = await open(mode);
  const startupMs = performance.now() - init;
  try {
    const start = performance.now();
    const first = await explain(joint.input, session);
    const firstMs = performance.now() - start;
    assert.equal(first.text, joint.expected);
    assert.equal(first.work.full_verifications, 1);
    const repeated = [], repeatStart = performance.now();
    for (let i = 0; i < 8; i++) {
      const result = await explain(joint.input, session);
      assert.equal(result.text, joint.expected);
      assert.equal(result.work.cache_hit, mode === 'reuse');
      repeated.push(result.work);
    }
    return { mode, startupMs, firstMs, repeatedMs: performance.now()-repeatStart,
      first: work([first.work]), repeated: work(repeated) };
  } finally {
    await session.close();
  }
}

const [, , arg, mode] = process.argv;
if (arg === '--worker') {
  console.log(JSON.stringify(await measurement(mode)));
} else {
  assert(arg, 'Usage: node trial.mjs <new-receipt.json>');
  const checks = { verify: await acceptance('verify'), reuse: await acceptance('reuse') };
  const samples = [];
  for (let i = 0; i < 5; i++) {
    for (const nextMode of i % 2 ? ['reuse','verify'] : ['verify','reuse']) {
      const result = execFileSync(process.execPath, [fileURLToPath(import.meta.url), '--worker', nextMode],
        { encoding: 'utf8', timeout: 20000 });
      samples.push(JSON.parse(result));
    }
  }
  const medians = {};
  for (const k of ['verify','reuse']) {
    const subset = samples.filter(row => row.mode === k);
    medians[k] = Object.fromEntries(['startupMs', 'firstMs', 'repeatedMs'].map(field =>
      [field, subset.map(row => row[field]).sort((a,b)=>a-b)[2]]));
  }
  const receipt = { checks, medians, samples, platform:process.platform,node:process.version,
    scope: 'Five interleaved Node workers per mode. Startup ends at persistent adapter ready, including screener imports and exact Git blob checks, excluding Node process launch. First explanation starts on a cold evidence cache. Repeat is eight calls on the same fixture. Every request verifies manifest hash and actual body hashes before lookup. The cache is process-local with fixed policy, date, budget and code pin.' };
  writeFileSync(arg, JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({checks,medians},null,2));
}
