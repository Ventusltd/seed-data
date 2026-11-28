import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const raw = readFileSync(new URL('acceptance.json', import.meta.url));
assert.equal(createHash('sha256').update(raw).digest('hex'),
  '0dc63a1b98d1606eaf642b681f153e660d9adfb0075c2327cc34c4c742adfcbf');
const spec = JSON.parse(raw);
const arms = process.argv.slice(2);
assert(arms.length, 'Give one or more arm filenames');
const scratch = mkdtempSync(join(tmpdir(), 'explain-change-'));
const results = {};
try {
  for (const arm of arms) {
    const url = new URL(arm, import.meta.url);
    const { explain } = await import(url);
    for (const row of spec.cases) assert.equal(explain(row.input), row.expected, arm + ': ' + row.id);
    for (const input of spec.refusals) assert.throws(() => explain(input), arm);
    const file = join(scratch, 'request.json');
    const joint = spec.cases.find(row => row.id === 'joint');
    writeFileSync(file, JSON.stringify(joint.input));
    const args = [fileURLToPath(url), file];
    assert.equal(execFileSync(process.execPath, args, { encoding:'utf8' }).trimEnd(), joint.expected);
    writeFileSync(file, JSON.stringify(spec.refusals[0]));
    const rejection = spawnSync(process.execPath, args, { encoding:'utf8' });
    assert.notEqual(rejection.status, 0);
    assert.equal(rejection.stdout, '');
    results[arm] = { successfulFixtures: spec.cases.length, refusals: spec.refusals.length,
      identicalCliWitness: joint.id, invalidCliWithoutSuccessfulOutput: true };
  }
} finally {
  rmSync(scratch, { recursive: true });
}
console.log(JSON.stringify(results, null, 2));
