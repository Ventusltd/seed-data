import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const RESISTANCE_OHM_PER_KM = 0.2;
const REACTANCE_OHM_PER_KM = 0.1;
const POWER_FACTOR = 0.8;
const REACTIVE_FACTOR = Math.sqrt(1 - POWER_FACTOR * POWER_FACTOR);

function checkObject(value, fields) {
  if (typeof value !== 'object' || value === null || Array.isArray(value)
      || Reflect.ownKeys(value).some(key => !fields.includes(key))) {
    throw new TypeError('Unexpected input fields or shape.');
  }
}

function numberInRange(value, lower, upper, field) {
  if (!Number.isFinite(value) || value < lower || value > upper) {
    throw new RangeError(field + ' must be a finite number in [' + lower + ', ' + upper + '].');
  }
}

function checkCase(value) {
  checkObject(value, ['currentA', 'lengthM']);
  if (!Object.hasOwn(value, 'currentA')) {
    throw new TypeError('Each case requires currentA.');
  }
  numberInRange(value.currentA, 1, 1000, 'Current');
  if (!Object.hasOwn(value, 'lengthM')) {
    return { currentA: value.currentA };
  }
  numberInRange(value.lengthM, 1000, 10000, 'Installed length');
  return { currentA: value.currentA, lengthM: value.lengthM };
}

function model({ currentA, lengthM }) {
  if (lengthM === undefined) {
    return undefined;
  }
  const kilometres = lengthM / 1000;
  return {
    voltage: 2 * currentA * kilometres
      * (RESISTANCE_OHM_PER_KM * POWER_FACTOR + REACTANCE_OHM_PER_KM * REACTIVE_FACTOR),
    loss: 2 * currentA * currentA * RESISTANCE_OHM_PER_KM * kilometres,
  };
}

function format(value, unit) {
  return value === undefined ? 'unknown' : Number(value.toFixed(6)) + ' ' + unit;
}

function amount(result) {
  return result ? format(result.voltage, 'V') + ' and ' + format(result.loss, 'W') : 'unavailable';
}

export function explain(input) {
  checkObject(input, ['before', 'after']);
  if (!Object.hasOwn(input, 'before') || !Object.hasOwn(input, 'after')) {
    throw new TypeError('Input requires before and after cases.');
  }
  const before = checkCase(input.before);
  const after = checkCase(input.after);
  const lengthChanged = before.lengthM !== after.lengthM;
  const currentChanged = before.currentA !== after.currentA;
  const changes = [];
  if (lengthChanged) {
    changes.push('Installed length ' + format(before.lengthM, 'm') + ' to ' + format(after.lengthM, 'm'));
  }
  if (currentChanged) {
    const label = lengthChanged ? 'current' : 'Current';
    changes.push(label + ' ' + format(before.currentA, 'A') + ' to ' + format(after.currentA, 'A'));
  }
  const inputs = 'Inputs: ' + (changes.length ? changes.join('; ') + '.' : 'No changes.');
  const original = model(before);
  const changed = model(after);
  if (!original || !changed) {
    const subject = !original && !changed ? 'Both cases need' : (!original
      ? 'The before case needs' : 'The after case needs');
    return [
      inputs,
      'Result: Before: ' + amount(original) + '. After: ' + amount(changed) + '.',
      'Evidence: ' + subject + ' a declared installed length. The change cannot be explained.',
    ].join('\n');
  }

  const result = 'Result: Voltage drop ' + format(original.voltage, 'V') + ' to '
    + format(changed.voltage, 'V') + '; loss ' + format(original.loss, 'W') + ' to '
    + format(changed.loss, 'W') + '.';
  let evidence;
  if (lengthChanged && currentChanged) {
    const lengthOnly = model({ ...before, lengthM: after.lengthM });
    const currentOnly = model({ ...before, currentA: after.currentA });
    evidence = 'With the before case as the baseline, length alone produced ' + amount(lengthOnly)
      + '; current alone produced ' + amount(currentOnly)
      + '. These replays do not establish a unique split of the joint change.';
  } else if (lengthChanged || currentChanged) {
    const changedInput = lengthChanged ? 'installed length' : 'current';
    evidence = 'Changing only ' + changedInput + ' in the model reproduced the result.';
  } else {
    evidence = 'The model returned the same result. There is no change to explain.';
  }
  return [inputs, result, 'Evidence: ' + evidence].join('\n');
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    if (process.argv.length !== 3) {
      throw new TypeError('Provide one JSON input file.');
    }
    const input = JSON.parse(readFileSync(process.argv[2], 'utf8').replace(/^\uFEFF/, ''));
    console.log(explain(input));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
