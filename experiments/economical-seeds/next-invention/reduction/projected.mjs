/** Numeric projection of the pinned component contracts consumed by route-screen. */
import { loadInstruments, screen } from '../cable-screen/route-screen.mjs';

export function project(runtime) {
  // The outer screen owns input validation, declared-length gating and ranking.
  // These providers only implement fields consumed by that screen.
  const classes = runtime.obstacles.OBSTACLES;

  function crossingSchedule({ crossings }) {
    let crossingCount = 0, trenchlessCount = 0, openCutCount = 0, addedLengthM = 0;
    let corridorApplicable = true;
    const items = [];
    for (const crossing of crossings) {
      const type = classes[crossing.type];
      const count = crossing.count ?? 1;
      const span = crossing.widthM === undefined ? 0 : crossing.widthM + 2 * crossing.setbackM;
      const depth = crossing.depthM ?? 0;
      const length = (depth > 0 ? Math.hypot(span / 2, depth) * 2 : span) * count;
      crossingCount += count;
      if (type.trenchless) trenchlessCount += count;
      else openCutCount += count;
      if (type.blocksCorridor) corridorApplicable = false;
      addedLengthM += length;
      items.push({ count, lengthDeclared: length > 0 });
    }
    return { crossingCount, trenchlessCount, openCutCount, addedLengthM, corridorApplicable, items };
  }

  function voltageDropVolts({ currentA, lengthM, resistanceOhmPerKm, reactanceOhmPerKm,
    powerFactor, phases }) {
    const effective = resistanceOhmPerKm * powerFactor
      + reactanceOhmPerKm * Math.sqrt(1 - powerFactor * powerFactor);
    return { value: runtime.voltage.PHASE_FACTOR[phases] * currentA * (lengthM / 1000) * effective };
  }

  function dropPercent({ dropVolts, nominalVolts }) {
    if (!Number.isFinite(dropVolts) || dropVolts <= 0) throw new RangeError('Drop must be finite and positive');
    return { value: (dropVolts / nominalVolts) * 100 };
  }

  function lossesWatts({ currentA, lengthM, resistanceOhmPerKm, phases }) {
    const conductors = phases === 'three' ? 3 : 2;
    return { value: conductors * currentA * currentA * resistanceOhmPerKm * (lengthM / 1000) };
  }

  return {
    obstacles: { OBSTACLES: classes, crossingSchedule },
    corridor: runtime.corridor,
    voltage: { voltageDropVolts, dropPercent, lossesWatts },
  };
}

export async function prepareProjectedScreen(checkout) {
  const runtime = project(await loadInstruments(checkout));
  return request => screen(request, runtime);
}
