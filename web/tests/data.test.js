import { describe, it, expect } from 'vitest';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { createSource, validatePlan } from '../src/data.js';

const dir = fileURLToPath(new URL('../public/data/', import.meta.url));

// fetch stand-in that serves the real files in public/data
const fileFetch = async (url) => {
  const name = url.replace(/^data\//, '');
  try {
    const text = await readFile(dir + name, 'utf8');
    return { ok: true, status: 200, json: async () => JSON.parse(text) };
  } catch {
    return { ok: false, status: 404, json: async () => ({}) };
  }
};

describe('real scenario files', () => {
  it('every scenario loads, validates and matches the field shapes', async () => {
    const src = createSource({ base: 'data/', fetchImpl: fileFetch });
    const index = await src.index();
    const fields = await src.fields();
    const ids = fields.features.map((f) => f.properties.field_id).sort();
    expect(ids).toHaveLength(24);
    expect(index.scenarios.length).toBeGreaterThan(1);
    expect(index.scenarios.filter((s) => s.level_c === null)).toHaveLength(1);
    for (const s of index.scenarios) {
      const before = await src.plan(s.before);
      const after = await src.plan(s.after);
      expect(before.fields.map((f) => f.field_id).sort()).toEqual(ids);
      expect(after.fields.map((f) => f.field_id).sort()).toEqual(ids);
      expect(before.windows).toEqual([[0, 750]]);
      expect(after.reason).toBe('power_cut');
      expect(after.windows).toEqual([[0, 300], [390, 750]]);
    }
  });
});

describe('failures are reported, never filled in', () => {
  it('a missing file throws a readable error', async () => {
    const src = createSource({ base: 'data/', fetchImpl: fileFetch });
    await expect(src.plan('nope.json')).rejects.toThrow(/Could not load data\/nope\.json: HTTP 404/);
  });
  it('a network failure throws a readable error', async () => {
    const src = createSource({ base: 'data/', fetchImpl: async () => { throw new TypeError('Failed to fetch'); } });
    await expect(src.index()).rejects.toThrow(/Could not load data\/index\.json: Failed to fetch/);
  });
  it('a plan with a bad mode or wrong hour count is rejected', () => {
    const ok = { mode: 'replay', night: '2023-01-15', windows: [[0, 750]], totals: { saved_inr: 0, coldest_first_inr: 0, first_come_inr: 0 },
      fields: [{ field_id: 'F01', status: 'SAFE', temps_c: Array(13).fill(1) }] };
    expect(() => validatePlan(ok, 'x')).not.toThrow();
    expect(() => validatePlan({ ...ok, mode: 'demo' }, 'x')).toThrow(/mode/);
    expect(() => validatePlan({ ...ok, fields: [{ ...ok.fields[0], temps_c: [1] }] }, 'x')).toThrow(/13/);
    expect(() => validatePlan({ ...ok, fields: [{ ...ok.fields[0], status: 'MAYBE' }] }, 'x')).toThrow(/status/);
    expect(() => validatePlan({ ...ok, totals: {} }, 'x')).toThrow(/totals/);
  });
});
