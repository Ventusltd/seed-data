import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadInstruments, screen } from '../cable-screen/route-screen.mjs';
import { screen as conventional } from '../cable-screen/baseline.mjs';
import { project } from './projected.mjs';

export const fixture = JSON.parse(readFileSync(new URL('../cable-screen/fixture.json', import.meta.url)));

export function verify(runtime) {
  const reduced = project(runtime);
  const compare = input => assert.deepEqual(screen(input, reduced), screen(input, runtime));
  compare(fixture);
  let generatedVectors = 0;
  for (const phases of ['single', 'three']) {
    for (const powerFactor of [0.0001, 0.6, 0.8, 0.999, 1]) {
      for (const type of Object.keys(runtime.obstacles.OBSTACLES)) {
        const input = structuredClone(fixture);
        input.electrical.phases = phases;
        input.electrical.powerFactor = powerFactor;
        input.options[0].crossings = [
          { type, widthM: 31, setbackM: 15.5, depthM: 7.1, count: 3 },
          { type, count: 2 },
        ];
        compare(input);
        generatedVectors++;
      }
    }
  }

  const extreme = structuredClone(fixture);
  extreme.electrical = {
    currentA: 1, nominalVolts: 1e308, resistanceOhmPerKm: 1e307,
    reactanceOhmPerKm: 0, powerFactor: 1, phases: 'single',
  };
  compare(extreme);
  assert(Math.abs(screen(extreme, reduced).options[0].electrical.dropPct - 20) < 1e-12);
  let conventionalBoundary = 'finite percentage on the independent implementation';
  let independent;
  try {
    independent = conventional(extreme);
  } catch (error) {
    assert.match(error.message, /percentage drop/);
    conventionalBoundary = '100 * drop overflows before division whereas pinned drop/nominal*100 remains finite';
  }
  if (independent) assert(Math.abs(independent.options[0].electrical.dropPct - 20) < 1e-12);

  const invalid = [
    input => { input.electrical.currentA = Number.MIN_VALUE; },
    input => { input.electrical.currentA = Number.MAX_VALUE; },
    input => { input.electrical.powerFactor = 80; },
    input => { input.electrical.resistanceOhmPerKm = 0; },
    input => { input.options[0].installedLengthM = 999; },
    input => { input.options[0].crossings[0].type = '__proto__'; },
    input => { delete input.options[0].crossings[0].widthM; },
    input => { input.options[0].crossings[0].depthM = -1; },
    input => { input.options[0].crossings[0].count = Number.MAX_SAFE_INTEGER;
      input.options[0].crossings.push({type:'railway'}); },
    input => { input.options[0].crossings[0].widthM = Number.MAX_VALUE;
      input.options[0].crossings[0].setbackM = Number.MAX_VALUE; },
  ];
  for (const edit of invalid) {
    const input = structuredClone(fixture);
    edit(input);
    assert.throws(() => screen(input, runtime));
    assert.throws(() => screen(input, reduced));
  }
  return { exactKnownAndGenerated: 2 + generatedVectors, alignedRefusals: invalid.length,
    conventionalExtremeRefusal: conventionalBoundary };
}

if (process.argv[2]) console.log(JSON.stringify(verify(await loadInstruments(process.argv[2])), null, 2));
