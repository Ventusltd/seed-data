import { readFileSync } from 'node:fs';
import { REVISION, SOURCES } from '../cable-screen/route-screen.mjs';
import { prepareProjectedScreen } from './projected.mjs';

const [input, checkout, ...extra] = process.argv.slice(2);
if (!input || !checkout || extra.length) {
  console.error('Usage: node invoke.mjs <declared-input.json> <engine-git-checkout>');
  process.exitCode = 2;
} else {
  try {
    const request = JSON.parse(readFileSync(input, 'utf8'));
    const screen = await prepareProjectedScreen(checkout);
    console.log(JSON.stringify({ ...screen(request),
      provenance: { provider: 'projected_numeric_contract', revision: REVISION, sources: SOURCES },
    }, null, 2));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
