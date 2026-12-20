import { describe, it, expect } from 'vitest';
import { readFile } from 'node:fs/promises';
import { alarmChange, clock12, personNight, whoLost, wakeTime, wakeMinute, beatMinute, WAKE_LEAD_MIN, BEATS } from '../src/person.js';

const data = async (name) => JSON.parse(await readFile(new URL(`../public/data/${name}`, import.meta.url), 'utf8'));
const before = await data('level_-2_before.json');
const after = await data('level_-2_after.json');

describe("one farmer's night", () => {
  const jagdish = personNight('F21', 'potato', before, after);

  it('says times the way people do', () => {
    expect([0, 300, 360, 379, 750].map(clock12)).toEqual(['6:00 PM', '11:00 PM', '12:00 AM', '12:19 AM', '6:30 AM']);
  });

  it('only claims a wait that the plans show', () => {
    expect(jagdish.moved).toBe(true);
    expect(jagdish.dryAtOldTurn).toBe(true); // there really is no power at his old time
    expect(jagdish.spared).toBe(469 - 379);
    expect(jagdish.waiting).toBeGreaterThan(2);
    expect(jagdish.waiting).toBeLessThan(4);
    expect(jagdish.wet).toBeLessThan(jagdish.dry);
  });

  it('follows the farmer who loses the most as well', () => {
    const id = whoLost(before, after);
    expect(id).toBe('F10');
    const sita = personNight(id, 'potato', before, after);
    expect(sita.lost).toBe(true);
    expect(sita.spared).toBe(0);
    expect(after.fields.find((f) => f.field_id === id).status).toBe('COVER');
    expect(whoLost(before, before)).toBeNull();
  });

  it('has a time on the clock for every step of the story', () => {
    for (const b of BEATS) expect(Number.isFinite(beatMinute(b, jagdish))).toBe(true);
  });
});

describe('the alarm', () => {
  it('rings before the turn, in Indian time, after midnight too', () => {
    expect(wakeTime('2026-12-20', { status: 'SCHEDULED', start_min: 469 }).toISOString()).toBe('2026-12-20T20:04:00.000Z'); // 1:34 AM IST on the 21st
    expect(wakeMinute({ status: 'SCHEDULED', start_min: 5 })).toBe(0);
    expect(WAKE_LEAD_MIN).toBe(15);
  });

  it('is only for farmers with a turn', () => {
    for (const status of ['COVER', 'SAFE', 'DONE']) expect(wakeTime('2026-12-20', { status, start_min: null })).toBeNull();
  });
});

describe('saved Hindi lines', () => {
  it('cover all 24 farmers before and after the cut', async () => {
    const lines = await data('farmer_lines.json');
    for (const [when, plan] of [['before', before], ['after', after]]) {
      for (const f of plan.fields) expect(lines[when][f.field_id]).toMatch(/जी/);
    }
    expect(lines.after.F21).toContain('1:49');
  });
});

describe('a set alarm meets a newer plan', () => {
  const turn = (start_min) => ({ status: 'SCHEDULED', start_min });
  it('keeps, moves, or wakes the farmer at once when the turn is lost', () => {
    expect(alarmChange(turn(379), turn(379))).toBe('keep');
    expect(alarmChange(turn(379), turn(469))).toBe('move');
    expect(alarmChange(turn(379), { status: 'SAFE', start_min: null })).toBe('move');
    expect(alarmChange(turn(379), { status: 'COVER', start_min: null })).toBe('lost');
  });
});
