import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';

const joint = JSON.parse(readFileSync(new URL('acceptance.json', import.meta.url))).cases.find(row => row.id === 'joint');
const repeats = 8;
const [, , mode, arm] = process.argv;
if (mode === '--worker') {
  const start = performance.now();
  const { explain } = await import(new URL(arm, import.meta.url));
  const initMs = performance.now() - start;
  const first = performance.now();
  assert.equal(explain(joint.input), joint.expected);
  const firstMs = performance.now() - first;
  const warm = performance.now();
  for (let i = 0; i < repeats; i++) assert.equal(explain(joint.input), joint.expected);
  console.log(JSON.stringify({ arm, initMs, firstMs, repeatedMs: performance.now()-warm }));
} else {
  assert(mode, 'Pass a new measurement output file');
  const samples = [];
  const here = fileURLToPath(import.meta.url);
  for (let i = 0; i < 5; i++) {
    const order = i % 2 ? ['standalone.mjs','reuse.mjs'] : ['reuse.mjs','standalone.mjs'];
    for (const name of order) {
      const start = performance.now();
      const child = execFileSync(process.execPath,[here,'--worker',name],{encoding:'utf8'});
      samples.push({ ...JSON.parse(child), workerWallMs: performance.now()-start });
    }
  }
  const medians = {};
  for (const name of ['reuse.mjs','standalone.mjs']) {
    const rows = samples.filter(row => row.arm === name);
    medians[name] = Object.fromEntries(['initMs','firstMs','repeatedMs','workerWallMs'].map(key =>
      [key, rows.map(row => row[key]).sort((a,b)=>a-b)[2]]));
  }
  const report = { repeats, workersPerArm: 5, scenario: joint.id, medians, samples,
    scope: 'Fresh Node processes interleaved. Init includes exact pins and Git source checks for reuse. Each reuse call starts one Python adapter and verifies its generated evidence. The repeated interval excludes Node startup and includes the assertion in both arms. Energy unmeasured.' };
  writeFileSync(mode, JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify(medians,null,2));
}
