import './style.css';
import { createSource, createLive } from './data.js';
import {
  initialState, reducer, planName, bigNumber, diffPlans, poweredAt, wateringAt,
  clock, modeLabel, inr, RULES, HORIZON_MIN,
} from './state.js';
import { frame, asOf, movedField, STORY_SECONDS } from './story.js';
import { STATUS, FROST_REPORT_URL, PLAY_STEP_MIN, PLAY_TICK_MS } from './config.js';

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
  lg.append(el('div', 'small', 'Outlines traced by eye from a satellite photo, not taken tonight'));
  lg.append(el('div', 'small', 'Farmer names, crops and values are invented'));
  lg.append(el('div', 'small', 'Colour shows what to do. Temperature differences between plots are not measured.'));
}

async function render() {
  if (story) return; // the story draws the map itself while it plays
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

// ---------- Watch the night ----------

let story = null; // { timer } while it plays
const STORY_LEVEL = -2; // the scenario shown when the chosen night has no field at risk

function caption(f, shown, watering, props, title) {
  const p = watering && props.get(watering);
  if (f.phase === 'intro') return `${title}. One pump, 24 farmers.`;
  if (f.phase === 'fail') return `⚡ ${clock(f.minute)}: the power fails. The water stops.`;
  if (f.phase === 'replan') return 'Paala makes a new plan. Turns move.';
  if (f.phase === 'outage') return 'No power. The pump waits.';
  if (p) return `💧 Water is going to ${p.farmer.replace(' (fictional)', '')}'s ${p.crop} field`;
  const done = shown.fields.filter((x) => x.status === 'DONE').length;
  return `${done} fields watered`;
}

function endStory(showResult, after, source) {
  if (!story) return;
  clearInterval(story.timer);
  story = null;
  $('story-audio').pause();
  $('story').hidden = true;
  $('phone').hidden = true;
  $('map').parentElement.classList.remove('dark');
  $('watch').textContent = '▶ Watch the night';
  mapView.water(null, 0);
  mapView.tilt(false);
  if (showResult) {
    const watered = after.fields.filter((f) => f.start_min != null).length;
    $('final-paala').textContent = inr(after.totals.saved_inr);
    $('final-cold').textContent = inr(after.totals.coldest_first_inr);
    $('final-line').textContent = `Same pump, same power cut. Paala gave ${watered} fields a turn, in an order that saves more.`;
    $('finale').hidden = false;
    // the side panel shows the same night as the result: after the power cut
    cutResult = { scenario: state.scenario, plan: after, message: source };
    state = step(state, { type: 'cut' });
  }
  render();
}

async function watch() {
  if (story) return endStory(false);
  stopPlay();
  $('finale').hidden = true;
  // iPhone only lets sound play later if the element was touched during the tap
  $('story-audio').play().catch(() => {});
  $('story-audio').pause();
  let at = state.scenario;
  if (!index.scenarios[at] || (await source.plan(index.scenarios[at].before)).totals.saved_inr === 0) {
    at = index.scenarios.findIndex((s) => s.level_c === STORY_LEVEL);
    $('scenario').value = String(at);
  }
  dispatch({ type: 'reset' });
  dispatch({ type: 'scenario', index: at });
  const scen = index.scenarios[at];
  const before = await source.plan(scen.before);
  let after = await source.plan(scen.after);
  const cut = { cutStart: after.windows[0][1], cutEnd: after.windows[1][0] };
  const props = new Map(fields.features.map((f) => [f.properties.field_id, f.properties]));
  // the moved farmer's Hindi line: the saved one first, replaced by the live API's answer if it comes
  const lines = await fetch('data/replan_lines.json').then((r) => r.json()).catch(() => ({}));
  let message = lines[scen.after]?.[movedField(before, after)] ?? null;
  const audio = $('story-audio');
  audio.removeAttribute('src');
  let replanned = 'Saved copy of the replan (no answer from a live API)';

  if (live) { // replan on AWS while the evening plays; the saved copy is used if it does not answer in time
    const copy = live.copyOf(scen.village);
    live.cut(copy, { night: after.night, start: cut.cutStart, end: cut.cutEnd })
      .then(async (answer) => {
        after = answer.plan;
        replanned = `Replanned live ${where}`;
        const id = movedField(before, after);
        if (!id) return;
        const reply = await live.field(copy, id);
        message = reply.field.message_hi;
        if (reply.field.audio_url) audio.src = reply.field.audio_url;
      })
      .catch((e) => console.error(e));
  }

  $('map').scrollIntoView({ block: 'center', behavior: 'smooth' });
  $('watch').textContent = '■ Stop';
  $('story').hidden = false;
  mapView.tilt(true);
  const began = performance.now();
  let spoken = false;
  story = {};
  story.timer = setInterval(() => {
    const t = (performance.now() - began) / 1000;
    const f = frame(t, cut);
    const { plan: shown, watering } = asOf(f.use === 'before' ? before : after, f.minute);
    const water = f.dark ? null : watering;
    mapView.update(shown, f.minute, water);
    mapView.water(water, (t * 0.9) % 1);
    $('map').parentElement.classList.toggle('dark', f.dark);
    $('story-clock').textContent = clock(f.minute);
    $('story-caption').textContent = caption(f, shown, water, props, scen.kind === 'what_if' ? `What-if night, village low ${scen.level_c}°C` : scen.label);
    const talking = message && (f.phase === 'replan' || f.phase === 'outage' || (f.phase === 'night' && t <= STORY_SECONDS - 6));
    $('phone').hidden = !talking;
    if (talking) $('phone').textContent = `📱 ${message}`;
    if (talking && !spoken && audio.getAttribute('src')) {
      spoken = true;
      audio.play().catch(() => {});
    }
    if (f.phase === 'end') endStory(true, after, replanned);
  }, 80);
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
  $('watch').addEventListener('click', () => mapView && watch().catch((e) => showError(e.message)));
  $('finale-close').addEventListener('click', () => ($('finale').hidden = true));
  $('scenario').addEventListener('change', () => { endStory(false); $('finale').hidden = true; }, true);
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
    showError(`The map could not start (${e.message}). The plan below is still correct.`);
  }
  await render();
}

start();
