import { describe, it, expect } from 'vitest';
import {
  initialState, reduce, reducer, planName, bigNumber, diffPlans,
  tempAt, poweredAt, wateringAt, clock, modeLabel,
} from '../src/state.js';

const index = {
  night: '2023-01-15',
  scenarios: [
    { level_c: 1, label: 'Scenario: village low 1 C', before: 'l1_b.json', after: 'l1_a.json' },
    { level_c: null, label: 'Forecast as issued', before: 'f_b.json', after: 'f_a.json' },
    { level_c: -2, label: 'Scenario: village low -2 C', before: 'l2_b.json', after: 'l2_a.json' },
  ],
};

describe('scenario, cut, reset, toggle', () => {
  it('opens on the forecast as issued, full power, Paala', () => {
    const s = initialState(index);
    expect(s).toEqual({ scenario: 1, cut: false, rule: 'paala', minute: 0 });
    expect(planName(index, s)).toBe('f_b.json');
  });

  it('switches scenario', () => {
    const s = reduce(initialState(index), { type: 'scenario', index: 2 });
    expect(planName(index, s)).toBe('l2_b.json');
  });

  it('ignores an unknown scenario', () => {
    const s0 = initialState(index);
    expect(reducer(index)(s0, { type: 'scenario', index: 9 })).toBe(s0);
    expect(reducer(index)(s0, { type: 'scenario', index: 2 }).scenario).toBe(2);
  });

  it('power cut shows the after plan, reset shows before', () => {
    let s = reduce(initialState(index), { type: 'scenario', index: 2 });
    s = reduce(s, { type: 'cut' });
    expect(planName(index, s)).toBe('l2_a.json');
    s = reduce(s, { type: 'cut' });
    expect(planName(index, s)).toBe('l2_a.json');
    s = reduce(s, { type: 'reset' });
    expect(planName(index, s)).toBe('l2_b.json');
  });

  it('keeps the cut when the scenario changes', () => {
    let s = reduce(initialState(index), { type: 'cut' });
    s = reduce(s, { type: 'scenario', index: 0 });
    expect(planName(index, s)).toBe('l1_a.json');
  });

  it('toggle picks the totals key', () => {
    const plan = { totals: { saved_inr: 106535, coldest_first_inr: 53326, first_come_inr: 48267 } };
    let s = initialState(index);
    expect(bigNumber(plan, s.rule)).toBe(106535);
    s = reduce(s, { type: 'rule', rule: 'coldest' });
    expect(bigNumber(plan, s.rule)).toBe(53326);
    s = reduce(s, { type: 'rule', rule: 'first' });
    expect(bigNumber(plan, s.rule)).toBe(48267);
    expect(reduce(s, { type: 'rule', rule: 'nope' })).toBe(s);
  });

  it('clamps the slider to 0..750', () => {
    const s = initialState(index);
    expect(reduce(s, { type: 'minute', minute: 900 }).minute).toBe(750);
    expect(reduce(s, { type: 'minute', minute: -5 }).minute).toBe(0);
  });
});

describe('what changed', () => {
  const f = (id, status, start, end) => ({ field_id: id, status, start_min: start, end_min: end });
  it('lists only fields whose status or turn changed', () => {
    const before = { fields: [f('A', 'SCHEDULED', 0, 90), f('B', 'SCHEDULED', 320, 400), f('C', 'SAFE', null, null)] };
    const after = { fields: [f('A', 'DONE', 0, 90), f('B', 'COVER', null, null), f('C', 'SAFE', null, null)] };
    const d = diffPlans(before, after);
    expect(d.map((x) => x.field_id)).toEqual(['A', 'B']);
    expect(d[1].from.status).toBe('SCHEDULED');
    expect(d[1].to.status).toBe('COVER');
  });
  it('DONE with the same times counts only as a status change', () => {
    const d = diffPlans({ fields: [f('A', 'SCHEDULED', 0, 90)] }, { fields: [f('A', 'DONE', 0, 90)] });
    expect(d).toHaveLength(1);
  });
});

describe('time helpers', () => {
  const temps = [10, 8, 6, 4, 2, 0, -1, -2, -3, -4, -5, -6, -7];
  it('interpolates hourly temps and holds the last value after 06:00', () => {
    expect(tempAt(temps, 0)).toBe(10);
    expect(tempAt(temps, 90)).toBe(7);
    expect(tempAt(temps, 720)).toBe(-7);
    expect(tempAt(temps, 750)).toBe(-7);
  });
  it('knows when there is power', () => {
    const w = [[0, 300], [390, 750]];
    expect(poweredAt(w, 299)).toBe(true);
    expect(poweredAt(w, 300)).toBe(false);
    expect(poweredAt(w, 390)).toBe(true);
  });
  it('finds the field being watered', () => {
    const plan = { windows: [[0, 300], [390, 750]], fields: [
      { field_id: 'A', start_min: 200, end_min: 450 },
      { field_id: 'B', start_min: null, end_min: null },
    ] };
    expect(wateringAt(plan, 250)).toBe('A');
    expect(wateringAt(plan, 350)).toBe(null);
    expect(wateringAt(plan, 460)).toBe(null);
  });
  it('formats clock and mode', () => {
    expect(clock(0)).toBe('18:00');
    expect(clock(300)).toBe('23:00');
    expect(clock(390)).toBe('00:30');
    expect(clock(750)).toBe('06:30');
    expect(modeLabel({ mode: 'replay', night: '2023-01-15' })).toBe('REPLAY, 15 Jan 2023');
    expect(modeLabel({ mode: 'live', night: '2026-12-18' })).toBe('LIVE, 18 Dec 2026');
  });
});
