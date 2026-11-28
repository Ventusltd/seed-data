import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';
import { loadInstruments, screen } from '../cable-screen/route-screen.mjs';
import { project } from './projected.mjs';

const fixture = JSON.parse(readFileSync(new URL('../cable-screen/fixture.json', import.meta.url)));
const n = 1024;
const here = fileURLToPath(import.meta.url);

if (process.argv[2] === '--worker') {
  const mode = process.argv[3];
  const t0 = performance.now();
  const runtime = await loadInstruments(process.argv[4]);
  const provider = mode === 'projected' ? project(runtime) : runtime;
  const setupMs = performance.now() - t0;
  const result = screen(fixture, provider);
  for (let i = 0; i < 128; i++) screen(fixture, provider);
  const cpu = process.cpuUsage();
  const t1 = performance.now();
  let witness = 0;
  for (let i = 0; i < n; i++) witness += screen(fixture, provider).options[0].electrical.lossW;
  const warmMs = performance.now() - t1;
  const used = process.cpuUsage(cpu);
  assert.equal(witness, result.options[0].electrical.lossW * n);
  console.log(JSON.stringify({ mode, setupMs, warmMs, cpuUs: used.user + used.system,
    peakProcessBytes: process.resourceUsage().maxRSS * 1024,
    pinnedInputBytes: runtime.logicalSourceBytes, result }));
} else {
  const [checkout, outfile] = process.argv.slice(2);
  assert(checkout && outfile, 'Usage: node measure.mjs <engine-checkout> <new-receipt.json>');
  const samples = [];
  for (let i = 0; i < 5; i++) {
    const order = i % 2 ? ['projected', 'reference'] : ['reference', 'projected'];
    for (const mode of order) samples.push(JSON.parse(execFileSync(process.execPath,
      [here, '--worker', mode, checkout], { encoding: 'utf8' })));
  }
  for (const row of samples) assert.deepEqual(row.result, samples[0].result);
  const medians = {};
  for (const mode of ['reference', 'projected']) {
    const group = samples.filter(row => row.mode === mode);
    medians[mode] = Object.fromEntries(['setupMs', 'warmMs', 'cpuUs', 'peakProcessBytes',
      'pinnedInputBytes'].map(field => [field, group.map(x => x[field]).sort((a, b) => a - b)[2]]));
  }
  writeFileSync(outfile, JSON.stringify({
    medians, batches: 5, invocationsPerWarmBatch: n, node: process.version, platform: process.platform,
    limits: 'Interleaved fresh workers. Setup performs the same Git pin checks in both modes. Reported CPU and memory describe Node. Timing is host- and workload-dependent. Energy unmeasured.',
    samples: samples.map(({result, ...row}) => row)
  }, null, 2) + '\n', { flag: 'wx' });
  console.log(JSON.stringify(medians, null, 2));
}
