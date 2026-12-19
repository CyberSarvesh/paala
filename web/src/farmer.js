import '@fontsource-variable/anek-devanagari/wdth.css';
import './theme.css';
import './farmer.css';
import { createSource, createLive, servedBy } from './data.js';
import { headline, liveNote } from './farmerview.js';
import { STATUS } from './config.js';
import { shortName } from './basemap.js';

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

// The neighbourhood: every plot coloured by what its farmer should do. The page works without it.
async function showNeighbours(village, mine, ticket) {
  try {
    const plan = await live.plan(village);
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
}

async function show() {
  const ticket = ++latest;
  for (const b of document.querySelectorAll('[data-view]')) b.setAttribute('aria-pressed', String(b.dataset.view === view));
  $('cut').hidden = view !== 'practice' || !live;
  $('cut').disabled = false;
  $('cut-label').textContent = copy ? 'फिर से' : 'बिजली चली गई';
  $('cut-english').textContent = copy ? 'Demo: start again, before the power cut' : 'Demo: power fails 11:00 PM to 12:30 AM';
  $('cut').classList.toggle('again', Boolean(copy));
  $('audio').pause();
  $('play').hidden = true;
  $('warn').hidden = true;
  $('source').textContent = '';
  if (!miniMap) $('mapbox').hidden = true;
  if (!live) return showError('सेवा जुड़ी नहीं है', 'This build has no live service (VITE_API_URL is not set).');
  $('big').textContent = '…';
  try {
    const village = view === 'live' ? 'kotputli' : copy || live.copyOf(PRACTICE.village);
    const answer = await live.field(village, $('field').value);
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
    $('warn').hidden = !note;
    $('warn').textContent = note || '';
    $('source').textContent = view === 'live' ? `Open-Meteo forecast for ${answer.night}, planned ${where}` : `${copy ? 'Replanned' : 'Planned'} ${where}`;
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
  $('field').addEventListener('change', show);
  for (const b of document.querySelectorAll('[data-view]')) {
    b.addEventListener('click', () => {
      view = b.dataset.view;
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
