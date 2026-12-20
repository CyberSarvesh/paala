import '@fontsource-variable/anek-devanagari/wdth.css';
import './theme.css';
import './farmer.css';
import { createSource, createLive, servedBy } from './data.js';
import { clockHi, headline, liveNote } from './farmerview.js';
import { STATUS } from './config.js';
import { shortName } from './basemap.js';
import { alarmChange, clock12, wakeMinute, wakeTime } from './person.js';
import { ring, hush, unlockSound, keepScreenOn } from './alarm.js';

const $ = (id) => document.getElementById(id);
const PRACTICE = { village: 'sim-m2', night: '2023-01-15', start: 300, end: 390 }; // the control room's -2 C scenario
const source = createSource({ base: `${import.meta.env.BASE_URL}data/` });
const live = createLive({ apiUrl: import.meta.env.VITE_API_URL });
const where = servedBy(import.meta.env.VITE_API_URL);

const params = new URLSearchParams(location.search);
let view = params.get('view') === 'practice' ? 'practice' : 'live';
let copy = null; // this visitor's practice village, once they have cut the power
let latest = 0; // ignores answers that arrive after the farmer has moved on
let fieldData = null;
let miniMap = null;
let answered = null; // the answer on screen: { night, field, stale }
let alarmSet = false;
let armed = null; // what the alarm rings for. Kept apart from the screen, so a lost connection cannot lose it
let timer = null;

// The practice night also works without the live service, from the copy shipped with the page
const SAVED = { before: 'saved', after: 'saved-cut' };
const savedName = (village) => (village === SAVED.after ? 'after' : 'before');
const isSaved = (village) => Object.values(SAVED).includes(village);
const planOf = (village) => (isSaved(village) ? source.plan(`level_-2_${savedName(village)}.json`) : live.plan(village));

async function fieldOf(village, id) {
  if (!isSaved(village)) return live.field(village, id);
  const [plan, lines] = await Promise.all([planOf(village), source.lines()]);
  const props = fieldData.features.find((f) => f.properties.field_id === id).properties;
  return { night: plan.night, mode: plan.mode, stale: false, field: { ...props, ...plan.fields.find((f) => f.field_id === id), message_hi: lines[savedName(village)][id], audio_url: null } };
}

// The alarm follows the plan: when the turn moves, so does the time it rings
const CHECK_MS = 60e3; // ASSUMPTION: how often an armed phone asks for a newer plan

function renderAlarm() {
  const from = (view === 'live' && armed) || answered; // a set alarm stays on screen even if the page loses its connection
  const f = from?.field;
  const passed = f && view === 'live' && wakeTime(from.night, f) <= new Date();
  const wake = f && !from.stale && !passed ? wakeMinute(f) : null;
  if (wake === null && view === 'practice') alarmSet = false;
  $('alarm').hidden = wake === null;
  if (wake === null) return;
  $('alarm').classList.toggle('on', alarmSet);
  $('alarm-line').textContent = alarmSet ? `सो जाइए। यह फ़ोन ${clockHi(wake)} बजे जगाएगा।` : 'बारी आने तक सो जाइए।';
  $('alarm-english').textContent = alarmSet
    ? `Sleep. This phone will ring at ${clock12(wake)}. Keep this page open and the phone charging.`
    : 'Sleep until your turn. If your time changes, the alarm moves too.';
  $('alarm-set').textContent = alarmSet ? 'अलार्म हटाइए' : `मुझे ${clockHi(wake)} बजे जगाना`;
  $('alarm-set').setAttribute('aria-pressed', String(alarmSet));
  $('alarm-try').hidden = !(alarmSet && view === 'practice');
}

function wakeUp(f) {
  const turn = f.status === 'SCHEDULED';
  $('wake-line').textContent = turn ? `जागिए! आपकी पानी की बारी ${clockHi(f.start_min)} बजे है।` : `जागिए! ${headline(f).big}।`;
  $('wake-english').textContent = turn ? `Wake up. Your turn for water is at ${clock12(f.start_min)}.` : `Wake up. ${headline(f).english}.`;
  $('wake').hidden = false;
  $('wake-stop').focus();
  ring();
}

function setAlarm(on) {
  alarmSet = on;
  armed = on ? answered : null;
  clearInterval(timer);
  if (on) unlockSound();
  keepScreenOn(on);
  if (on && view === 'live') {
    let asked = Date.now();
    timer = setInterval(async () => {
      const at = wakeTime(armed.night, armed.field);
      if (at && Date.now() >= at.getTime()) {
        const { field } = armed;
        setAlarm(false);
        return wakeUp(field);
      }
      if (Date.now() - asked < CHECK_MS) return;
      asked = Date.now();
      const had = armed;
      try {
        const answer = await live.field('kotputli', $('field').value);
        if (armed !== had || liveNote(answer)) return; // a failed or old answer keeps the last good alarm
        const change = alarmChange(had.field, answer.field);
        if (change === 'keep') return;
        armed = { night: answer.night, field: answer.field };
        if (change === 'lost') {
          setAlarm(false);
          wakeUp(answer.field);
        }
        show();
      } catch (e) {
        console.error(e);
      }
    }, 1000);
  }
  renderAlarm();
}

// The neighbourhood: every plot coloured by what its farmer should do. The page works without it.
async function showNeighbours(village, mine, ticket) {
  try {
    const plan = await planOf(village);
    const { createMiniMap } = await import('./map.js');
    if (ticket !== latest) return;
    $('mapbox').hidden = false;
    miniMap ||= createMiniMap($('minimap'), fieldData);
    await miniMap.update(plan, mine);
  } catch (e) {
    console.error(e);
    $('mapbox').hidden = true;
  }
}

function showError(hindi, english) {
  $('card').dataset.tone = 'safe';
  $('who').textContent = '';
  $('big').textContent = hindi;
  $('english').textContent = english;
  $('text').textContent = '';
  $('play').hidden = true;
  $('mapbox').hidden = true; // whatever it showed was for another night
  answered = null;
  renderAlarm();
}

async function show() {
  const ticket = ++latest;
  for (const b of document.querySelectorAll('[data-view]')) b.setAttribute('aria-pressed', String(b.dataset.view === view));
  $('cut').hidden = view !== 'practice';
  $('cut').disabled = false;
  $('cut-label').textContent = copy ? 'फिर से' : 'बिजली चली गई';
  $('cut-english').textContent = copy ? 'Demo: start again, before the power cut' : 'Demo: power fails 11:00 PM to 12:30 AM';
  $('cut').classList.toggle('again', Boolean(copy));
  $('audio').pause();
  $('play').hidden = true;
  $('warn').hidden = true;
  $('source').textContent = '';
  if (!miniMap) $('mapbox').hidden = true;
  if (!live && view === 'live') return showError('आज की जानकारी अभी जुड़ी नहीं है', "Tonight's live service is not connected. The practice night still works.");
  $('big').textContent = '…';
  try {
    const village = view === 'live' ? 'kotputli' : copy || (live ? live.copyOf(PRACTICE.village) : SAVED.before);
    const answer = await fieldOf(village, $('field').value);
    if (ticket !== latest) return;
    const note = view === 'live' ? liveNote(answer) : 'अभ्यास: यह आज की रात नहीं है। Practice night with made-up temperatures, not tonight.';
    const stale = view === 'live' && note !== null;
    const f = answer.field;
    const h = headline(f);
    $('card').dataset.tone = h.tone;
    $('who').textContent = `${shortName(f)}, खेत ${f.field_id}`;
    $('big').textContent = h.big;
    $('english').textContent = h.english;
    $('text').textContent = f.message_hi;
    answered = { night: answer.night, field: f, stale };
    renderAlarm();
    $('warn').hidden = !note;
    $('warn').textContent = note || '';
    $('source').textContent = view === 'live' ? `Open-Meteo forecast for ${answer.night}, planned ${where}` : isSaved(village) ? 'Saved copy of the practice night, not a live answer' : `${copy ? 'Replanned' : 'Planned'} ${where}`;
    $('play').hidden = stale || !f.audio_url; // never read an old night aloud as "tonight"
    if (f.audio_url) $('audio').src = f.audio_url;
    if (stale) $('mapbox').hidden = true; // an old night's colours must not pass for tonight's
    else await showNeighbours(village, f.field_id, ticket);
  } catch (e) {
    if (ticket !== latest) return;
    if (view === 'live' && e.status === 404) showError('आज का पूर्वानुमान अभी नहीं आया', "Tonight's forecast is not in yet. It is made from 3 PM.");
    else showError('अभी जानकारी नहीं मिली', `Could not reach the service (${e.message}). Try again.`);
  }
}

async function cutPower() {
  $('cut').disabled = true;
  if (!live) {
    copy = SAVED.after;
    return show();
  }
  const mine = live.copyOf(PRACTICE.village);
  try {
    await live.cut(mine, PRACTICE);
    copy = mine;
  } catch (e) {
    $('cut').disabled = false;
    return showError('अभी जानकारी नहीं मिली', `Could not replan (${e.message}). Try again.`);
  }
  await show();
}

const KEY = { SCHEDULED: 'पानी', COVER: 'ढकें', DONE: 'पानी लग चुका', SAFE: 'खतरा कम' };

function renderKey() {
  for (const [status, word] of Object.entries(KEY)) {
    const item = document.createElement('span');
    const swatch = document.createElement('i');
    swatch.style.setProperty('--c', STATUS[status].color);
    swatch.textContent = STATUS[status].symbol;
    item.append(swatch, word);
    $('key').append(item);
  }
}

async function start() {
  renderKey();
  fieldData = await source.fields();
  const fields = fieldData.features.map((f) => f.properties);
  for (const p of fields) $('field').add(new Option(`${p.field_id} ${shortName(p)}`, p.field_id));
  // F21 is the default: its turn falls inside the power cut, so it moves
  $('field').value = fields.some((p) => p.field_id === params.get('field')) ? params.get('field') : 'F21';
  $('field').addEventListener('change', () => {
    setAlarm(false);
    show();
  });
  $('alarm-set').addEventListener('click', () => setAlarm(!alarmSet));
  $('alarm-try').addEventListener('click', () => wakeUp(answered.field));
  $('wake-stop').addEventListener('click', () => {
    hush();
    $('wake').hidden = true;
  });
  document.addEventListener('visibilitychange', () => {
    if (alarmSet && !document.hidden) keepScreenOn(true); // the phone drops the lock when the page is hidden
  });
  for (const b of document.querySelectorAll('[data-view]')) {
    b.addEventListener('click', () => {
      view = b.dataset.view;
      setAlarm(false);
      copy = null;
      show();
    });
  }
  $('cut').addEventListener('click', () => {
    if (!copy) return cutPower();
    copy = null; // back to before the cut, ready to press again
    show();
  });
  $('play').addEventListener('click', () => {
    $('audio').currentTime = 0;
    $('audio').play().catch(() => ($('source').textContent = 'Sound could not play; the message is written above.'));
  });
  await show();
}

start().catch((e) => showError('पेज नहीं खुल पाया', e.message));
