// The only module that loads data. Today it reads static files from public/data.
// To switch to the live API, replace the URLs here (GET /villages/{id}/plan, section 5)
// and keep the same return shapes.

const STATUSES = new Set(['SAFE', 'SCHEDULED', 'COVER', 'DONE']);
const TOTALS = ['saved_inr', 'coldest_first_inr', 'first_come_inr'];
const HOURS = 13; // config/assumptions.yaml forecast.hours

function fail(name, msg) {
  throw new Error(`Bad data in ${name}: ${msg}`);
}

export function validatePlan(p, name) {
  if (!p || typeof p !== 'object') fail(name, 'not an object');
  if (p.mode !== 'live' && p.mode !== 'replay') fail(name, `mode must be live or replay, got ${p.mode}`);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(p.night || '')) fail(name, 'night must be YYYY-MM-DD');
  if (!Array.isArray(p.windows)) fail(name, 'windows missing');
  if (!Array.isArray(p.fields)) fail(name, 'fields missing');
  for (const f of p.fields) {
    if (!STATUSES.has(f.status)) fail(name, `${f.field_id} has unknown status ${f.status}`);
    if (!Array.isArray(f.temps_c) || f.temps_c.length !== HOURS) fail(name, `${f.field_id} needs ${HOURS} hourly temps`);
  }
  if (!p.totals || TOTALS.some((k) => typeof p.totals[k] !== 'number')) fail(name, 'totals incomplete');
  return p;
}

function validateLines(x, name) {
  if (!x?.before || !x?.after) fail(name, 'needs before and after');
  return x;
}

function validateIndex(x, name) {
  if (!x || !Array.isArray(x.scenarios) || x.scenarios.length === 0) fail(name, 'no scenarios');
  for (const s of x.scenarios) {
    if (typeof s.before !== 'string' || typeof s.after !== 'string') fail(name, `scenario ${s.label} lacks before/after`);
  }
  return x;
}

function validateFields(x, name) {
  if (!x || x.type !== 'FeatureCollection' || !Array.isArray(x.features)) fail(name, 'not a FeatureCollection');
  for (const f of x.features) if (!f.properties || !f.properties.field_id) fail(name, 'feature without field_id');
  return x;
}

export function createSource({ base = 'data/', fetchImpl = (...a) => fetch(...a) } = {}) {
  const cache = new Map();

  async function getJson(file, check) {
    const url = base + file;
    if (!cache.has(url)) {
      const p = (async () => {
        let res;
        try {
          res = await fetchImpl(url);
        } catch (e) {
          throw new Error(`Could not load ${url}: ${e.message}`);
        }
        if (!res.ok) throw new Error(`Could not load ${url}: HTTP ${res.status}`);
        return check(await res.json(), url);
      })();
      cache.set(url, p);
      p.catch(() => cache.delete(url)); // a failed load can be retried
    }
    return cache.get(url);
  }

  return {
    index: () => getJson('index.json', validateIndex),
    fields: () => getJson('fields.geojson', validateFields),
    plan: (file) => getJson(file, validatePlan),
    lines: () => getJson('farmer_lines.json', validateLines), // the practice night's Hindi, before and after the cut
  };
}

// Who answered, for the screen: only an amazonaws.com address may be called AWS.
export const servedBy = (apiUrl) => (/\.amazonaws\.com/.test(apiUrl || '') ? 'on AWS' : 'by a local test API');

// The live API on AWS, used for the power cut. null when the build has no VITE_API_URL.
// Each call replans a new private copy of the scenario, so one visitor's cut never affects another's.
// When the whole village opens the page at once some requests are turned away, so those are tried again
// after a short random wait. Repeating a power cut is safe: the backend saves the same cut only once.
const TRIES = 3;
const BUSY = new Set([429, 500, 502, 503, 504]);
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export function createLive({ apiUrl, fetchImpl = (...a) => fetch(...a), timeoutMs = 20000, wait = pause } = {}) {
  if (!apiUrl) return null;
  const base = apiUrl.replace(/\/+$/, '');
  const hex = () => Array.from(crypto.getRandomValues(new Uint8Array(4)), (b) => b.toString(16).padStart(2, '0')).join('');

  async function once(url, init) {
    const res = await fetchImpl(url, { ...init, signal: AbortSignal.timeout(timeoutMs) });
    if (!res.ok) throw Object.assign(new Error(`Live service: HTTP ${res.status}`), { status: res.status });
    return res.json();
  }

  async function call(url, init = {}) {
    for (let left = TRIES - 1; ; left -= 1) {
      try {
        return await once(url, init);
      } catch (e) {
        // TypeError is fetch's word for no usable answer; a throttled reply without CORS headers looks like that too
        if (left === 0 || !(BUSY.has(e.status) || e instanceof TypeError)) throw e;
        await wait((0.5 + Math.random() / 2) * 400 * (TRIES - left)); // 200 to 400 ms, then 400 to 800 ms
      }
    }
  }

  const copyOf = (village) => `${village}-x${hex()}`;

  // Sends a power cut to one village (normally a private copy) and returns the answer.
  const cut = (village, { night, start, end }) =>
    call(`${base}/villages/${village}/events?night=${night}`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ type: 'power_cut', start_min: start, end_min: end }),
    });

  const field = (village, fieldId) => call(`${base}/villages/${village}/fields/${fieldId}`);

  const plan = async (village) => validatePlan(await call(`${base}/villages/${village}/plan`), village);

  async function powerCut(village, times) {
    const copy = copyOf(village);
    return validatePlan((await cut(copy, times)).plan, copy);
  }

  return { powerCut, copyOf, cut, field, plan };
}
