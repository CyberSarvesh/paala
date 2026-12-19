import { describe, it, expect } from 'vitest';
import { readFile } from 'node:fs/promises';
import { frame, asOf, movedField, drops, STORY_SECONDS } from '../src/story.js';

const load = async (f) => JSON.parse(await readFile(new URL(`../public/data/${f}`, import.meta.url), 'utf8'));
const before = await load('level_-2_before.json');
const after = await load('level_-2_after.json');
const cut = { cutStart: 300, cutEnd: 390 };

describe('the night as a story', () => {
  it('runs from evening to morning in half a minute, never going backwards', () => {
    const frames = Array.from({ length: STORY_SECONDS * 10 + 1 }, (_, i) => frame(i / 10, cut));
    expect(STORY_SECONDS).toBeLessThanOrEqual(35);
    expect(frames[0].minute).toBe(0);
    expect(frames.at(-1)).toMatchObject({ minute: 750, phase: 'end', dark: false });
    frames.reduce((a, b) => (expect(b.minute).toBeGreaterThanOrEqual(a.minute), b));
    expect([...new Set(frames.map((f) => f.phase))]).toEqual(['intro', 'evening', 'fail', 'replan', 'outage', 'night', 'end']);
  });

  it('is dark exactly while the power is off and switches plan only after the failure', () => {
    for (let t = 0; t <= STORY_SECONDS; t += 0.1) {
      const f = frame(t, cut);
      expect(f.dark).toBe(['fail', 'replan', 'outage'].includes(f.phase));
      expect(f.use).toBe(['intro', 'evening', 'fail'].includes(f.phase) ? 'before' : 'after');
    }
  });

  it('waters one plot at a time, never without power, and turns it blue afterwards', () => {
    const scheduled = after.fields.find((f) => f.status === 'SCHEDULED' && f.start_min >= 390);
    expect(asOf(after, scheduled.start_min).watering).toBe(scheduled.field_id);
    const later = asOf(after, scheduled.end_min).plan.fields.find((f) => f.field_id === scheduled.field_id);
    expect(later.status).toBe('DONE');
    expect(asOf(after, 340).watering).toBeNull();
  });

  it('shows a turn as still to come when the clock is moved back before it', () => {
    const watered = after.fields.find((f) => f.status === 'DONE');
    const early = asOf(after, watered.start_min);
    expect(early.plan.fields.find((f) => f.field_id === watered.field_id).status).toBe('SCHEDULED');
    expect(early.watering).toBe(watered.field_id);
  });

  it('picks a farmer whose turn really moved', () => {
    const id = movedField(before, after);
    const [a, b] = [before, after].map((p) => p.fields.find((f) => f.field_id === id));
    expect(b.status).toBe('SCHEDULED');
    expect(b.start_min).not.toBe(a.start_min);
    expect(a.start_min).toBeGreaterThanOrEqual(300); // not someone already being watered when the power failed
  });

  it('puts water drops on the line from the pump to the plot', () => {
    const got = drops([0, 0], [10, 20], 0.25).features.map((f) => f.geometry.coordinates);
    expect(got.length).toBeGreaterThan(2);
    for (const [x, y] of got) expect(y).toBeCloseTo(2 * x);
    expect(drops([0, 0], null, 0).features).toEqual([]);
  });
});
