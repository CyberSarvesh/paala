// What the night strip and the "why" panel show, worked out from a plan. No DOM here, so it can be tested.
import { diffPlans, HORIZON_MIN } from './state.js';

// Copied from config/assumptions.yaml (damage.*). tests/night.test.js checks them against the shipped plans.
export const DAMAGE = { sigma_c: 1.6, gain_c: 2.0, tcrit_c: { mustard: -2.0, potato: -1.0 } };

// Normal distribution function (Abramowitz and Stegun 7.1.26, error under 2e-7)
function phi(z) {
  const x = Math.abs(z) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * x);
  const tail = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429)))) * Math.exp(-x * x);
  return z < 0 ? tail / 2 : 1 - tail / 2;
}

// Chance that a crop is damaged when its low is tmin, the same formula as planner/benefit.py
export function damageChance(crop, tmin, { watered = false } = {}) {
  const tcrit = DAMAGE.tcrit_c[crop];
  if (tcrit === undefined) return null;
  return phi((tcrit - (tmin + (watered ? DAMAGE.gain_c : 0))) / DAMAGE.sigma_c);
}

// The village's temperature each hour: the mean of its plots
export function villageTemps(plan) {
  return plan.fields[0].temps_c.map((_, h) => plan.fields.reduce((s, f) => s + f.temps_c[h], 0) / plan.fields.length);
}

// Times without power, read from the plan's powered windows
export function outages(plan) {
  return plan.windows.slice(1).map(([start], i) => [plan.windows[i][1], start]);
}

// Blocks on the pump's timeline. A turn the power cut interrupted also keeps the part that was already watered.
export function turns(plan, before = null) {
  const out = [];
  const cut = outages(plan)[0];
  for (const f of plan.fields) {
    if (f.start_min != null) out.push({ key: f.field_id, field_id: f.field_id, start: f.start_min, end: f.end_min, part: false });
    const was = cut && before?.fields.find((x) => x.field_id === f.field_id);
    if (was && was.start_min != null && was.start_min < cut[0] && was.end_min > cut[0]) {
      out.push({ key: `${f.field_id}-part`, field_id: f.field_id, start: was.start_min, end: cut[0], part: true });
    }
  }
  return out.sort((a, b) => a.start - b.start);
}

export function tally(plan) {
  const n = { water: 0, cover: 0, safe: 0 };
  for (const f of plan.fields) n[f.start_min != null ? 'water' : f.status === 'COVER' ? 'cover' : 'safe'] += 1;
  return n;
}

// What a power cut did to the farmers who were still waiting
export function cutEffect(before, after) {
  const has = (f) => f.start_min != null;
  const effect = { moved: [], lost: [], gained: [] };
  for (const { field_id, from, to } of diffPlans(before, after)) {
    if (has(from) && !has(to)) effect.lost.push(field_id);
    else if (!has(from) && has(to)) effect.gained.push(field_id);
    else if (has(from) && from.start_min !== to.start_min) effect.moved.push(field_id);
  }
  return effect;
}

// The temperature curve as an SVG path, x in minutes after 18:00, y from yOf(temperature)
export function curvePath(temps, yOf) {
  const points = temps.map((t, h) => [h * 60, yOf(t)]);
  points.push([HORIZON_MIN, yOf(temps.at(-1))]); // last hourly value held to the end, as tempAt does
  return 'M' + points.map(([x, y]) => `${x},${y.toFixed(2)}`).join('L');
}
