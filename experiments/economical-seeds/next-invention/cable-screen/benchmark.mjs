/** Measure equivalent cable-option decisions in interleaved fresh workers. */
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';

const HERE = fileURLToPath(import.meta.url);
const fixtureUrl = new URL('./fixture.json', import.meta.url);
const rounds = 7;
const iterations = 1024;

function normalized(value) {
  if (typeof value === 'number') return Number(value.toPrecision(11));
  if (Array.isArray(value)) return value.map(normalized);
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, normalized(value[key])]));
  }
  return value;
}

async function sample(mode, repo) {
  const start = performance.now();
  const coldCpu = process.cpuUsage();
  const payload = readFileSync(fixtureUrl);
  const fixture = JSON.parse(payload);
  let invoke, logicalPinnedBytes = 0;
  if (mode === 'composed') {
    const { loadInstruments, screen } = await import('./route-screen.mjs');
    const modules = await loadInstruments(repo);
    logicalPinnedBytes = modules.logicalSourceBytes;
    invoke = data => screen(data, modules);
  } else {
    ({screen: invoke} = await import('./baseline.mjs'));
  }
  const first = invoke(fixture);
  const setupAndFirstResultMs = performance.now() - start;
  const setupAndFirstResultCpu = process.cpuUsage(coldCpu);
  const witness = createHash('sha256').update(JSON.stringify(normalized(first))).digest('hex');

  for (let i = 0; i < 128; i++) invoke(fixture);
  const t = performance.now();
  const cpu = process.cpuUsage();
  let warmWitness = 0;
  for (let i = 0; i < iterations; i++) warmWitness += invoke(fixture).options[0].electrical.lossW;
  const warmBatchMs = performance.now() - t;
  const warm = process.cpuUsage(cpu);
  assert.equal(warmWitness, first.options[0].electrical.lossW * iterations);
  return {
    mode, witness, setupAndFirstResultMs, warmBatchMs,
    setupAndFirstResultCpuUs: setupAndFirstResultCpu.user + setupAndFirstResultCpu.system,
    warmBatchCpuUs: warm.user + warm.system,
    peakWorkerRssBytes: process.resourceUsage().maxRSS * 1024,
    fixtureBytes: payload.length, pinnedDependencyPayloadBytes: logicalPinnedBytes,
    warmInvocations: iterations, inferenceCalls: 0, humanInterventions: 0
  };
}

const [, , first, second, third] = process.argv;
if (first === '--worker') {
  assert(['composed', 'independent'].includes(second));
  console.log(JSON.stringify(await sample(second, third)));
} else {
  if (!first || !second) throw new Error('Usage: node benchmark.mjs <engine-checkout> <new-receipt.json>');
  const samples = [];
  for (let i = 0; i < rounds; i++) {
    const order = i % 2 ? ['independent', 'composed'] : ['composed', 'independent'];
    for (const mode of order) {
      const start = performance.now();
      const raw = execFileSync(process.execPath, [HERE, '--worker', mode, first]);
      const workerWallMs = performance.now() - start;
      samples.push({ ...JSON.parse(raw), workerWallMs });
    }
  }
  assert.equal(new Set(samples.map(sample => sample.witness)).size, 1, 'Comparable answers disagree');
  const metrics = ['setupAndFirstResultMs', 'setupAndFirstResultCpuUs', 'warmBatchMs', 'warmBatchCpuUs',
    'peakWorkerRssBytes', 'fixtureBytes', 'pinnedDependencyPayloadBytes', 'workerWallMs'];
  const medians = Object.fromEntries(['composed', 'independent'].map(mode => {
    const matched = samples.filter(sample => sample.mode === mode);
    return [mode, Object.fromEntries(metrics.map(name =>
      [name, matched.map(sample => sample[name]).sort((a, b) => a - b)[Math.floor(rounds / 2)]]))];
  }));
  const receipt = {
    schema: 'seed.cable-screen.cost-comparison.v1',
    platform: process.platform, node: process.version, rounds, iterations, medians, samples,
    boundaries: {
      startup: 'Worker wall includes launch. In-process setup includes pinned Git extraction for composition.',
      cpu: 'Node process CPU only. Git child CPU and RSS are outside process counters.',
      bytes: 'Counts the shared input JSON and explicit verified Git payload bytes. Implicit module loads, Git on-disk reads and physical movement are outside the counters.',
      operating_conditions: 'Interleaved fresh processes. Cache state and competing system activity uncontrolled.',
      energy: 'No validated joule or watt-hour instrumentation.',
      inference: 'No timed invocations used model or GPU execution. Authoring cost is recorded separately.'
    }
  };
  writeFileSync(second, JSON.stringify(receipt, null, 2) + '\n', { flag: 'wx' });
  console.log(JSON.stringify(medians, null, 2));
}
