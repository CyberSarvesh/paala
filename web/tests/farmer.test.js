import { describe, it, expect } from 'vitest';
import { nightOf, clockHi, headline, liveNote } from '../src/farmerview.js';
import { createLive } from '../src/data.js';

const field = (status, start_min = null) => ({ status, start_min, end_min: null });

describe('farmer page words', () => {
  it('gives one big answer for each status', () => {
    expect(headline(field('SCHEDULED', 362)).big).toBe('आपकी बारी रात 12:02 बजे');
    expect(headline(field('COVER')).big).toBe('फसल ढक दीजिए');
    expect(headline(field('SAFE')).big).toBe('आज खतरा कम है');
    expect(headline(field('DONE')).big).toBe('पानी लग चुका है');
  });

  it('says the same times as the voice', () => {
    expect([30, 452, 600].map(clockHi)).toEqual(['शाम 6:30', 'रात 1:32', 'सुबह 4:00']);
  });

  it('knows which night it is in India, whatever the phone is set to', () => {
    expect(nightOf(new Date('2026-12-18T20:00:00+05:30'))).toBe('2026-12-18');
    expect(nightOf(new Date('2026-12-19T05:00:00+05:30'))).toBe('2026-12-18');
  });

  it('never passes an old or failed forecast off as tonight', () => {
    const now = new Date('2026-12-18T20:00:00+05:30');
    expect(liveNote({ night: '2026-12-18', mode: 'live', stale: false }, now)).toBeNull();
    expect(liveNote({ night: '2026-12-17', mode: 'live', stale: false }, now)).toContain('2026-12-17');
    expect(liveNote({ night: '2026-12-18', mode: 'live', stale: true }, now)).not.toBeNull();
    expect(liveNote({ night: '2026-12-18', mode: 'replay', stale: false }, now)).not.toBeNull();
  });
});

describe('farmer calls', () => {
  it('reads a field and cuts the power on a private copy', async () => {
    const calls = [];
    const answer = { night: '2023-01-15', mode: 'replay', field: { status: 'COVER', message_hi: 'x' } };
    const live = createLive({ apiUrl: 'https://a', fetchImpl: async (url, init) => {
      calls.push([url, init?.method || 'GET']);
      return { ok: true, status: 200, json: async () => answer };
    } });
    expect(await live.field('kotputli', 'F01')).toEqual(answer);
    const copy = live.copyOf('sim-m2');
    await live.cut(copy, { night: '2023-01-15', start: 300, end: 390 });
    expect(copy).toMatch(/^sim-m2-x[0-9a-f]{8}$/);
    expect(calls).toEqual([['https://a/villages/kotputli/fields/F01', 'GET'], [`https://a/villages/${copy}/events?night=2023-01-15`, 'POST']]);
  });
});
