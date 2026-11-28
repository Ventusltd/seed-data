import { packet } from './session.mjs';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

const root = new URL('../../economical-seeds/next-invention/', import.meta.url);
const pinned = {
  'reduction/projected.mjs': 'e3ac6314fcefc1351c6c6b3c569e630bf96f6160d66f8392c7a3f7ad36615c3f',
  'cable-screen/route-screen.mjs': '315ab43679156e2ba19516e7d76526bbd305dc78bf2a02ed8094cb760139f7b8',
};
for (const [rel, digest] of Object.entries(pinned)) {
  const actual = createHash('sha256').update(readFileSync(new URL(rel, root))).digest('hex');
  if (actual !== digest) throw new Error('Screener source differs from pin');
}
const { prepareProjectedScreen } = await import(new URL('reduction/projected.mjs', root));
const screen = await prepareProjectedScreen(process.env.EXPLAIN_ENGINE || 'ventus-grid-engine');
const num = v => Number(v.toFixed(6));
const bounds = (n, low, high) => Number.isFinite(n) && n >= low && n <= high;
function validate(input) {
  if (!input || typeof input !== 'object' || Object.keys(input).sort().join() !== 'after,before') {
    throw new Error('Expected before and after scenarios');
  }
  for (const side of [input.before, input.after]) {
    if (!side || typeof side !== 'object' ||
        Object.keys(side).some(key => key !== 'currentA' && key !== 'lengthM') ||
        !bounds(side.currentA, 1, 1000) || (Object.hasOwn(side, 'lengthM') && !bounds(side.lengthM, 1000, 10000))) {
      throw new Error('Invalid current or declared installed length');
    }
  }
}

function result(side) {
  const route = { id: 'fictional', straightLineKm: 1, crossings: [] };
  if (Object.hasOwn(side, 'lengthM')) route.installedLengthM = side.lengthM;
  return screen({
    electrical: { currentA: side.currentA, nominalVolts: 1000, resistanceOhmPerKm: 0.2,
      reactanceOhmPerKm: 0.1, powerFactor: 0.8, phases: 'single' },
    options: [route],
  }).options[0].electrical;
}

const describe = r => r.status === 'computed' ? num(r.dropV) + ' V and ' + num(r.lossW) + ' W' : 'unavailable';
const exact = (a,b) => a.dropV === b.dropV && a.lossW === b.lossW;

export async function explain(input, session, version = 'v1') {
  validate(input);
  const {before, after} = input, changes = [];
  const length = before.lengthM !== after.lengthM, current = before.currentA !== after.currentA;
  const metres = v => v === undefined ? 'unknown' : num(v) + ' m';
  if (length) changes.push('Installed length ' + metres(before.lengthM) + ' to ' + metres(after.lengthM));
  if (current) changes.push((length ? 'current ' : 'Current ') + num(before.currentA) + ' A to ' + num(after.currentA) + ' A');
  const scope = JSON.stringify([before.currentA, before.lengthM, after.currentA, after.lengthM]);
  const work = await session.exchange(packet({
    before_length: Object.hasOwn(before, 'lengthM'),
    after_length: Object.hasOwn(after, 'lengthM')
  }, version, scope));
  if (work.status !== 'ok') throw new Error(work.reason);
  const { coverage } = work;
  const a = result(before), b = result(after);
  if (coverage.before_length !== (a.status === 'computed') || coverage.after_length !== (b.status === 'computed')) {
    throw new Error('Evidence and screener disagree');
  }
  let difference, reason;
  if (!coverage.before_length || !coverage.after_length) {
    difference = 'Before: ' + describe(a) + '. After: ' + describe(b) + '.';
    const missing = !coverage.before_length && !coverage.after_length ? 'Both cases need'
      : coverage.before_length ? 'The after case needs' : 'The before case needs';
    reason = missing + ' a declared installed length. The change cannot be explained.';
  } else {
    difference = 'Voltage drop ' + num(a.dropV) + ' V to ' + num(b.dropV)
      + ' V; loss ' + num(a.lossW) + ' W to ' + num(b.lossW) + ' W.';
    if (!length && !current) {
      if (!exact(a,b)) throw new Error('Identical inputs produced different results');
      reason = 'The model returned the same result. There is no change to explain.';
    } else if (length && current) {
      const l = result({...before, lengthM: after.lengthM}), c = result({...before, currentA: after.currentA});
      reason = 'With the before case as the baseline, length alone produced ' + describe(l)
        + '; current alone produced ' + describe(c) + '. These replays do not establish a unique split of the joint change.';
    } else {
      const replay = result(length ? {...before, lengthM: after.lengthM} : {...before, currentA: after.currentA});
      if (!exact(replay,b)) throw new Error('Controlled replay failed to reproduce result');
      reason = 'Changing only ' + (length ? 'installed length' : 'current') + ' in the model reproduced the result.';
    }
  }
  const text = 'Inputs: ' + (changes.length ? changes.join('; ') + '.' : 'No changes.')
    + '\nResult: ' + difference + '\nEvidence: ' + reason;
  return { text, work };
}
