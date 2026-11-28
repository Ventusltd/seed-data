import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { runInNewContext } from 'node:vm';

const A32 = 1n << 32n;
const MASK = A32 - 1n;
const PINS = {
    cosmic: 'dbe20b06c1ac107e902b93354f8e8a37b0462ad0',
    kuiper: 'f7a4cb9e3a764a72b7133bb275bb5387ea083be2',
    particle: '34153fcbd5e91e4aead765fba9e9d0cac1ebf5ec',
};
const PARTICLE_BLOB = '3de6ed7d81591ffa737656e229858acb278dae4f';
const PARTICLE_SHA = '867bb83466a9dbc35e86952b496b8f498fc0cc289f9d81cd1dcebdc21552db26';
const [, , cosmic, kuiper, particle, ...rest] = process.argv;
if (!cosmic || !kuiper || !particle || rest.length) {
    throw new Error('Usage: node transfer.mjs <cosmic-checkout> <kuiper-belt-checkout> <particle-checkout>');
}

const checkouts = {cosmic, kuiper, particle};
const read = [];
function blob(project, path) {
    const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
    const bytes = execFileSync('git', ['-C', checkouts[project], 'show', PINS[project] + ':' + path],
        {maxBuffer: 1_000_000, env: {...process.env, GIT_NO_LAZY_FETCH: '1'}});
    const gitBlob = createHash('sha1').update('blob ' + bytes.length + '\0').update(bytes).digest('hex');
    read.push({project, commit: PINS[project], path, gitBlob, sha256: sha256(bytes), bytes: bytes.length});
    return bytes.toString('utf8');
}

function table(source) {
    return source.trimEnd().split('\n').filter(row => row && !row.startsWith('#')).map(row => row.split('\t'));
}

function prefix(values, gaps = values.map(() => 0n)) {
    let address = 0n;
    return values.map((count, i) => {
        const start = address + gaps[i];
        address = start + count;
        return {i, start, count, end: address};
    });
}

function locate(records, k) {
    if (k < 0n || k >= records.at(-1).end) return {status: 'outside'};
    let lo = 0;
    let hi = records.length;
    while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (records[mid].start <= k) lo = mid + 1;
        else hi = mid;
    }
    const row = records[lo - 1];
    if (!row || k >= row.end) return {status: 'unissued'};
    return {status: 'issued', row: row.i, offset: (k - row.start).toString()};
}

function widths(counts) {
    const max = counts.reduce((a, b) => a > b ? a : b);
    return {rows: counts.length, maxCount: max.toString(), rowsThatFitLocalUint32: counts.filter(x => x <= A32).length};
}

function addressWidth(count) {
    return {units: count.toString(), largestAddress: (count - 1n).toString(),
        bits: (count - 1n).toString(2).length, fitsUint32: count <= A32};
}

const cosmosSource = blob('cosmic', 'index.html');
const kuiperSource = blob('kuiper', 'index.html');
const kuiperKey = blob('kuiper', 'tools/key.py');
const cosmicConstant = Number(cosmosSource.match(/const GOLD32 = (\d+);/)?.[1]);
const kuiperConstant = Number(kuiperSource.match(/const G32 = (\d+),/)?.[1]);
assert(Number.isSafeInteger(cosmicConstant) && cosmicConstant === kuiperConstant);
assert(cosmosSource.includes('const k32 = (node.seed + m) >>> 0'));
assert(cosmosSource.includes('Math.sqrt((m + 0.5) / node.value)'));
assert(kuiperSource.includes('Math.imul((k % 4294967296) >>> 0, G32)'));
assert(kuiperSource.includes('Math.sqrt(k + 0.5)'));
assert(kuiperSource.includes('uint m = (u_k0lo + uint(gl_VertexID)) *'));
assert(kuiperKey.includes("if not c['k0'] <= k < c['k0'] + c['lines']:"));
assert(kuiperKey.includes('was never issued: it is silence between commits'));

const universe = JSON.parse(blob('cosmic', 'universe.json'));
const cosmicKuiper = JSON.parse(blob('cosmic', 'kuiper.json'));
const wafer = JSON.parse(blob('cosmic', 'wafer.json'));
const belt = table(blob('cosmic', 'belt.tsv'));
const repoCounts = belt.map(row => BigInt(row[1]));
const repositorySpans = prefix(repoCounts);
assert.equal(repositorySpans.at(-1).end, BigInt(universe.total));
assert.equal(universe.total, cosmicKuiper.total);
assert.equal(cosmicKuiper.levels[0].child, null);

const selected = belt.findIndex(([label]) => label === 'globalgrid2050');
assert(selected >= 0);
const selectedRepository = repositorySpans[selected];
const childPath = universe.levels[0].child.replace('{i2}', String(selected).padStart(2, '0'));
const cosmicCommitCounts = table(blob('cosmic', childPath)).map(row => BigInt(row[1]));
assert.equal(prefix(cosmicCommitCounts).at(-1).end, selectedRepository.count);

const dieCounts = table(blob('cosmic', 'wafer/dies.tsv')).map(row => BigInt(row[1]));
assert.equal(prefix(dieCounts).at(-1).end, BigInt(wafer.total));
assert.equal(wafer.levels[0].law, 'explicit');
const kuiperMeta = JSON.parse(blob('kuiper', 'cosmos/wafer-meta.json'));
const waferRows = table(blob('kuiper', 'cosmos/wafer.tsv'));
const commitCounts = waferRows.map(row => BigInt(row[1]));
const gaps = waferRows.map(row => BigInt(row[4]));
const issued = commitCounts.reduce((a, b) => a + b, 0n);
const unissued = gaps.reduce((a, b) => a + b, 0n);
const chronology = prefix(commitCounts, gaps);
assert.equal(issued, BigInt(kuiperMeta.issued_keys));
assert.equal(unissued, BigInt(kuiperMeta.unissued_keys));
assert.equal(chronology.at(-1).end, BigInt(kuiperMeta.address_space));
assert.equal(chronology.length, kuiperMeta.commits);

const particleSource = blob('particle', 'measurements/exactness.mjs');
assert.equal(read.at(-1).gitBlob, PARTICLE_BLOB);
assert.equal(read.at(-1).sha256, PARTICLE_SHA);
const closure = [19, 53, 54, 55].map(n => particleSource.split('\n')[n - 1]).join('\n');
const limb = runInNewContext(closure + '\n;({mulhi32, top32, C64, CHI, CLO})', {}, {
    timeout: 500, contextCodeGeneration: {strings: false, wasm: false},
});
const MASK64 = (1n << 64n) - 1n;
function phase32(k) {
    if (typeof k !== 'bigint' || k < 0n || k > MASK) throw new RangeError('Address exceeds the uint32 domain');
    return limb.top32(Number(k));
}
function phase64(k) {
    if (typeof k !== 'bigint' || k < 0n || k > MASK64) throw new RangeError('Address exceeds the uint64 domain');
    const kLo = Number(k & MASK);
    const kHi = Number(k >> 32n);
    return (limb.mulhi32(kLo, limb.CLO) + Math.imul(kLo, limb.CHI) + Math.imul(kHi, limb.CLO)) >>> 0;
}
function oracle(k) {
    return Number(((k * limb.C64) & MASK64) >> 32n);
}
function legacyWord(k) {
    return Math.imul(Number(k & MASK), cosmicConstant) >>> 0;
}

const fitting = [
    ['COSMIC selected commit trailing offset', cosmicCommitCounts.reduce((a, b) => a > b ? a : b) - 1n],
    ['COSMIC largest die trailing offset', dieCounts.reduce((a, b) => a > b ? a : b) - 1n],
    ['KUIPER largest commit trailing offset', commitCounts.reduce((a, b) => a > b ? a : b) - 1n],
    ['uint32 last value', MASK],
];
const localChecks = fitting.map(([caseName, n]) => {
    const expected = oracle(n);
    assert.equal(phase32(n), expected);
    assert.equal(phase64(n), expected);
    return {case: caseName, offset: n.toString(), phaseWord: expected};
});

const bounds = [
    ['first address outside uint32', A32], ['COSMIC estate last', BigInt(universe.total) - 1n],
    ['COSMIC wafer last', BigInt(wafer.total) - 1n], ['KUIPER wafer last', chronology.at(-1).end - 1n],
];
const wideDomains = bounds.map(([caseName, key]) => {
    assert.throws(() => phase32(key), /uint32 domain/);
    assert.equal(phase64(key), oracle(key));
    return {case: caseName, key: key.toString(), narrowRefused: true, widePhaseWord: phase64(key)};
});
assert.throws(() => phase32(-1n), /uint32 domain/);
assert.throws(() => phase64(MASK64 + 1n), /uint64 domain/);
assert.equal(phase64(MASK64), oracle(MASK64));
const targetA = 15n;
const targetB = A32 + targetA;
const globalA = selectedRepository.start + targetA;
const globalB = selectedRepository.start + targetB;
assert.deepEqual(locate(repositorySpans, globalA), {row: selected, status: 'issued', offset: '15'});
assert.deepEqual(locate(repositorySpans, globalB), {row: selected, status: 'issued', offset: targetB.toString()});
const seed = BigInt((selected * 2654435761) >>> 0);
assert.equal(legacyWord(seed + targetA), legacyWord(seed + targetB));
const cosmicRadial = [targetA, targetB].map(offset => Math.sqrt((Number(offset) + 0.5) / Number(selectedRepository.count)));
assert.notEqual(cosmicRadial[0], cosmicRadial[1]);

function findChronologyAlias(status) {
    // Sample 64 evenly spaced actual published commit intervals, not 32-bit keys.
    const step = Math.floor(chronology.length / 64);
    for (let sample = 0; sample < 64; sample++) {
        const row = chronology[sample * step];
        for (const point of [row.start, row.start + (row.count - 1n) / 2n, row.end - 1n]) {
            const other = point + A32;
            const a = locate(chronology, point);
            const b = locate(chronology, other);
            if (a.status !== 'issued' || b.status !== status) continue;
            assert.equal(legacyWord(point), legacyWord(other));
            assert.notEqual(phase64(point), phase64(other));
            assert.equal(phase64(point), oracle(point));
            assert.equal(phase64(other), oracle(other));
            if (status === 'issued') assert.notEqual(a.row, b.row);
            return {addresses: [point.toString(), other.toString()], resolution: [a, b],
                sharedLegacyPhaseWord: legacyWord(point), candidateWidePhaseWords: [phase64(point), phase64(other)]};
        }
    }
    throw new Error('Expected a witness in the bounded chronological sample');
}
const kuiperAliases = {
    separateCommitAddresses: findChronologyAlias('issued'),
    issuedAndSilence: findChronologyAlias('unissued'),
};
const lawComparison = [0n, 1n, 2n, 3n, 17n, 65_535n].map(k => ({
    offset: k.toString(), existingLowWord: legacyWord(k), proposedHighWord: phase32(k),
}));
assert(lawComparison.some(x => x.existingLowWord !== x.proposedHighWord));

console.log(JSON.stringify({
    schema: 'seed.phase-transfer.v1',
    status: 'arithmetical_proof_and_address_width_findings',
    pins: PINS,
    sources: read,
    particleStars: {tablet: 6082, lines: [393288, 393317, 393318, 393319]},
    domains: {
        cosmic: {
            estate: addressWidth(BigInt(universe.total)),
            directKuiperView: addressWidth(BigInt(cosmicKuiper.total)),
            allRepositoryRows: widths(repoCounts),
            largestDirectLeaf: {label: 'globalgrid2050', ...addressWidth(selectedRepository.count)},
            selectedRepositoryCommitRows: widths(cosmicCommitCounts),
            wafer: addressWidth(BigInt(wafer.total)), allExplicitDieRows: widths(dieCounts),
        },
        kuiper: {
            chronologicalWafer: addressWidth(chronology.at(-1).end),
            issuedKeys: issued.toString(), deliberateUnissuedKeys: unissued.toString(),
            allCommitRows: widths(commitCounts),
        },
    },
    proof: {
        knownLocalAddresses: localChecks, fullWidthRefusalsAndOracle: wideDomains,
        cosmicSameLegacyPhaseDifferentAddress: {
            bucket: 'globalgrid2050', globalAddresses: [globalA.toString(), globalB.toString()],
            localOffsets: [targetA.toString(), targetB.toString()],
            sharedLegacyPhaseWord: legacyWord(seed + targetA), normalizedRadii: cosmicRadial,
        },
        kuiperActualChronologyAlias: kuiperAliases,
        phaseLawDifferenceWithinUint32: lawComparison,
        uint64UpperBoundaryMatched: true,
    },
    resources: {
        inputBlobs: read.length, gitBlobBytes: read.reduce((n, row) => n + row.bytes, 0),
        particleSourceEvaluatedBytes: Buffer.byteLength(closure),
        chronologicalIntervalsAvailableToWitnessSearch: 64, inferenceCalls: 0, gpuUsed: false,
    },
    bounds: 'Pinned CPU arithmetic and index witness only. Candidate phase mapping differs from legacy rendering. Existing address allocation, GPU rendering and inverse hit tests are outside scope.',
}, null, 2));
