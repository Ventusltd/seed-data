const trenchlessClasses = new Set(["motorway", "trunk_road", "railway", "navigable_river", "canal",
    "protected_habitat", "open_water"]);
const openCutClasses = new Set(["minor_road", "watercourse"]);

function requireRecord(value, name) {
    if (value === null || typeof value !== "object" || Array.isArray(value)) {
        throw new TypeError(name + " must be an object");
    }
}

function positive(value, name) {
    if (!Number.isFinite(value) || value <= 0) throw new RangeError(name + " must be finite and positive");
}

function nonnegative(value, name) {
    if (!Number.isFinite(value) || value < 0) throw new RangeError(name + " must be finite and nonnegative");
}

function finiteOutput(value, name) {
    if (!Number.isFinite(value)) throw new RangeError("Nonfinite " + name);
    return value;
}

function addCount(value, count) {
    const total = value + count;
    if (!Number.isSafeInteger(total)) throw new RangeError("crossing count exceeds the exact integer range");
    return total;
}

function crossingsReport(crossings) {
    if (!Array.isArray(crossings)) throw new TypeError("crossings must be an array");
    let blocked = false;
    const result = {count: 0, trenchless: 0, openCut: 0, declaredLengthM: 0, undeclaredCount: 0};
    for (const section of crossings) {
        requireRecord(section, "crossing");
        const {type, widthM, setbackM, depthM} = section;
        const count = Object.hasOwn(section, "count") ? section.count : 1;
        if (!Number.isSafeInteger(count) || count <= 0) throw new RangeError("crossing count must be a positive integer");
        const trenchless = trenchlessClasses.has(type);
        if (!trenchless && !openCutClasses.has(type)) throw new RangeError("unknown crossing type");
        result.count = addCount(result.count, count);
        if (trenchless) result.trenchless = addCount(result.trenchless, count);
        else result.openCut = addCount(result.openCut, count);
        blocked ||= type === "open_water";

        const hasWidth = Object.hasOwn(section, "widthM");
        const hasSetback = Object.hasOwn(section, "setbackM");
        const hasDepth = Object.hasOwn(section, "depthM");
        if (hasWidth !== hasSetback || (hasDepth && !hasWidth)) {
            throw new RangeError("width and setback must be supplied as a pair before using depth");
        }
        if (!hasWidth) {
            result.undeclaredCount = addCount(result.undeclaredCount, count);
            continue;
        }
        positive(widthM, "width");
        positive(setbackM, "setback");
        if (hasDepth) nonnegative(depthM, "depth");
        const span = widthM + 2 * setbackM;
        const length = depthM > 0 ? 2 * Math.hypot(span / 2, depthM) : span;
        result.declaredLengthM = finiteOutput(result.declaredLengthM + count * length, "crossing length");
    }
    return {result, blocked};
}

function electricalModel(electrical) {
    requireRecord(electrical, "electrical");
    const {currentA, nominalVolts, resistanceOhmPerKm, reactanceOhmPerKm, powerFactor, phases} = electrical;
    positive(currentA, "current");
    positive(nominalVolts, "nominal voltage");
    positive(resistanceOhmPerKm, "resistance");
    nonnegative(reactanceOhmPerKm, "reactance");
    positive(powerFactor, "power factor");
    if (powerFactor > 1) throw new RangeError("power factor exceeds one");
    if (phases !== "three" && phases !== "single") throw new RangeError("unknown phase configuration");
    const dropScale = phases === "three" ? Math.sqrt(3) : 2;
    const lossScale = phases === "three" ? 3 : 2;
    const effectiveImpedance = resistanceOhmPerKm * powerFactor
        + reactanceOhmPerKm * Math.sqrt(1 - powerFactor ** 2);
    return lengthM => {
        const km = lengthM / 1000;
        const dropV = finiteOutput(dropScale * currentA * km * effectiveImpedance, "voltage drop");
        const dropPct = finiteOutput(100 * dropV / nominalVolts, "percentage drop");
        const lossW = finiteOutput(lossScale * currentA ** 2 * resistanceOhmPerKm * km, "loss");
        return {status: "computed", lengthM, dropV, dropPct, lossW};
    };
}

export function screen(input) {
    requireRecord(input, "input");
    const calculate = electricalModel(input.electrical);
    if (!Array.isArray(input.options) || !input.options.length) throw new RangeError("at least one route required");
    const ids = new Set();
    let minimum = Infinity;
    let lowestLossIds = [];
    const options = input.options.map(option => {
        requireRecord(option, "option");
        const {id, straightLineKm} = option;
        if (typeof id !== "string" || !id.trim() || ids.has(id)) throw new RangeError("route ID invalid or duplicated");
        ids.add(id);
        positive(straightLineKm, "straight-line length");
        const {result: crossings, blocked} = crossingsReport(option.crossings);
        const corridor = blocked ? {status: "blocked", km: null}
            : straightLineKm < 1 ? {status: "below_minimum", km: null}
                : {status: "indicative", km: finiteOutput(straightLineKm * 1.245, "corridor length")};
        const straightMetres = finiteOutput(straightLineKm * 1000, "straight-line metres");
        let electrical = {status: "needs_installed_length"};
        if (Object.hasOwn(option, "installedLengthM")) {
            positive(option.installedLengthM, "installed length");
            if (option.installedLengthM < straightMetres) {
                throw new RangeError("installed length is shorter than the straight-line distance");
            }
            electrical = calculate(option.installedLengthM);
        }
        if (electrical.status === "computed") {
            if (electrical.lossW < minimum) {
                minimum = electrical.lossW;
                lowestLossIds = [id];
            } else if (electrical.lossW === minimum) lowestLossIds.push(id);
        }
        return {id, corridor, crossings, electrical};
    });
    return {options, lowestLossIds: lowestLossIds.sort()};
}
