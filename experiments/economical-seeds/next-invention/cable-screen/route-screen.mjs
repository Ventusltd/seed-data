/** Compare declared cable-route options using three pinned SEED dependencies. */
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

export const REVISION = '00c5df92cf0c714f3e7e9824dcd170c634ce7d76';
export const SOURCES = [
  { path: 'engine/route-obstacles.js', tablet: 2689, blob: '36ab4d0b96d35c92691a048705dde56a27679f38' },
  { path: 'engine/corridor-estimate.js', tablet: 2675, blob: '6951c9652cdb7ab2a3b3e5c29450f0c97adc5395' },
  { path: 'engine/voltage-drop.js', tablet: 2692, blob: '85f48ecf7effabb47973b0a056f90e82b8196ef2' }
];

export async function loadInstruments(repo) {
  const request = SOURCES.map(({path}) => REVISION + ':' + path).join('\n') + '\n';
  const bodies = execFileSync('git', ['--no-lazy-fetch', '-C', repo, 'cat-file', '--batch'],
    { input: request, maxBuffer: 131072 });
  let offset = 0;
  const pending = SOURCES.map(({path, blob}) => {
    const end = bodies.indexOf(10, offset);
    if (end === -1) throw new Error('Incomplete pinned Git response');
    const [id, type, sizeString] = bodies.toString('ascii', offset, end).split(' ');
    const size = Number(sizeString);
    const bytes = bodies.subarray(end + 1, end + 1 + size);
    if (id !== blob || type !== 'blob' || !Number.isSafeInteger(size) ||
        size <= 0 || size !== bytes.length || bodies[end + 1 + size] !== 10 ||
        createHash('sha1').update('blob ' + size + '\0').update(bytes).digest('hex') !== blob) {
      throw new Error('Missing or altered dependency: ' + path);
    }
    offset = end + size + 2;
    return bytes;
  });
  if (offset !== bodies.length) throw new Error('Unexpected trailing source bytes');
  // Evaluate only the three verified blobs. No mutable module path enters the loader.
  const [obstacles, corridor, voltage] = await Promise.all(pending.map(bytes =>
    import('data:text/javascript;base64,' + bytes.toString('base64'))));
  return { obstacles, corridor, voltage, logicalSourceBytes: pending.reduce((n, body) => n + body.length, 0) };
}

const positive = value => Number.isFinite(value) && value > 0;
const nonnegative = value => Number.isFinite(value) && value >= 0;
const has = (row, key) => Object.hasOwn(row, key);

export function screen(input, { obstacles, corridor, voltage }) {
  const { electrical: e, options } = input || {};
  if (!e || !positive(e.currentA) || !positive(e.nominalVolts) || !positive(e.resistanceOhmPerKm) ||
      !nonnegative(e.reactanceOhmPerKm) || !positive(e.powerFactor) || e.powerFactor > 1 ||
      !['single', 'three'].includes(e.phases) || !Array.isArray(options) || !options.length) {
    throw new TypeError('Expected a complete electrical contract and at least one route option');
  }

  const seen = new Set();
  const rows = options.map(route => {
    if (!route || typeof route.id !== 'string' || !route.id.trim() || seen.has(route.id) ||
        !positive(route.straightLineKm) || !Number.isFinite(route.straightLineKm * 1000) ||
        !Array.isArray(route.crossings)) throw new TypeError('Invalid or duplicate route option');
    seen.add(route.id);

    const declared = has(route, 'installedLengthM');
    if (declared && (!positive(route.installedLengthM) ||
        route.installedLengthM < route.straightLineKm * 1000)) {
      throw new RangeError('Installed length must cover the stated straight-line distance');
    }

    for (const entry of route.crossings) {
      if (!entry || typeof entry.type !== 'string' || !Object.hasOwn(obstacles.OBSTACLES, entry.type) ||
          (has(entry, 'count') && (!Number.isSafeInteger(entry.count) || entry.count < 1)) ||
          has(entry, 'widthM') !== has(entry, 'setbackM') ||
          (has(entry, 'widthM') && (!positive(entry.widthM) || !positive(entry.setbackM))) ||
          (has(entry, 'depthM') && (!has(entry, 'widthM') || !nonnegative(entry.depthM)))) {
        throw new TypeError('Invalid crossing declaration');
      }
    }

    const schedule = obstacles.crossingSchedule({ crossings: route.crossings });
    if (!Number.isSafeInteger(schedule.crossingCount) || !Number.isFinite(schedule.addedLengthM)) {
      throw new RangeError('Crossing totals exceed the supported range');
    }
    const estimate = schedule.corridorApplicable ? corridor.forCable(route.straightLineKm) : null;
    if (estimate?.km !== null && estimate?.km !== undefined && !Number.isFinite(estimate.km)) {
      throw new RangeError('Corridor estimate exceeds the supported range');
    }

    let electrical = { status: 'needs_installed_length' };
    if (declared) {
      const lengthM = route.installedLengthM;
      const dropV = voltage.voltageDropVolts({ ...e, lengthM }).value;
      const dropPct = voltage.dropPercent({ dropVolts: dropV, nominalVolts: e.nominalVolts }).value;
      const lossW = voltage.lossesWatts({ ...e, lengthM }).value;
      if (![dropV, dropPct, lossW].every(positive)) throw new RangeError('Electrical result exceeds the supported range');
      electrical = { status: 'computed', lengthM, dropV, dropPct, lossW };
    }

    return {
      id: route.id,
      corridor: { status: !estimate ? 'blocked' : estimate.km === null ? 'below_minimum' : 'indicative',
        km: estimate?.km ?? null },
      crossings: { count: schedule.crossingCount, trenchless: schedule.trenchlessCount,
        openCut: schedule.openCutCount, declaredLengthM: schedule.addedLengthM,
        undeclaredCount: schedule.items.reduce((n, entry) => n + (entry.lengthDeclared ? 0 : entry.count), 0) },
      electrical
    };
  });

  const lowest = rows.reduce((minimum, row) => Math.min(minimum, row.electrical.lossW ?? Infinity), Infinity);
  return { options: rows, lowestLossIds: rows.filter(row => row.electrical.lossW === lowest)
    .map(row => row.id).sort() };
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const [input, repo, ...extra] = process.argv.slice(2);
  if (!input || !repo || extra.length) {
    console.error('Usage: node route-screen.mjs <declared-input.json> <engine-git-checkout>');
    process.exitCode = 2;
  } else {
    try {
      const request = JSON.parse(readFileSync(input, 'utf8'));
      const runtime = await loadInstruments(repo);
      console.log(JSON.stringify({ ...screen(request, runtime), provenance: {
        repository: 'Ventusltd/ventus-grid-engine', revision: REVISION, sources: SOURCES }
      }, null, 2));
    } catch (error) {
      console.error(error.message);
      process.exitCode = 1;
    }
  }
}
