import { describe, it, expect } from 'vitest';
import { readFile } from 'node:fs/promises';
import { createLive, servedBy } from '../src/data.js';

const plan = JSON.parse(await readFile(new URL('../public/data/level_-2_after.json', import.meta.url), 'utf8'));
const ok = (body) => ({ ok: true, status: 200, json: async () => body });
const CUT = { night: '2023-01-15', start: 300, end: 390 };

describe('live power cut', () => {
  it('is off when the build has no API address', () => {
    expect(createLive({ apiUrl: '' })).toBeNull();
    expect(createLive({})).toBeNull();
  });

  it('posts the cut to a fresh copy of the scenario every time', async () => {
    const calls = [];
    const live = createLive({ apiUrl: 'https://api.example/', fetchImpl: async (url, init) => { calls.push([url, init]); return ok({ plan }); } });
    expect(await live.powerCut('sim-m2', CUT)).toEqual(plan);
    await live.powerCut('sim-m2', CUT);
    const [url, init] = calls[0];
    expect(url).toMatch(/^https:\/\/api\.example\/villages\/sim-m2-x[0-9a-f]{8}\/events\?night=2023-01-15$/);
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body)).toEqual({ type: 'power_cut', start_min: 300, end_min: 390 });
    expect(calls[1][0]).not.toBe(url);
  });

  it('fails loudly on an error answer or a broken plan', async () => {
    const down = createLive({ apiUrl: 'https://a', fetchImpl: async () => ({ ok: false, status: 500, json: async () => ({}) }) });
    await expect(down.powerCut('sim-m2', CUT)).rejects.toThrow('HTTP 500');
    const bad = createLive({ apiUrl: 'https://a', fetchImpl: async () => ok({ plan: { mode: 'replay' } }) });
    await expect(bad.powerCut('sim-m2', CUT)).rejects.toThrow('Bad data');
  });
});

describe('who answered', () => {
  it('says AWS only for an AWS address', () => {
    expect(servedBy('https://abc.execute-api.ap-south-1.amazonaws.com')).toBe('on AWS');
    expect(servedBy('http://127.0.0.1:8787')).toBe('by a local test API');
  });
});
