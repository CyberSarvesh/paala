import { describe, it, expect } from 'vitest';
import { baseStyle, fieldFeatures } from '../src/basemap.js';
import { createLive } from '../src/data.js';

const square = { type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] };
const fields = { type: 'FeatureCollection', features: ['F01', 'F02'].map((id) => ({ type: 'Feature', geometry: square, properties: { field_id: id } })) };

describe('satellite basemap', () => {
  it('uses Amazon Location when the build has a map key', () => {
    expect(baseStyle('v1.public.abc')).toBe('https://maps.geo.ap-south-1.amazonaws.com/v2/styles/Satellite/descriptor?key=v1.public.abc');
  });

  it('falls back to credited Esri imagery without a key', () => {
    const style = baseStyle('');
    const [photo] = Object.values(style.sources);
    expect(photo.tiles[0]).toContain('World_Imagery');
    expect(photo.attribution).toContain('Esri');
  });

  it('marks each plot with what to do, the one being watered and the one picked', () => {
    const plan = { fields: [{ field_id: 'F01', status: 'SCHEDULED' }, { field_id: 'F02', status: 'COVER' }] };
    const got = fieldFeatures(fields, plan, { watering: 'F01', mine: 'F02' }).features.map((f) => f.properties);
    expect(got.map((p) => [p.status, p.watering, p.mine])).toEqual([['SCHEDULED', true, false], ['COVER', false, true]]);
  });
});

describe('village plan', () => {
  it('reads the whole village so the neighbours can be shown', async () => {
    let asked;
    const live = createLive({ apiUrl: 'https://a', fetchImpl: async (url) => {
      asked = url;
      return { ok: true, status: 200, json: async () => ({ mode: 'live', night: '2026-12-18', windows: [], fields: [], totals: { saved_inr: 0, coldest_first_inr: 0, first_come_inr: 0 } }) };
    } });
    expect((await live.plan('kotputli')).night).toBe('2026-12-18');
    expect(asked).toBe('https://a/villages/kotputli/plan');
  });
});
