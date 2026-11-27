import assert from "node:assert/strict";
import test from "node:test";
import { screen } from "./baseline.mjs";

function input(options, electrical = {}) {
    return {
        electrical: {currentA: 10, nominalVolts: 400, resistanceOhmPerKm: 0.5,
            reactanceOhmPerKm: 0.25, powerFactor: 0.6, phases: "single", ...electrical},
        options
    };
}

function option(id = "A", extra = {}) {
    return {id, straightLineKm: 2, crossings: [], ...extra};
}

test("uses the installed length for independent AC calculations", () => {
    const result = screen(input([option("A", {installedLengthM: 2000})]));
    assert.deepEqual(result.options[0].electrical, {
        status: "computed", lengthM: 2000, dropV: 20, dropPct: 5, lossW: 200
    });
    assert.deepEqual(result.lowestLossIds, ["A"]);
});

test("three-phase uses its own drop and loss factors", () => {
    const result = screen(input([option("B", {straightLineKm: 1, installedLengthM: 1000})], {
        phases: "three", currentA: 100, powerFactor: 1
    })).options[0].electrical;
    assert.ok(Math.abs(result.dropV - 86.60254037844386) < 1e-12);
    assert.equal(result.lossW, 15000);
});

test("corridor blocking, threshold and missing length stay distinct", () => {
    const result = screen(input([
        option("sea", {straightLineKm: 0.9, crossings: [{type: "open_water"}]}),
        option("short", {straightLineKm: 0.99}),
        option("boundary", {straightLineKm: 1})
    ]));
    assert.deepEqual(result.options.map(x => x.corridor), [
        {status: "blocked", km: null}, {status: "below_minimum", km: null},
        {status: "indicative", km: 1.245}
    ]);
    assert.ok(result.options.every(x => x.electrical.status === "needs_installed_length"));
    assert.deepEqual(result.lowestLossIds, []);
});

test("counts occurrences and measured crossing lengths using the requested profile", () => {
    const result = screen(input([option("A", {crossings: [
        {type: "railway", widthM: 6, setbackM: 1, depthM: 3, count: 2},
        {type: "minor_road", widthM: 5, setbackM: 1},
        {type: "watercourse", count: 3}
    ]})])).options[0];
    assert.deepEqual(result.crossings, {
        count: 6, trenchless: 2, openCut: 4, declaredLengthM: 27, undeclaredCount: 3
    });
    assert.deepEqual(result.corridor, {status: "indicative", km: 2.49});
});

test("calculates with an explicit installed length if water blocks the corridor method", () => {
    const result = screen(input([option("sea", {
        crossings: [{type: "open_water"}], installedLengthM: 2000
    })])).options[0];
    assert.equal(result.corridor.status, "blocked");
    assert.equal(result.electrical.lossW, 200);
});

test("retains all tied minimal losses, independently of route order", () => {
    const result = screen(input([
        option("z", {straightLineKm: 0.049, installedLengthM: 51}), option("b", {straightLineKm: 0.049, installedLengthM: 50}),
        option("A", {straightLineKm: 0.049, installedLengthM: 50}), option("undefined")
    ]));
    assert.deepEqual(result.lowestLossIds, ["A", "b"]);
});

test("rejects invalid configuration, missing widths or overflow", () => {
    for (const malformed of [
        input([]), input([option(), option()]), input([option(" ")]),
        input([option("bad", {straightLineKm: Infinity})]),
        input([option("bad", {installedLengthM: null})]),
        input([option("bad", {crossings: [{type: "x"}]})]),
        input([option("bad", {crossings: [{type: "canal", count: 1.5}]})]),
        input([option("bad", {crossings: [{type: "canal", count: 0}]})]),
        input([option("bad", {crossings: [{type: "canal", widthM: 2}]})]),
        input([option("bad", {crossings: [{type: "canal", depthM: 0}]})]),
        input([option("bad", {crossings: [{type: "canal", widthM: 2, setbackM: 0}]})]),
        input([option("bad", {crossings: [{type: "canal", widthM: 2, setbackM: 3, depthM: -1}]})]),
        input([option()], {powerFactor: 1.1}),
        input([option()], {reactanceOhmPerKm: -0.1}),
        input([option()], {phases: "five"}),
        input([option("bad", {installedLengthM: 1999})]),
        input([option("bad", {straightLineKm: 1e308})]),
        input([option("bad", {crossings: [
            {type: "minor_road", count: Number.MAX_SAFE_INTEGER}, {type: "railway", count: 1}
        ]})]),
        input([option("bad", {installedLengthM: 2000})], {currentA: 1e200})
    ]) assert.throws(() => screen(malformed));
});
