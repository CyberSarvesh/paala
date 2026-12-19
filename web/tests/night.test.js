import { describe, it, expect } from 'vitest';
import { readFile } from 'node:fs/promises';
import { DAMAGE, damageChance, villageTemps, outages, turns, tally, cutEffect, curvePath } from '../src/night.js';

const load = async (f) => JSON.parse(await readFile(new URL(`../public/data/${f}`, import.meta.url), 'utf8'));
const index = await load('index.json');
const fields = await load('fields.geojson');
const cropOf = new Map(fields.features.map((f) => [f.properties.field_id, f.properties.crop]));
const before = await load('level_-2_before.json');
const after = await load('level_-2_after.json');

describe('chance of damage', () => {
  it('uses the numbers in config/assumptions.yaml', async () => {
    const yaml = await readFile(new URL('../../config/assumptions.yaml', import.meta.url), 'utf8');
    const value = (key) => Number(yaml.match(new RegExp(`\\n  ${key}:\\r?\\n    value: (\\S+)`))[1]);
    expect(DAMAGE.sigma_c).toBe(value('sigma_c'));
    expect(DAMAGE.gain_c).toBe(value('gain_c'));
    expect(DAMAGE.tcrit_c.mustard).toBe(value('tcrit_mustard_c'));
    expect(DAMAGE.tcrit_c.potato).toBe(value('tcrit_potato_c'));
  });

  it('gives the planner\'s own chance for every plot of every scenario', async () => {
    for (const s of index.scenarios) {
      for (const f of (await load(s.before)).fields) {
        // tmin_c is rounded to 0.1 in the plan, which moves the chance by up to about 0.013
        expect(Math.abs(damageChance(cropOf.get(f.field_id), f.tmin_c) - f.p_damage)).toBeLessThan(0.02);
      }
    }
  });

  it('is lower with water, and unknown for an unknown crop', () => {
    expect(damageChance('potato', -2, { watered: true })).toBeCloseTo(0.266, 2);
    expect(damageChance('potato', -2)).toBeCloseTo(0.734, 2);
    expect(damageChance('wheat', -2)).toBeNull();
  });
});

describe('the night strip', () => {
  it('averages the plots into one village temperature', () => {
    const t = villageTemps(before);
    expect(t).toHaveLength(13);
    expect(Math.min(...t)).toBeCloseTo(-2, 1);
  });

  it('finds the power cut between the powered windows', () => {
    expect(outages(before)).toEqual([]);
    expect(outages(after)).toEqual([[300, 390]]);
  });

  it('never shows two plots on the pump at once, or water without power', () => {
    for (const [plan, was] of [[before, null], [after, before]]) {
      const blocks = turns(plan, was);
      blocks.reduce((a, b) => (expect(b.start).toBeGreaterThanOrEqual(a.end), b));
    }
    for (const b of turns(after, before)) expect(b.end <= 300 || b.start >= 390).toBe(true);
  });

  it('keeps the part of an interrupted turn that was already watered', () => {
    const saroj = turns(after, before).filter((b) => b.field_id === 'F16');
    expect(saroj.map((b) => b.part)).toEqual([true, false]);
    const was = before.fields.find((f) => f.field_id === 'F16');
    const minutes = saroj.reduce((s, b) => s + b.end - b.start, 0);
    expect(minutes).toBe(was.end_min - was.start_min);
  });

  it('counts every farmer once', () => {
    for (const plan of [before, after]) {
      const n = tally(plan);
      expect(n.water + n.cover + n.safe).toBe(24);
    }
  });

  it('says whose turn moved and who lost one', () => {
    expect(cutEffect(before, after)).toEqual({ moved: ['F16', 'F21', 'F22'], lost: ['F10'], gained: [] });
    expect(cutEffect(before, before)).toEqual({ moved: [], lost: [], gained: [] });
  });

  it('draws the curve to the end of the night', () => {
    expect(curvePath([1, 2], (t) => t)).toBe('M0,1.00L60,2.00L750,2.00');
  });
});
