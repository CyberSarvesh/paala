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
  };
}
