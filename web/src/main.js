import '@fontsource-variable/anek-devanagari/wdth.css';
import './theme.css';
import './style.css';
import { createSource, createLive, servedBy } from './data.js';
import { initialState, reducer, planName, poweredAt, clock, modeLabel, inr, RULES, HORIZON_MIN } from './state.js';
import { frame, asOf, movedField, STORY_SECONDS } from './story.js';
import { tally, cutEffect, outages, villageTemps, damageChance } from './night.js';
import { shortName } from './basemap.js';
import { createStrip } from './strip.js';
import { STATUS, FROST_REPORT_URL, PLAY_STEP_MIN, PLAY_TICK_MS } from './config.js';

const $ = (id) => document.getElementById(id);
const source = createSource({ base: `${import.meta.env.BASE_URL}data/` });
const live = createLive({ apiUrl: import.meta.env.VITE_API_URL });
const where = servedBy(import.meta.env.VITE_API_URL);
const STORY_LEVEL = -2; // the what-if night offered when the chosen night has no plot at risk
let cutResult = null; // { scenario, plan, message } for the power cut on screen

let index, fields, state, step, strip, props, names, lines = {}, mapView = null, playing = null, renderToken = 0, lastPlan = null, lastShown = null;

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

const degrees = (c, digits = 0) => `${c.toFixed(digits).replace('-', '−')}°C`;
const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const listed = (ids) => new Intl.ListFormat('en-GB').format(ids.map((id) => names.get(id)));

function renderLegend() {
  for (const s of Object.values(STATUS)) {
    const item = el('span');
    const symbol = el('i', null, s.symbol);
    symbol.style.setProperty('--c', s.color);
    item.append(symbol, s.word);
    $('legend').append(item);
  }
}

// The sentence under the header that says which kind of night this is
function renderNote(scen) {
  const note = $('note');
  note.replaceChildren();
  if (scen.kind === 'hindsight') {
    note.append(`Hindsight, not a forecast: the night shifted so the village low is ${degrees(scen.level_c, 1)}, the mean minimum at the two nearest weather stations (38 and 40 km away).`);
  } else if (scen.level_c === null) {
    note.append('Archived forecast (short range): it showed no frost, yet frost was reported in this area (');
    const a = el('a', null, 'news report');
    a.href = FROST_REPORT_URL;
    a.target = '_blank';
    a.rel = 'noopener';
    note.append(a, ').');
  } else {
    note.append(`What-if night: the whole night shifted so the village low is ${degrees(scen.level_c)}. This is not what happened.`);
  }
}

function renderBars(box, totals) {
  const most = Math.max(...RULES.map((r) => totals[r.key]), 1);
  if (box.children.length === 0) {
    for (const r of RULES) {
      const row = el('div', r.key === 'saved_inr' ? 'bar ours' : 'bar');
      row.append(el('span', null, r.label), el('span'), el('i'));
      box.append(row);
    }
  }
  RULES.forEach((r, i) => {
    box.children[i].children[1].textContent = inr(totals[r.key]);
    box.children[i].children[2].style.transform = `scaleX(${totals[r.key] / most})`;
  });
}

// One sentence for what the power cut did, used by the panel and at the end of the story
function effectLine({ moved, lost, gained }) {
  const parts = [];
  if (lost.length) parts.push(`${listed(lost)} lost ${lost.length === 1 ? 'a turn' : 'their turns'} and should cover the crop.`);
  if (gained.length) parts.push(`${listed(gained)} gained ${gained.length === 1 ? 'a turn' : 'turns'}.`);
  if (moved.length) parts.push(`New times for ${listed(moved)}.`);
  return parts.join(' ');
}

function effectTitle({ moved, lost, gained }) {
  const n = moved.length + lost.length + gained.length;
  return n ? `The power failed.\n${count(n, 'farmer gets', 'farmers get')} a new answer.` : 'The power failed. No farmer\'s answer changes.';
}

function renderHeadline(scen, before, after) {
  const n = tally(before);
  if (state.cut) {
    const effect = cutEffect(before, after);
    $('headline').textContent = effectTitle(effect);
    $('subline').textContent = effectLine(effect);
  } else if (n.water + n.cover === 0) {
    const low = degrees(Math.min(...villageTemps(before)), 1);
    $('headline').textContent = scen.level_c === null ? `The forecast said ${low}. No plot needed the pump.` : `The low is ${low}. No plot needs the pump.`;
    $('subline').textContent = 'To see what Paala does when frost comes, switch to a what-if night.';
  } else {
    $('headline').textContent = `${count(n.water, 'farmer gets', 'farmers get')} a pump turn. ${count(n.cover, 'covers', 'cover')} the crop.`;
    $('subline').textContent = `${n.safe ? `${count(n.safe, 'plot is', 'plots are')} at low risk. ` : ''}One pump cannot reach every plot before the cold does.`;
  }
  $('try').hidden = state.cut || n.water + n.cover > 0;
}

function renderMessage(scen, before, after) {
  const id = state.cut ? movedField(before, after) : null;
  const text = id && lines[scen.after]?.[id];
  // the saved line names a time, so it is shown only when the plan on screen has that time
  const saved = cutResult?.saved?.fields.find((f) => f.field_id === id)?.start_min;
  const same = after.fields.find((f) => f.field_id === id)?.start_min === saved;
  $('sent').hidden = !text || !same;
  if (!text) return;
  $('sent-to').textContent = `Message for ${names.get(id)}`;
  $('sent-text').textContent = text;
}

function renderSchedule(plan, before, watering) {
  const sched = $('schedule');
  sched.replaceChildren();
  const was = new Map(before.fields.map((f) => [f.field_id, f]));
  const order = plan.fields.filter((f) => f.start_min != null).sort((a, b) => a.start_min - b.start_min);
  const lost = state.cut ? cutEffect(before, plan).lost.map((id) => plan.fields.find((f) => f.field_id === id)) : [];
  for (const f of [...order, ...lost]) {
    const p = props.get(f.field_id) || {};
    const old = was.get(f.field_id);
    const turn = f.start_min != null;
    const li = el('li', f.field_id === watering ? 'now' : null);
    const btn = el('button');
    btn.type = 'button';
    const who = el('span', 'who');
    who.append(el('b', null, names.get(f.field_id)), `, ${p.crop}`);
    if (f.status === 'DONE') who.append(`, ${STATUS.DONE.word.toLowerCase()} ${STATUS.DONE.symbol}`);
    if (f.field_id === watering) who.append(', watering now');
    btn.append(el('span', 'when', turn ? `${clock(f.start_min)}–${clock(f.end_min)}` : 'Cover crop'), who);
    if (state.cut && old.start_min !== f.start_min) {
      btn.append(el('span', 'was', old.start_min != null ? `was ${clock(old.start_min)}–${clock(old.end_min)}` : 'had no turn before'));
    }
    btn.addEventListener('click', () => mapView?.focus(f.field_id, plan));
    li.append(btn);
    sched.append(li);
  }
  $('turns-box').hidden = order.length + lost.length === 0;
  $('others').textContent = 'Tap a name or a plot to see why.';
}

async function render() {
  if (story) return; // the story draws the map and the strip itself while it plays
  const token = ++renderToken;
  const scen = index.scenarios[state.scenario];
  let plan, before, after;
  try {
    [before, after] = await Promise.all([source.plan(scen.before), source.plan(scen.after)]);
    if (cutResult) cutResult.saved = after;
    if (cutResult && cutResult.scenario === state.scenario && cutResult.plan) after = cutResult.plan;
    plan = state.cut ? after : await source.plan(planName(index, state));
  } catch (e) {
    showError(`${e.message}. Nothing is shown for this night.`);
    return;
  }
  if (token !== renderToken || story) return;
  $('error').hidden = true;

  $('mode').textContent = modeLabel(plan);
  $('mode').className = `mode ${plan.mode}`;
  for (const r of document.querySelectorAll('[name=night]')) {
    r.checked = Number(r.value) === state.scenario;
    const row = $('nights'); // on a phone the row scrolls, so bring the chosen night into it
    if (r.checked) row.scrollLeft = r.parentElement.offsetLeft - row.offsetLeft - row.clientWidth / 2;
  }
  renderNote(scen);

  const frosty = tally(before).water > 0;
  renderHeadline(scen, before, after);
  $('cut-box').hidden = !frosty;
  $('value-box').hidden = !frosty;
  renderBars($('bars'), plan.totals);
  const [cutAt] = outages(after);
  $('cut').replaceChildren('Cut the power', el('small', null, `${clock(cutAt[0])} to ${clock(cutAt[1])}`));
  $('cut').disabled = false;
  $('cut').hidden = state.cut;
  $('reset').hidden = !state.cut;
  $('cut-source').hidden = !state.cut;
  $('cut-source').textContent = state.cut && cutResult ? cutResult.message : '';
  renderMessage(scen, before, after);

  const { plan: shown, watering } = asOf(plan, state.minute); // what is watered, and what is still to come, at this minute
  const powered = poweredAt(plan.windows, Math.min(state.minute, HORIZON_MIN - 1));
  renderSchedule(shown, before, watering);

  if (plan !== lastPlan) strip.setPlan(plan, state.cut ? before : null);
  strip.setOutage(strip.outageOf(plan));
  strip.setMinute(plan, state.minute, { powered, watering });

  if (mapView) {
    mapView.update(shown, state.minute, watering);
    mapView.shade(state.minute, !powered);
  }
  lastPlan = plan;
  lastShown = shown;
}

function dispatch(action) {
  const next = step(state, action);
  if (next === state) return;
  state = next;
  render();
}

function chooseNight(i) {
  endStory(false);
  $('finale').hidden = true;
  dispatch({ type: 'reset' });
  dispatch({ type: 'scenario', index: i });
  dispatch({ type: 'minute', minute: 0 });
}

// The cut is replanned by the AWS API when there is one. The saved copy is used otherwise, and says so.
async function powerCut() {
  const scenario = state.scenario;
  const scen = index.scenarios[scenario];
  let result = { scenario, plan: null, message: 'Saved copy of the replan (this build has no live API).' };
  if (live) {
    $('cut').disabled = true;
    $('cut').textContent = `Replanning ${where}…`;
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
  // show the moment the power fails, unless the clock is already past it
  const [from] = outages(await source.plan(scen.after))[0];
  state = step(state, { type: 'minute', minute: Math.max(state.minute, from) });
  dispatch({ type: 'cut' });
}

// ---------- Watch the night ----------

let story = null; // { timer } while it plays

function caption(f, shown, watering) {
  const p = watering && props.get(watering);
  if (f.phase === 'intro') return ['One pump. 24 farmers. Frost tonight.', 'Paala gives every farmer one answer: a pump turn, or cover the crop.'];
  if (f.phase === 'fail') return ['The power fails. The water stops.', ''];
  if (f.phase === 'replan') return ['Paala makes a new plan.', 'Watch the turns move on the strip below.'];
  if (f.phase === 'outage') return ['No power. The pump waits.', 'Farmers already have their new times.'];
  if (p) {
    const plot = shown.fields.find((x) => x.field_id === watering);
    const wet = damageChance(p.crop, plot.tmin_c, { watered: true });
    return [`Water goes to ${shortName(p)}'s ${p.crop} field.`, `Chance of frost damage: ${Math.round(plot.p_damage * 100)}% dry, ${Math.round(wet * 100)}% watered in time.`];
  }
  return [`${shown.fields.filter((x) => x.status === 'DONE').length} plots watered before the coldest hour.`, ''];
}

function endStory(showResult, before, after, message) {
  if (!story) return;
  clearInterval(story.timer);
  story = null;
  lastPlan = null; // the strip was drawn by the story, so render() must draw it again
  $('story-audio').pause();
  $('story').hidden = true;
  $('phone').hidden = true;
  document.body.classList.remove('telling');
  $('map').parentElement.classList.remove('dark');
  $('watch').textContent = 'Watch the night';
  mapView.water(null, 0);
  mapView.tilt(false);
  if (showResult) {
    const effect = cutEffect(before, after);
    $('finale-title').textContent = effectTitle(effect);
    $('finale-line').textContent = effectLine(effect);
    $('finale').hidden = false;
    renderBars($('finale-bars'), after.totals);
    $('finale-close').focus({ preventScroll: true });
    // the side panel shows the same night as the result: after the power cut
    cutResult = { scenario: state.scenario, plan: after, message };
    state = step(step(state, { type: 'minute', minute: HORIZON_MIN }), { type: 'cut' });
  }
  render();
}

async function frostNight() {
  const scen = index.scenarios[state.scenario];
  if (tally(await source.plan(scen.before)).water > 0) return state.scenario;
  return index.scenarios.findIndex((s) => s.level_c === STORY_LEVEL);
}

async function watch() {
  if (story) return endStory(false);
  stopPlay();
  $('finale').hidden = true;
  // iPhone only lets sound play later if the element was touched during the tap
  $('story-audio').play().catch(() => {});
  $('story-audio').pause();
  const at = await frostNight();
  dispatch({ type: 'reset' });
  dispatch({ type: 'scenario', index: at });
  const scen = index.scenarios[at];
  const before = await source.plan(scen.before);
  let after = await source.plan(scen.after);
  const cut = { cutStart: after.windows[0][1], cutEnd: after.windows[1][0] };
  // the moved farmer's Hindi line: the saved one first, replaced by the live API's answer if it comes
  let to = movedField(before, after);
  let message = lines[scen.after]?.[to] ?? null;
  const audio = $('story-audio');
  audio.removeAttribute('src');
  let replanned = 'Saved copy of the replan (no answer from a live API).';

  if (live) { // replan on AWS while the evening plays; the saved copy is used if it does not answer in time
    const copy = live.copyOf(scen.village);
    live.cut(copy, { night: after.night, start: cut.cutStart, end: cut.cutEnd })
      .then(async (answer) => {
        after = answer.plan;
        replanned = `Replanned live ${where}`;
        const id = movedField(before, after);
        if (!id) return;
        const reply = await live.field(copy, id);
        to = id;
        message = reply.field.message_hi;
        if (reply.field.audio_url) audio.src = reply.field.audio_url;
      })
      .catch((e) => console.error(e));
  }

  document.body.classList.add('telling');
  $('watch').textContent = 'Stop';
  $('story').hidden = false;
  $('story-label').textContent = scen.kind === 'what_if' ? `What-if night, village low ${degrees(scen.level_c)}. Simulated.` : scen.label;
  mapView.tilt(true);
  const began = performance.now();
  let spoken = false;
  let drawn = {}; // what is on screen, so the plots and blocks are redrawn only when they change
  story = {};
  story.timer = setInterval(() => {
    const t = (performance.now() - began) / 1000;
    const f = frame(t, cut);
    if (f.phase === 'end') return endStory(true, before, after, replanned);
    const full = f.use === 'before' ? before : after;
    const { plan: shown, watering } = asOf(full, f.minute);
    const water = f.dark ? null : watering;

    if (drawn.plan !== full) strip.setPlan(full, full === before ? null : before);
    const failed = !['intro', 'evening'].includes(f.phase);
    if (drawn.failed !== failed) strip.setOutage(failed ? [cut.cutStart, cut.cutEnd] : null);
    strip.setMinute(full, f.minute, { powered: !f.dark, watering: water });

    const look = `${f.use} ${water} ${shown.fields.filter((x) => x.status === 'DONE').length}`;
    if (drawn.look !== look) mapView.update(shown, f.minute, water);
    if (drawn.dark !== f.dark || drawn.minute !== f.minute) mapView.shade(f.minute, f.dark);
    mapView.water(water, (t * 0.7) % 1);
    $('map').parentElement.classList.toggle('dark', f.dark);
    $('story-clock').textContent = clock(f.minute);
    const [line, detail] = caption(f, shown, water);
    if (drawn.line !== line) {
      $('story-caption').textContent = line;
      $('story-detail').textContent = detail;
    }
    drawn = { plan: full, failed, look, dark: f.dark, minute: f.minute, line };

    const talking = message && (f.phase === 'replan' || f.phase === 'outage' || (f.phase === 'night' && t <= STORY_SECONDS - 6));
    $('phone').hidden = !talking;
    if (talking && $('phone-text').textContent !== message) {
      $('phone-to').textContent = `Message for ${names.get(to)}`;
      $('phone-text').textContent = message;
    }
    if (talking && !spoken && audio.getAttribute('src')) {
      spoken = true;
      audio.play().catch(() => {});
    }
  }, 40);
}

function stopPlay() {
  if (playing) clearInterval(playing);
  playing = null;
  $('play').classList.remove('playing');
  $('play').setAttribute('aria-label', 'Play the night');
}

function play() {
  if (playing) return stopPlay();
  if (state.minute >= HORIZON_MIN) dispatch({ type: 'minute', minute: 0 });
  $('play').classList.add('playing');
  $('play').setAttribute('aria-label', 'Pause');
  playing = setInterval(() => {
    if (state.minute >= HORIZON_MIN) return stopPlay();
    dispatch({ type: 'minute', minute: state.minute + PLAY_STEP_MIN });
  }, PLAY_TICK_MS);
}

function wire() {
  index.scenarios.forEach((s, i) => {
    const label = el('label');
    const input = el('input');
    Object.assign(input, { type: 'radio', name: 'night', value: String(i) });
    input.addEventListener('change', () => chooseNight(i));
    label.title = s.label;
    const short = { forecast: 'As forecast', hindsight: `Hindsight ${s.level_c}°` }[s.kind];
    label.append(input, short || `${s.level_c}°`.replace('-', '−'));
    $('nights').append(label);
  });
  const offer = index.scenarios.findIndex((s) => s.level_c === STORY_LEVEL);
  $('try').textContent = `Show a ${degrees(STORY_LEVEL)} what-if night`;
  $('try').addEventListener('click', () => chooseNight(offer));
  $('cut').addEventListener('click', powerCut);
  $('reset').addEventListener('click', () => dispatch({ type: 'reset' }));
  const startStory = () => mapView && watch().catch((e) => showError(e.message));
  $('watch').addEventListener('click', startStory);
  $('finale-again').addEventListener('click', startStory);
  $('finale-close').addEventListener('click', () => ($('finale').hidden = true));
  addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    endStory(false);
    $('finale').hidden = true;
  });
  $('play').addEventListener('click', () => !story && play());
}

async function start() {
  try {
    [index, fields] = await Promise.all([source.index(), source.fields()]);
  } catch (e) {
    showError(`${e.message}. The control room cannot start without its data.`);
    $('mode').textContent = 'No data';
    return;
  }
  props = new Map(fields.features.map((f) => [f.properties.field_id, f.properties]));
  names = new Map([...props].map(([id, p]) => [id, shortName(p)]));
  lines = await fetch(`${import.meta.env.BASE_URL}data/replan_lines.json`).then((r) => r.json()).catch(() => ({}));
  state = initialState(index);
  step = reducer(index);
  strip = createStrip({
    names,
    onPick: (id) => !story && lastShown && mapView?.focus(id, lastShown),
    onMinute: (minute) => { if (!story) { stopPlay(); dispatch({ type: 'minute', minute }); } },
  });
  renderLegend();
  wire();
  try {
    const { createMap } = await import('./map.js');
    mapView = createMap($('map'), fields, (id) => !story && lastShown && mapView.focus(id, lastShown));
  } catch (e) {
    showError(`The map could not start (${e.message}). The plan beside it is still correct.`);
  }
  await render();
}

start();
