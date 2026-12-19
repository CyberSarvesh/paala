// "Watch the night": which moment of the night is on screen t seconds after pressing play.
// No DOM and no map here, so it can be tested.

const HORIZON = 750; // minutes after 18:00 (config/assumptions.yaml pump.horizon_min)
const DROPS = 6;

// [phase, seconds on screen, minute at its start, minute at its end]
function script({ cutStart, cutEnd }) {
  return [
    ['intro', 3, 0, 0],
    ['evening', 9, 0, cutStart],
    ['fail', 2.5, cutStart, cutStart],
    ['replan', 3.5, cutStart, cutStart],
    ['outage', 2, cutStart, cutEnd],
    ['night', 10, cutEnd, HORIZON],
  ];
}

export const STORY_SECONDS = 30;

export function frame(t, cut) {
  let left = t;
  for (const [phase, seconds, from, to] of script(cut)) {
    if (left < seconds - 1e-9) {
      return {
        phase,
        minute: Math.round(from + (to - from) * Math.max(0, left / seconds)),
        use: ['intro', 'evening', 'fail'].includes(phase) ? 'before' : 'after',
        dark: ['fail', 'replan', 'outage'].includes(phase),
      };
    }
    left -= seconds;
  }
  return { phase: 'end', minute: HORIZON, use: 'after', dark: false };
}

const powered = (windows, m) => windows.some(([a, b]) => m >= a && m < b);

// The plan as it looks at one minute: plots already watered are DONE, later turns are still to come,
// and at most one plot is being watered.
export function asOf(plan, minute) {
  let watering = null;
  const fields = plan.fields.map((f) => {
    if (f.start_min == null) return f;
    if (f.end_min <= minute) return { ...f, status: 'DONE' };
    if (f.start_min <= minute && powered(plan.windows, minute)) watering = f.field_id;
    return f.status === 'SCHEDULED' ? f : { ...f, status: 'SCHEDULED' };
  });
  return { plan: { ...plan, fields }, watering };
}

export function movedField(before, after) {
  const was = new Map(before.fields.map((f) => [f.field_id, f]));
  const moved = after.fields.filter((f) => f.status === 'SCHEDULED' && was.get(f.field_id)?.start_min !== f.start_min);
  const cutStart = after.windows[0][1];
  // prefer a turn that had not begun: "your new turn" is clearest to someone still waiting
  return (moved.find((f) => was.get(f.field_id)?.start_min >= cutStart) || moved[0])?.field_id ?? null;
}

// Drops travelling from the pump to the plot; phase 0..1 moves them along. An illustration, not real pipes.
export function drops(pump, to, phase) {
  const features = !to ? [] : Array.from({ length: DROPS }, (_, i) => {
    const s = (i / DROPS + phase) % 1;
    return { type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: [pump[0] + (to[0] - pump[0]) * s, pump[1] + (to[1] - pump[1]) * s] } };
  });
  return { type: 'FeatureCollection', features };
}
