// Pure screen state and helpers. No DOM, no network, so it can be tested.

export const HORIZON_MIN = 750; // 06:30, config/assumptions.yaml pump.horizon_min
export const START_HOUR = 18; // config/assumptions.yaml forecast.start_hour

export const RULES = {
  coldest: { key: 'coldest_first_inr', label: 'Coldest first' },
  first: { key: 'first_come_inr', label: 'First come' },
  paala: { key: 'saved_inr', label: 'Paala' },
};

export function initialState(index) {
  const i = index.scenarios.findIndex((s) => s.level_c === null);
  return { scenario: i >= 0 ? i : 0, cut: false, rule: 'paala', minute: 0 };
}

export function reduce(state, action, scenarioCount = Infinity) {
  switch (action.type) {
    case 'scenario':
      if (!Number.isInteger(action.index) || action.index < 0 || action.index >= scenarioCount) return state;
      return { ...state, scenario: action.index };
    case 'cut':
      return state.cut ? state : { ...state, cut: true };
    case 'reset':
      return state.cut ? { ...state, cut: false } : state;
    case 'rule':
      return action.rule in RULES ? { ...state, rule: action.rule } : state;
    case 'minute':
      return { ...state, minute: Math.max(0, Math.min(HORIZON_MIN, Math.round(action.minute))) };
    default:
      return state;
  }
}

// reduce() with the scenario count taken from the index
export const reducer = (index) => (state, action) => reduce(state, action, index.scenarios.length);

export function planName(index, state) {
  const s = index.scenarios[state.scenario];
  if (!s) return null;
  return state.cut ? s.after : s.before;
}

export function bigNumber(plan, rule) {
  return plan.totals[RULES[rule].key];
}

export function diffPlans(before, after) {
  const old = new Map(before.fields.map((f) => [f.field_id, f]));
  const out = [];
  for (const f of after.fields) {
    const b = old.get(f.field_id);
    if (!b) continue;
    if (b.status !== f.status || b.start_min !== f.start_min || b.end_min !== f.end_min) {
      out.push({ field_id: f.field_id, from: b, to: f });
    }
  }
  return out;
}

// temps_c holds one value per hour from 18:00; linear between hours, last value held after
export function tempAt(temps, minute) {
  const h = minute / 60;
  const i = Math.floor(h);
  if (i >= temps.length - 1) return temps[temps.length - 1];
  const t = h - i;
  return temps[i] + (temps[i + 1] - temps[i]) * t;
}

export function poweredAt(windows, minute) {
  return windows.some(([a, b]) => minute >= a && minute < b);
}

export function wateringAt(plan, minute) {
  if (!poweredAt(plan.windows, minute)) return null;
  const f = plan.fields.find((x) => x.start_min != null && minute >= x.start_min && minute < x.end_min);
  return f ? f.field_id : null;
}

export function clock(minute) {
  const total = (START_HOUR * 60 + Math.round(minute)) % (24 * 60);
  const hh = String(Math.floor(total / 60)).padStart(2, '0');
  const mm = String(total % 60).padStart(2, '0');
  return `${hh}:${mm}`;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function modeLabel(plan) {
  const [y, m, d] = plan.night.split('-').map(Number);
  return `${plan.mode.toUpperCase()}, ${d} ${MONTHS[m - 1]} ${y}`;
}

export function inr(n) {
  return '₹' + Math.round(n).toLocaleString('en-IN');
}
