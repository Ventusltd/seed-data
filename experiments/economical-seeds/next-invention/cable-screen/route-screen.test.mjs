import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { loadInstruments, screen } from './route-screen.mjs';
import { screen as conventional } from './baseline.mjs';

const repo = process.env.VENTUS_ENGINE_REPO;
assert(repo, 'Set VENTUS_ENGINE_REPO to a checkout containing the pinned Git commit');
const dependencies = await loadInstruments(repo);
const fixture = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'));
const composed = input => screen(input, dependencies);

function equivalent(actual, expected, at = 'result') {
  if (typeof expected === 'number') {
    assert(Math.abs(actual - expected) <= 1e-10 * Math.max(1, Math.abs(expected)), at);
  } else if (expected && typeof expected === 'object') {
    assert.deepEqual(Object.keys(actual).sort(), Object.keys(expected).sort(), at);
    for (const key of Object.keys(expected)) equivalent(actual[key], expected[key], at + '.' + key);
  } else {
    assert.equal(actual, expected, at);
  }
}

test('model produces hand-checked voltage, loss and crossing length', () => {
  const answer = composed(fixture);
  const first = answer.options[0];
  equivalent(first.electrical, { status: 'computed', lengthM: 1000, dropV: 44, dropPct: 4.4, lossW: 4000 });
  assert.equal(first.crossings.declaredLengthM, 60);
  assert.equal(first.corridor.km, 1.245);
  assert.deepEqual(answer.lowestLossIds, ['alternative-land', 'land']);
});

test('marine refusal affects only the corridor and keeps declared-length arithmetic', () => {
  const water = composed(fixture).options[1];
  assert.deepEqual(water.corridor, { status: 'blocked', km: null });
  assert.equal(water.crossings.undeclaredCount, 2);
  assert.equal(water.electrical.lossW, 6000);
});

test('straight-line and indicative corridor lengths never become electrical inputs', () => {
  const row = composed(fixture).options[2];
  assert.deepEqual(row.corridor, { status: 'below_minimum', km: null });
  assert.deepEqual(row.electrical, { status: 'needs_installed_length' });
  const noMeasurements = structuredClone(fixture);
  for (const item of noMeasurements.options) delete item.installedLengthM;
  assert.deepEqual(composed(noMeasurements).lowestLossIds, []);
});

test('independently authored comparator matches both phase modes and deep crossing quantities', () => {
  equivalent(composed(fixture), conventional(fixture));
  const varied = structuredClone(fixture);
  varied.electrical.phases = 'three';
  varied.options[0].crossings[0].depthM = 8;
  varied.options[0].crossings[0].count = 2;
  const output = composed(varied);
  equivalent(output, conventional(varied));
  equivalent(output.options[0].crossings.declaredLengthM, 4 * Math.sqrt(30 ** 2 + 8 ** 2));
  equivalent(output.options[0].electrical.lossW, 6000);
  equivalent(output.options[0].electrical.dropV, Math.sqrt(3) * 22);
});

test('both paths refuse incomplete, contradictory or unsupported declarations', () => {
  const edits = [
    a => { delete a.electrical.reactanceOhmPerKm; },
    a => { a.electrical.powerFactor = 80; },
    a => { a.electrical.currentA = Number.MAX_VALUE; },
    a => { a.options[1].id = 'land'; },
    a => { a.options[0].installedLengthM = 999; },
    a => { a.options[0].crossings[0].type = '__proto__'; },
    a => { delete a.options[0].crossings[0].setbackM; },
    a => { a.options[0].crossings[0].count = 0; },
    a => { a.options[0].crossings[0].count = Number.MAX_SAFE_INTEGER + 1; },
    a => { a.options[0].crossings[0].widthM = Number.MAX_VALUE;
           a.options[0].crossings[0].setbackM = Number.MAX_VALUE; }
  ];
  for (const edit of edits) {
    const sample = structuredClone(fixture);
    edit(sample);
    assert.throws(() => composed(sample));
    assert.throws(() => conventional(sample));
  }
});

test('expected source is unavailable in an unrelated checkout', async () => {
  await assert.rejects(() => loadInstruments(process.cwd()), /Missing or altered dependency|git/i);
});
