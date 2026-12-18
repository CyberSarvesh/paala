import './style.css';
import { createSource, createLive } from './data.js';
import {
  initialState, reducer, planName, bigNumber, diffPlans, poweredAt, wateringAt,
  clock, modeLabel, inr, RULES, HORIZON_MIN,
} from './state.js';
import { STATUS, FROST_REPORT_URL, HEIGHT_EXAGGERATION, TEMP_STOPS, PLAY_STEP_MIN, PLAY_TICK_MS } from './config.js';

const $ = (id) => document.getElementById(id);
const source = createSource({ base: `${import.meta.env.BASE_URL}data/` });
const live = createLive({ apiUrl: import.meta.env.VITE_API_URL });
const where = /\.amazonaws\.com/.test(import.meta.env.VITE_API_URL || '') ? 'on AWS' : 'by a local test API';
let cutResult = null; // { scenario, plan, message } for the power cut on screen

let index, fields, state, step, mapView = null, playing = null, renderToken = 0, lastPlan = null;

function showError(msg) {
  const el = $('error');
  el.hidden = false;
  el.textContent = msg;
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function describe(f) {
  if (f.status === 'SCHEDULED') return `turn ${clock(f.start_min)} to ${clock(f.end_min)}`;
  if (f.status === 'COVER') return 'no turn, cover crop';
  if (f.status === 'DONE') return 'watered';
  return 'safe';
}

function cutLabel(after) {
  // gaps between powered windows, read from the plan, never hard-coded
  const gaps = [];
  for (let i = 1; i < after.windows.length; i++) gaps.push([after.windows[i - 1][1], after.windows[i][0]]);
  return gaps.map(([a, b]) => `${clock(a)} to ${clock(b)}`).join(', ');
}

function renderWindows(plan) {
  const bar = $('windows');
  bar.replaceChildren();
  for (const [a, b] of plan.windows) {
    const seg = el('div', 'win');
    seg.style.left = `${(a / HORIZON_MIN) * 100}%`;
    seg.style.width = `${((b - a) / HORIZON_MIN) * 100}%`;
    bar.append(seg);
  }
}

function renderLegend() {
  const lg = $('legend');
  lg.replaceChildren();
  for (const s of Object.values(STATUS)) {
    const item = el('div', 'lg-item');
    const sw = el('span', 'lg-sym', s.symbol);
    sw.style.color = s.color;
    item.append(sw, ` ${s.word}`);
    lg.append(item);
  }
  const grad = el('div', 'lg-grad');
  grad.style.background = `linear-gradient(to right, ${TEMP_STOPS.map(([, c]) => c).join(', ')})`;
  const scale = el('div', 'lg-scale');
  scale.append(el('span', null, `${TEMP_STOPS[0][0]}°C`), el('span', null, `${TEMP_STOPS[TEMP_STOPS.length - 1][0]}°C`));
  lg.append(el('div', 'lg-title', 'Field fill: temperature at slider time'), grad, scale);
  lg.append(el('div', 'small', `Height exaggerated ×${HEIGHT_EXAGGERATION}`));
  lg.append(el('div', 'small', 'Field shapes and farmer names are illustrative'));
  lg.append(el('div', 'small', 'Terrain effect: assumption, not confirmed by our satellite test'));
}

async function render() {
  const token = ++renderToken;
  const scen = index.scenarios[state.scenario];
  let plan, before, after;
  try {
    [before, after] = await Promise.all([source.plan(scen.before), source.plan(scen.after)]);
    if (cutResult && cutResult.scenario === state.scenario && cutResult.plan) after = cutResult.plan;
    plan = state.cut ? after : await source.plan(planName(index, state));
  } catch (e) {
    showError(`${e.message}. Nothing is shown for this scenario.`);
    return;
  }
  if (token !== renderToken) return;
  $('error').hidden = true;

  // mode badge, always visible
  const mode = $('mode');
  mode.textContent = modeLabel(plan);
  mode.className = `mode ${plan.mode}`;

  // plain line about the scenario
  const note = $('note');
  note.replaceChildren();
  if (scen.kind === 'hindsight') {
    note.append(`Hindsight, not a forecast: the night shifted so the village low is ${scen.level_c}°C, the mean minimum at the two nearest weather stations (38 and 40 km away).`);
  } else if (scen.level_c === null) {
    note.append('Archived forecast (short range): it showed no frost, yet frost was reported in this area (');
    const a = el('a', null, 'news report');
    a.href = FROST_REPORT_URL;
    a.target = '_blank';
    a.rel = 'noopener';
    note.append(a, ').');
  } else {
    note.append(`What-if scenario: the whole night shifted so the village low is ${scen.level_c}°C. This is not what happened.`);
  }

  // big number
  $('big').textContent = inr(bigNumber(plan, state.rule));
  $('rule-name').textContent = `by ${RULES[state.rule].label}`;
  for (const b of document.querySelectorAll('[data-rule]')) b.setAttribute('aria-pressed', String(b.dataset.rule === state.rule));
  $('cut-flag').hidden = !state.cut;
  $('cut-source').hidden = !state.cut;
  $('cut-source').textContent = state.cut && cutResult ? cutResult.message : '';

  // buttons
  $('cut').textContent = `⚡ Power cut ${cutLabel(after)}`;
  $('cut').disabled = state.cut;
  $('reset').disabled = !state.cut;

  // what changed
  const changes = $('changes');
  changes.hidden = !state.cut;
  if (state.cut) {
    const list = $('change-list');
    list.replaceChildren();
    list.append(el('li', 'total', `Paala saved ${inr(before.totals.saved_inr)} → ${inr(after.totals.saved_inr)}`));
    const d = diffPlans(before, after);
    if (d.length === 0) list.append(el('li', null, 'No field changed. No field was at risk.'));
    for (const c of d) {
      const li = el('li', null, `${c.field_id}: ${describe(c.from)} → ${describe(c.to)}`);
      li.style.borderLeftColor = STATUS[c.to.status].color;
      list.append(li);
    }
  }

  // schedule
  const watering = wateringAt(plan, state.minute);
  const sched = $('schedule');
  sched.replaceChildren();
  const props = new Map(fields.features.map((f) => [f.properties.field_id, f.properties]));
  const turns = plan.fields.filter((f) => f.start_min != null).sort((a, b) => a.start_min - b.start_min);
  if (turns.length === 0) sched.append(el('li', 'small', 'No pump turns tonight.'));
  for (const f of turns) {
    const p = props.get(f.field_id) || {};
    const s = STATUS[f.status];
    const li = el('li', f.field_id === watering ? 'now' : null);
    const btn = el('button', 'row');
    btn.type = 'button';
    btn.style.borderLeftColor = s.color;
    btn.append(
      el('span', 'when', `${clock(f.start_min)}–${clock(f.end_min)}`),
      el('span', 'who', `${s.symbol} ${f.field_id} ${p.farmer || ''}`),
      el('span', 'what', `${p.crop || ''}, low ${f.tmin_c.toFixed(1)}°C, ${s.word}${f.field_id === watering ? ', watering now' : ''}`),
    );
    btn.addEventListener('click', () => mapView && mapView.focus(f.field_id, plan));
    li.append(btn);
    sched.append(li);
  }
  const cover = plan.fields.filter((f) => f.status === 'COVER').length;
  const safe = plan.fields.filter((f) => f.status === 'SAFE').length;
  $('others').textContent = `${cover} fields told to cover crops (no turn), ${safe} safe. The map shows Paala's schedule only.`;

  // time
  renderWindows(plan);
  $('slider').value = String(state.minute);
  $('clock').textContent = clock(state.minute);
  const on = poweredAt(plan.windows, state.minute);
  $('power').textContent = on ? 'Power on' : '⚡ Power off';
  $('power').className = `power ${on ? 'on' : 'off'}`;

  if (mapView) mapView.update(plan, state.minute, watering);
  lastPlan = plan;
}

function dispatch(action) {
  const next = step(state, action);
  if (next === state) return;
  state = next;
  render();
}

// The cut is replanned by the AWS API when there is one. The saved copy is used otherwise, and says so.
async function powerCut() {
  const scenario = state.scenario;
  const scen = index.scenarios[scenario];
  const button = $('cut');
  let result = { scenario, plan: null, message: 'Saved copy of the replan (this build has no live API)' };
  if (live) {
    button.disabled = true;
    button.textContent = 'Replanning on AWS…';
    try {
      const after = await source.plan(scen.after);
      const t0 = performance.now();
      const plan = await live.powerCut(scen.village, {
        night: after.night, start: after.windows[0][1], end: after.windows[1][0],
      });
      result = { scenario, plan, message: `Replanned live ${where} in ${((performance.now() - t0) / 1000).toFixed(1)} s` };
    } catch (e) {
      result.message = `The live API did not answer (${e.message}). This is the saved copy.`;
    }
  }
  if (state.scenario !== scenario) return render();
  cutResult = result;
  dispatch({ type: 'cut' });
}

function stopPlay() {
  if (playing) clearInterval(playing);
  playing = null;
  $('play').textContent = '▶';
  $('play').setAttribute('aria-label', 'Play the night');
}

function wire() {
  const sel = $('scenario');
  index.scenarios.forEach((s, i) => sel.append(new Option(s.label, String(i))));
  sel.value = String(state.scenario);
  sel.addEventListener('change', () => {
    dispatch({ type: 'reset' });
    dispatch({ type: 'scenario', index: Number(sel.value) });
  });
  for (const b of document.querySelectorAll('[data-rule]')) b.addEventListener('click', () => dispatch({ type: 'rule', rule: b.dataset.rule }));
  $('cut').addEventListener('click', powerCut);
  $('reset').addEventListener('click', () => dispatch({ type: 'reset' }));
  $('slider').addEventListener('input', (e) => { stopPlay(); dispatch({ type: 'minute', minute: Number(e.target.value) }); });
  $('play').addEventListener('click', () => {
    if (playing) return stopPlay();
    if (state.minute >= HORIZON_MIN) dispatch({ type: 'minute', minute: 0 });
    $('play').textContent = '❚❚';
    $('play').setAttribute('aria-label', 'Pause');
    playing = setInterval(() => {
      if (state.minute >= HORIZON_MIN) return stopPlay();
      dispatch({ type: 'minute', minute: state.minute + PLAY_STEP_MIN });
    }, PLAY_TICK_MS);
  });
}

async function start() {
  try {
    [index, fields] = await Promise.all([source.index(), source.fields()]);
  } catch (e) {
    showError(`${e.message}. The control room cannot start without its data.`);
    $('mode').textContent = 'NO DATA';
    return;
  }
  state = initialState(index);
  step = reducer(index);
  renderLegend();
  wire();
  try {
    const { createMap } = await import('./map.js');
    mapView = createMap($('map'), fields, (id) => lastPlan && mapView.focus(id, lastPlan));
  } catch (e) {
    showError(`The 3D map could not start (${e.message}). The plan below is still correct.`);
  }
  await render();
}

start();
