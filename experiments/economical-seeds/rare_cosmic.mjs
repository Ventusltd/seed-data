/* Probe the exact COSMIC addressing code from a pinned Git object. */
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';
import vm from 'node:vm';

const revision = 'dbe20b06c1ac107e902b93354f8e8a37b0462ad0';
const repository = process.env.COSMIC_REPO || fileURLToPath(new URL('./cosmic-source/', import.meta.url));
const git = (...args) => execFileSync('git', ['--no-lazy-fetch', '-C', repository, ...args]);
const read = (path) => git('show', `${revision}:${path}`);
const sha256 = (data) => createHash('sha256').update(data).digest('hex');
const blobId = (data) => createHash('sha1').update(`blob ${data.length}\0`).update(data).digest('hex');
const htmlBytes = read('index.html');
const htmlBlob = blobId(htmlBytes);
assert.equal(htmlBlob, '41a9007eb8480538552240829c5cf7a137e0445c');
const html = htmlBytes.toString('utf8');
const placementBegin = html.indexOf('const RHO_MAX');
const camera = html.indexOf('// --------------------------------------------------------------------------------- the camera');
assert(placementBegin > 0 && camera > placementBegin);
const constants = ['GOLDEN', 'GOLD32', 'PER_PIXEL', 'fmt'].map(name => {
  const match = html.match(new RegExp(`^const ${name} = [^\n]+$`, 'm'));
  assert(match, name);
  return match[0];
});
constants.push(html.match(/^const words = [^\n]+$/m)?.[0] || (() => {
  const name = 'function words(';
  const start = html.indexOf(name);
  const end = html.indexOf('\n}', start);
  assert(start !== -1 && end !== -1);
  return html.slice(start, end + 2);
})());

async function start(cartridge, fault) {
  const calls = [];
  const memory = {};
  const context = vm.createContext({
    URLSearchParams, location: { search: `?u=${cartridge}` },
    performance, hud: { textContent: 'starting' }, big: {}, sub: {},
    cv: { height: 847 }, memory,
    fetch: async (path) => {
      let bytes = read(path);
      const identity = { path, bytes: bytes.length, git_blob: blobId(bytes), sha256: sha256(bytes) };
      if (fault && /^commits\//.test(path)) bytes = Buffer.from(fault(bytes.toString('utf8')));
      calls.push({ ...identity, delivered_bytes: bytes.length });
      memory[path] = bytes.toString('utf8');
      return { ok: true, json: () => JSON.parse(memory[path]), text: () => memory[path] };
    }
  });
  vm.runInContext(`let scale = 0.92, pan = [0, 0], tween = null; function restart() {}
    ${constants.join('\n')}
    ${html.slice(placementBegin, camera)}
    Object.defineProperties(memory, {
      ready: { get: () => Boolean(root) },
      total: { get: () => TOTAL },
      rows: { get: () => root.children.map(n => [n.label, n.value]) },
    });
    memory.collapse = async (k) => {
      target = null;
      await collapseTo(k);
      if (!target) return null;
      return { k: target.k, path: target.path.map(n => n.label), offset: target.m, x: target.x,
        y: target.y, fetches: target.fetches, childError: target.node.badChildren, shape: target.node.shape,
        expectsChild: Boolean(LEVELS[target.node.depth]?.child),
        center: [target.node.x,target.node.y], rho: target.node.rho,
        hw: target.node.hw, hh: target.node.hh, zoom: tween.s1 };
    };`, context, { filename: 'cosmic/index.html@' + revision });
  for (let i = 0; !memory.ready && i < 50; i++) await new Promise(setImmediate);
  assert(memory.ready, context.hud.textContent);
  return { memory, calls };
}

async function probe(system, k, expectedPath, expectedOffset, reads) {
  const startCount = system.calls.length;
  const output = await system.memory.collapse(k);
  const extra_reads = system.calls.slice(startCount);
  if (expectedPath) {
    assert.deepEqual(Array.from(output.path), expectedPath);
    assert.equal(output.offset, expectedOffset);
    assert.equal(output.fetches, reads);
    assert(Number.isFinite(output.x) && Number.isFinite(output.y) && output.zoom > 0);
    const [cx, cy] = output.center;
    if (output.shape === 'rect') {
      assert(Math.abs(output.x - cx) <= output.hw && Math.abs(output.y - cy) <= output.hh);
    } else {
      assert(Math.hypot(output.x - cx, output.y - cy) <= output.rho);
    }
  } else {
    assert.equal(output, null);
  }
  assert.equal(extra_reads.length, reads);
  return { ordinal: k, target: output, new_reads: extra_reads };
}

function exactTarget(target) {
  if (!target) throw new RangeError('Ordinal is outside the cartridge total');
  if (target.expectsChild) throw new Error(target.childError || 'Selected sector did not resolve');
  return target;
}

async function invoke([ordinal, cartridge = 'universe.json', ...extra]) {
  const k = Number(ordinal);
  if (!/^\d+$/.test(ordinal) || !Number.isSafeInteger(k) || extra.length ||
    !['universe.json', 'wafer.json'].includes(cartridge)) {
    throw new Error('Usage: node rare_cosmic.mjs [ordinal [universe.json|wafer.json]]');
  }
  const system = await start(cartridge);
  const bootstrap = system.calls.slice();
  const target = exactTarget(await system.memory.collapse(k));
  console.log(JSON.stringify({ cartridge, revision, tablet: 6187, total: system.memory.total,
    bootstrap, target, addressed_sector: system.calls.slice(bootstrap.length) }, null, 2));
}

async function prove() {
  const estate = await start('universe.json');
  assert.deepEqual(estate.calls.map(x => x.path), ['universe.json', 'belt.tsv']);
  assert.equal(estate.memory.total, 37_929_011_953);
  assert.equal(estate.memory.rows.length, 67);
  const estateBootstrap = estate.calls.slice();
  const first = await probe(estate, 17_901, ['cosmic', 'a1e5abcf3f62'], 0, 1);
  assert.equal(first.new_reads[0].path, 'commits/00.tsv');
  const cached = await probe(estate, 35_790, ['cosmic', 'a1e5abcf3f62'], 17_889, 0);
  const outside = [await probe(estate, -1, null, null, 0),
                   await probe(estate, estate.memory.total, null, null, 0)];

  // Independently linear-check the last line of the largest sector using only its
  // already-loaded rows and sibling counts. The addressing call never sees this oracle.
  const sectorIndex = estate.memory.rows.findIndex(([name]) => name === 'globalgrid2050');
  const precedingCounts = estate.memory.rows.slice(0, sectorIndex).map(([, count]) => count);
  const largestOrdinal = precedingCounts.reduce((sum, count) => sum + count, 0)
                         + estate.memory.rows[sectorIndex][1] - 1;
  assert(largestOrdinal > 2 ** 32);
  const expectedSector = `commits/${sectorIndex.toString().padStart(2, '0')}.tsv`;
  const endReadCount = estate.calls.length;
  const endTarget = await estate.memory.collapse(largestOrdinal);
  const lastReads = estate.calls.slice(endReadCount);
  assert.equal(lastReads.length, 1);
  assert.equal(lastReads[0].path, expectedSector);
  const rows = estate.memory[expectedSector].split('\n').filter(line => line && line[0] !== '#');
  const [, count, , label] = rows.at(-1).split('\t');
  const length = Number(count);
  assert.equal(rows.length, 5_054);
  assert.deepEqual(Array.from(endTarget.path), ['globalgrid2050', label]);
  assert.equal(endTarget.offset, length - 1);
  assert.equal(endTarget.fetches, 1);

  const wafer = await start('wafer.json');
  assert.equal(wafer.memory.total, 67_518_045_832);
  assert.equal(wafer.memory.rows.length, 97);
  const waferProbe = await probe(wafer, 858_000_000, ['die +1+0'], 0, 0);
  assert.equal(waferProbe.target.shape, 'rect');
  assert.equal(waferProbe.target.center[0], 26.08 / 150);
  assert.equal(waferProbe.target.center[1], 0);

  const mismatched = await start('universe.json', text => text.replace('\t17901\t', '\t17900\t'));
  const fallback = await mismatched.memory.collapse(17_901);
  assert.deepEqual(Array.from(fallback.path), ['cosmic']);
  assert.match(fallback.childError, /children sum to 35,790, parent holds 35,791/);
  assert.equal(fallback.offset, 17_901);
  assert.throws(() => exactTarget(fallback), /children sum/);

  console.log(JSON.stringify({
    status: 'bounded pass with witnessed failure fallback',
    contract: 'Select a member by an ordinal over additive ranges, opening only its relevant sector, with layout supplied by the cartridge.',
    applicability: 'Pinned two-level code estate and one-level computed wafer fixtures. No browser rendering, inverse pixel test, or complete data scan.',
    command: 'node rare_cosmic.mjs',
    example_invocation: 'node rare_cosmic.mjs 17901 universe.json',
    source: {
      repository: 'Ventusltd/cosmic', revision, path: 'index.html', git_blob: htmlBlob,
      sha256: sha256(htmlBytes), stars_tablet: 6187,
      stars_elements: { ensureChildren: 134863, findByOrdinal: 134865, leafPosition: 134905, collapseTo: 134906 },
      source_link: `https://github.com/Ventusltd/cosmic/blob/${revision}/index.html#L435-L530`
    },
    estate: { total: estate.memory.total, sectors: estate.memory.rows.length,
      bootstrap: estateBootstrap, cold_boundary: first, already_resident: cached,
      high_ordinal: { ordinal: largestOrdinal, target: endTarget, new_reads: lastReads }, outside },
    wafer: { total: wafer.memory.total, bootstrap: wafer.calls, boundary: waferProbe },
    malformed_child: {
      injected_change: 'Subtract one counted unit in the selected sector.',
      detected: fallback.childError,
      returned: fallback,
      violates_exact_leaf_contract: true,
      instrument_wrapper_refused: true,
      interpretation: 'The UI still receives a parent-level target. Exact callers need to reject this incomplete refinement explicitly.'
    },
    limitations: [
      'Fetch was substituted with local reads of pinned Git blobs. Read counts and bytes describe those artifacts, without a network latency claim.',
      'Rendering and inverse pixel addressing were outside this probe.',
      'Resolved estate leaf is an ordinal within a commit range. The cartridge does not map it to original file path and line bytes.',
      'Estates and wafer counts are prior cartridge measures, without a new historical sweep or a physical wafer measurement.'
    ],
    runtime_ai_calls: 0, gpu_used: false, energy_measured: false
  }, null, 2));
}

if (process.argv.length > 2) {
  try {
    await invoke(process.argv.slice(2));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
} else {
  await prove();
}
