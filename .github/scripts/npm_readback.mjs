// Read a just-published npm version back from the registry and compare its tarball
// integrity with the packed artifact. The registry can answer 404 for minutes after a
// successful publish, so this waits with backoff before it fails, and its failure says
// that the publish already happened and must not be repeated.
import { readFileSync } from 'node:fs';

const env = process.env;
const packJson = env.PACK_JSON || env.RUNNER_TEMP + '/flow-pack.json';
const registry = (env.NPM_REGISTRY || 'https://registry.npmjs.org').replace(/\/+$/, '');
const windowMs = Number(env.READBACK_WINDOW_MS || 20 * 60 * 1000);
const maxDelayMs = Number(env.READBACK_MAX_DELAY_MS || 60 * 1000);
let delayMs = Number(env.READBACK_FIRST_DELAY_MS || 5000);

const local = JSON.parse(readFileSync(packJson, 'utf8'))[0];
const id = local.name + '@' + local.version;
const deadline = Date.now() + windowMs;

async function getJson(url) {
  const remaining = Math.max(1, deadline - Date.now());
  const response = await fetch(url, { signal: AbortSignal.timeout(Math.min(10000, remaining)) });
  if (!response.ok) return { status: 'registry HTTP ' + response.status };
  return { doc: await response.json() };
}

// The version document first; the package document as a second view, since the two
// can become visible at different times.
async function lookup() {
  const direct = await getJson(registry + '/' + local.name + '/' + local.version);
  if (direct.doc) return direct;
  const pkg = await getJson(registry + '/' + local.name);
  const doc = pkg.doc?.versions?.[local.version];
  return doc ? { doc } : { status: direct.status };
}

let last = 'version not yet visible';
while (Date.now() < deadline) {
  let found;
  try {
    found = await lookup();
  } catch (error) {
    found = { status: error.message };
  }
  if (found.doc) {
    const remote = found.doc;
    if (remote.name !== local.name || remote.version !== local.version || remote.dist?.integrity !== local.integrity) {
      console.error('REGISTRY_MISMATCH: ' + id + ' on the registry differs from the checked artifact '
        + '(name, version or tarball integrity). Inspect it before anything else.');
      process.exit(1);
    }
    console.log('REGISTRY_VERIFIED: ' + id + '; tarball integrity matches.');
    process.exit(0);
  }
  last = found.status;
  const remaining = deadline - Date.now();
  if (remaining > 0) await new Promise(resolve => setTimeout(resolve, Math.min(delayMs, remaining)));
  delayMs = Math.min(delayMs * 2, maxDelayMs);
}
console.error('PUBLISHED_NOT_YET_READABLE: the publish step for ' + id + ' succeeded, but the registry '
  + 'did not serve it within ' + Math.round(windowMs / 60000) + ' minutes (last: ' + last + '). '
  + 'Do not publish again: npm never accepts the same version twice. Inspect it with '
  + '`npm view ' + id + ' dist.integrity`; running this workflow again from the same tag '
  + 'skips the publish and repeats only this readback.');
process.exit(1);
