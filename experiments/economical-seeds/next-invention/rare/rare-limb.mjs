import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { runInNewContext } from "node:vm";

const revision = "34153fcbd5e91e4aead765fba9e9d0cac1ebf5ec";
const sourcePath = "measurements/exactness.mjs";
const sourceBlob = "3de6ed7d81591ffa737656e229858acb278dae4f";
const expectedSha256 = "867bb83466a9dbc35e86952b496b8f498fc0cc289f9d81cd1dcebdc21552db26";
const witnessLines = [[19, 393288], [53, 393317], [54, 393318], [55, 393319]];
const identity = (algorithm, bytes) => createHash(algorithm).update(bytes).digest("hex");

function extract(checkout) {
    const input = execFileSync("git", ["-C", checkout, "show", revision + ":" + sourcePath]);
    assert.equal(identity("sha256", input), expectedSha256);
    const blobBytes = Buffer.concat([Buffer.from("blob " + input.length + "\0"), input]);
    assert.equal(identity("sha1", blobBytes), sourceBlob);
    const lines = input.toString("utf8").split("\n");
    const closure = witnessLines.map(([line]) => lines[line - 1]).join("\n");
    const selected = runInNewContext(closure + "\n;({mulhi32, top32, C64, CHI, CLO})", {}, {
        timeout: 500, contextCodeGeneration: {strings: false, wasm: false}
    });
    return {selected, inputBytes: input.length, evaluatedBytes: Buffer.byteLength(closure)};
}

function requireUint32(value) {
    if (!Number.isInteger(value) || value < 0 || value > 0xffffffff) {
        throw new RangeError("Expected an unsigned 32-bit integer");
    }
}

function checkedTop(seed, slot) {
    requireUint32(slot);
    return seed.top32(slot);
}

const [, , checkout, slotArgument, ...rest] = process.argv;
if (!checkout || rest.length || (slotArgument !== undefined && !/^\d+$/.test(slotArgument))) {
    throw new Error("Usage: node rare-limb.mjs <particle-repository-checkout> [unsigned-slot]");
}
const suppliedSlot = slotArgument === undefined ? null : Number(slotArgument);
if (suppliedSlot !== null) requireUint32(suppliedSlot);
const {selected, inputBytes, evaluatedBytes} = extract(checkout);
if (suppliedSlot !== null) {
    console.log(JSON.stringify({revision, sourceBlob, inputBytes, evaluatedBytes, slot: suppliedSlot,
        highWord: checkedTop(selected, suppliedSlot)}, null, 2));
} else {
    const vectors = [
        0, 1, 2, 0x7fff, 0x8000, 0xfffe, 0xffff, 0x10000, 0x10001, 0x1ffff,
        0xffffff, 0x1000000, 0x1000001, 0x7fffffff, 0x80000000, 0x80000001, 0xfffffffe, 0xffffffff
    ];
    let genericProducts = 0;
    for (const a of vectors) {
        for (const b of vectors) {
            assert.equal(selected.mulhi32(a, b), Number((BigInt(a) * BigInt(b)) >> 32n));
            genericProducts += 1;
        }
    }
    const reference = slot => Number(((BigInt(slot) * selected.C64) & ((1n << 64n) - 1n)) >> 32n);
    for (const slot of vectors) assert.equal(checkedTop(selected, slot), reference(slot));
    for (const value of [-1, 2 ** 32, 0.5, NaN, Infinity]) assert.throws(() => checkedTop(selected, value));
    const changedCarry = slot => ((Math.imul(slot, selected.CHI | 0) >>> 0)
        + selected.mulhi32(slot, (selected.CLO + 1) >>> 0)) >>> 0;
    assert.notEqual(changedCarry(0xffffffff), reference(0xffffffff));
    assert.equal(Math.fround(0x1000000), Math.fround(0x1000001));
    assert.notEqual(checkedTop(selected, 0x1000000), checkedTop(selected, 0x1000001));
    console.log(JSON.stringify({
        schema: "seed.rare.unsigned-high-word.v1",
        result: "passed",
        source: {
            repository: "Ventusltd/particle-physics-drawing-engine", revision, path: sourcePath,
            gitBlob: sourceBlob, sha256: expectedSha256, tablet: 6082,
            lineWitnesses: Object.fromEntries(witnessLines),
            exactIndexedPlacementAtSourceRevision: false,
            sameBlobIndexedCommit: "027cc70c37955470fd72e9494595c89083a6f1f3"
        },
        checked: {genericProducts, phaseSlots: vectors.length, refusedInputs: 5,
            alteredConstantDetected: true, float32IntegerAliasControl: true},
        boundary: {
            slotA: 0x1000000, slotB: 0x1000001, phaseA: checkedTop(selected, 0x1000000),
            phaseB: checkedTop(selected, 0x1000001), maximumSlotPhase: checkedTop(selected, 0xffffffff)
        },
        resources: {pinnedSourceBlobBytes: inputBytes, evaluatedSourceBytes: evaluatedBytes,
            modelCalls: 0, gpuUsed: false},
        scope: "Known-answer boundary vectors in Node. A prior receipt covers a large deterministic sample. No browser, shader, cross-platform or performance replay."
    }, null, 2));
}
