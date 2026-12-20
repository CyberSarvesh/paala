import '@fontsource-variable/anek-devanagari/wdth.css';
import './theme.css';
import './home.css';
import { createSource, createLive, servedBy } from './data.js';
import { BEATS, beatMinute, clock12, personNight, wakeMinute, whoLost } from './person.js';
import { nightOf } from './farmerview.js';
import { tally, villageTemps } from './night.js';
import { shortName } from './basemap.js';
import { drawScene } from './scene.js';

const $ = (id) => document.getElementById(id);
const VILLAGE = 'sim-m2'; // the -2 C what-if night, the same one the farmer's practice page uses
const HERO = 'F21'; // his first turn falls inside the power cut
const source = createSource({ base: `${import.meta.env.BASE_URL}data/` });
const live = createLive({ apiUrl: import.meta.env.VITE_API_URL });
const where = servedBy(import.meta.env.VITE_API_URL);

let beat = 0;
let before, after, lines, people, one, other;
let copy = null; // this visitor's own village on the live API
const clips = {}; // spoken Hindi from the live API: evening, news, other
let replan = null; // what to say about where the new plan came from

const percent = (p) => `${Math.round(p * 100)}%`;
const degrees = (c) => `${Math.round(c)}°C`.replace('-', '−');
const name = (id) => shortName(people.get(id));

function message(who, plan, when) {
  const f = plan.fields.find((x) => x.field_id === who.id);
  const english = {
    evening: () => `“Your ${people.get(who.id).crop} field may get frost tonight. Your turn for water is at ${clock12(f.start_min)}. You will get ${f.end_min - f.start_min} minutes.”`,
    news: () => `“The power failed, so the times have changed. Your new turn is at ${clock12(f.start_min)}.”`,
    other: () => '“Your field may get frost, but the pump cannot reach you in time. Cover small plants and the nursery with straw or cloth.”',
  }[when]();
  return { to: name(who.id), hi: lines[plan === before ? 'before' : 'after'][who.id], en: english, wake: wakeMinute(f), clip: clips[when] };
}

// What each step says. Every time and number is read from the plans.
const STEPS = {
  question: () => ({
    title: `Frost is coming. Should ${name(HERO)} sleep, or wait in his field?`,
    body: '24 farmers share one pump. Water can save his potatoes, but only if his turn comes before the coldest hours, and the power can fail at any time.',
    next: 'Follow his night',
  }),
  evening: () => ({
    title: 'His phone tells him when to come.',
    body: 'He opens Paala, sets the alarm, and leaves the phone charging beside his bed. Now he can sleep.',
    call: message(one, before, 'evening'),
    next: `${clock12(one.cutStart)}: cut the power`,
    danger: true,
  }),
  cut: () => ({
    title: 'The power fails. The pump stops.',
    body: `${name(HERO)} is asleep. His turn at ${clock12(one.was.start_min)} is no longer true. Someone in the village has to report the cut. Here, you just did.`,
    busy: true,
  }),
  news: () => ({
    title: `He sleeps ${one.spared} minutes more.`,
    body: 'Paala planned the whole night again and moved his alarm.',
    call: message(one, after, 'news'),
    ghost: `${clock12(one.was.start_min)}, if nobody had told him: ${one.spared} minutes beside a pump he cannot use yet, at about ${degrees(one.waiting)}.`,
    next: `Go to ${clock12(one.now.start_min)}`,
    source: replan,
  }),
  turn: () => ({
    title: 'He walks out, and the water is there.',
    body: `His ${people.get(HERO).crop} field is done by ${clock12(one.now.end_min)}, before the coldest hours. We estimate the chance of frost damage falls from ${percent(one.dry)} to ${percent(one.wet)}.`,
    next: 'But not everyone gets a turn',
  }),
  other: () => ({
    title: `The power cut cost ${name(other.id)} her turn.`,
    body: `One pump cannot save every field, and Paala does not pretend it can. She hears it at ${clock12(other.cutStart)}, not at ${clock12(other.was.start_min)} beside the pump, so there is time to cover what she can.`,
    call: message(other, after, 'other'),
    next: 'Go to morning',
  }),
  morning: () => {
    const n = tally(after);
    return {
      title: 'Every farmer had an answer.',
      body: `${n.water} fields got water. ${n.cover} farmers were told to cover their crop. Nobody had to stand by the pump to find out.`,
      next: 'See all 24 fields',
    };
  },
};

function render({ focus = true } = {}) {
  const id = BEATS[beat];
  const s = STEPS[id]();
  $('stage').dataset.beat = id;
  $('when').hidden = id === 'question';
  $('when').textContent = clock12(beatMinute(id, one));
  $('title').textContent = s.title;
  $('body').textContent = s.body;
  $('next').textContent = s.next || 'Planning the night again…';
  $('next').disabled = Boolean(s.busy);
  $('next').classList.toggle('danger', Boolean(s.danger));
  $('back').hidden = beat === 0 || Boolean(s.busy);
  $('source').hidden = !s.source;
  $('source').textContent = s.source || '';
  $('ghost-note').hidden = !s.ghost;
  $('ghost-note').textContent = s.ghost || '';
  $('call').hidden = !s.call;
  if (s.call) {
    $('call-to').textContent = `Paala, open on ${s.call.to}'s phone`;
    $('call-hi').textContent = s.call.hi;
    $('call-en').textContent = s.call.en;
    $('listen').hidden = !s.call.clip;
    $('call-wake').hidden = s.call.wake === null;
    $('call-wake').textContent = s.call.wake === null ? '' : `Alarm set for ${clock12(s.call.wake)}`;
  }
  frameDrawing();
  const at = { question: -1, evening: 0, cut: 1, news: 1, turn: 2, other: 3, morning: 4 }[id];
  [...$('steps').children].forEach((li, i) => {
    li.classList.toggle('past', i < at);
    if (i === at) li.setAttribute('aria-current', 'step');
    else li.removeAttribute('aria-current');
  });
  $('voice').pause();
  if (s.call?.clip) {
    $('voice').src = s.call.clip;
    $('voice').play().catch(() => {}); // the button is still there if the browser refuses
  }
  if (focus) $('title').focus({ preventScroll: true });
}

// A phone shows half of the drawing at a time: the room, or the field
const phone = matchMedia('(max-width: 760px)');
function frameDrawing() {
  const outside = ['turn', 'other', 'morning'].includes(BEATS[beat]);
  $('ground').setAttribute('viewBox', !phone.matches ? '0 0 1600 900' : outside ? '860 480 680 420' : '40 420 660 400');
}

async function fetchClip(id, key) {
  const { field } = await live.field(copy, id);
  if (field.audio_url) clips[key] = field.audio_url;
}

// The power cut runs on the live API when there is one. The shipped copy is used otherwise, and says so.
async function cutPower() {
  replan = 'Saved copy of the new plan (no live service).';
  if (!live) return;
  copy = live.copyOf(VILLAGE); // a fresh copy each time: cutting the same one twice only returns its saved plan
  const began = performance.now();
  try {
    const answer = await live.cut(copy, { night: after.night, start: one.cutStart, end: one.cutEnd });
    const mine = answer.plan.fields.find((f) => f.field_id === HERO);
    // the words on screen name the shipped plan's time, so a different live answer must not be passed off as it
    if (mine.start_min !== one.now.start_min) throw new Error('the live plan differs from the saved one');
    replan = `24 farmers replanned live ${where} in ${((performance.now() - began) / 1000).toFixed(1)} s.`;
    await Promise.all([fetchClip(HERO, 'news'), fetchClip(other.id, 'other')]).catch(console.error);
  } catch (e) {
    console.error(e);
    replan = 'The live service did not answer. This is the saved copy of the new plan.';
  }
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function next() {
  if (BEATS[beat] === 'morning') {
    location.href = './village.html';
    return;
  }
  beat += 1;
  render();
  if (BEATS[beat] === 'cut') {
    await Promise.all([cutPower(), pause(3800)]); // long enough to see the lights go out
    beat += 1;
    render();
  }
}

function back() {
  beat -= BEATS[beat] === 'news' ? 2 : 1;
  render();
}

// Tonight's real forecast for Kotputli, from the live pipeline. Hidden when there is none.
async function showTonight() {
  const plan = await live.plan('kotputli');
  if (plan.mode !== 'live' || plan.stale || plan.night !== nightOf(new Date())) return;
  const n = tally(plan);
  const low = degrees(Math.min(...villageTemps(plan)));
  const risky = n.water + n.cover > 0;
  $('tonight-title').textContent = `Tonight in Kotputli: a low of ${low}. ${risky ? 'Some crops could freeze.' : 'Everyone can sleep.'}`;
  $('tonight-body').textContent = `${risky ? `${n.water} of 24 plots get a pump turn and ${n.cover} should cover the crop.` : 'No plot needs the pump.'} From tonight's Open-Meteo forecast, planned ${where}.`;
  $('tonight').hidden = false;
}

async function start() {
  drawScene($('sky'), $('ground'));
  phone.addEventListener('change', frameDrawing);
  frameDrawing();
  const [b, a, l, fields] = await Promise.all([
    source.plan('level_-2_before.json'), source.plan('level_-2_after.json'), source.lines(), source.fields(),
  ]);
  [before, after, lines] = [b, a, l];
  people = new Map(fields.features.map((f) => [f.properties.field_id, f.properties]));
  one = personNight(HERO, people.get(HERO).crop, before, after);
  const lost = whoLost(before, after);
  other = personNight(lost, people.get(lost).crop, before, after);
  for (const label of ['His message', 'Power cut', 'His turn', name(other.id), 'Morning']) {
    const li = document.createElement('li');
    li.textContent = label;
    $('steps').append(li);
  }
  render({ focus: false });
  $('next').addEventListener('click', next);
  $('back').addEventListener('click', back);
  $('listen').addEventListener('click', () => $('voice').play().catch(console.error));
  if (live) {
    copy = live.copyOf(VILLAGE);
    fetchClip(HERO, 'evening').catch(console.error); // also wakes the Lambda before anyone cuts the power
    showTonight().catch(console.error);
  }
}

start().catch((e) => {
  console.error(e);
  $('body').textContent = `The story could not load (${e.message}). Reload the page to try again.`;
});
