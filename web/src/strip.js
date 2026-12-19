// The night strip: temperature, pump turns and power on one timeline from 18:00 to 06:30.
import { HORIZON_MIN, clock, tempAt } from './state.js';
import { DAMAGE, villageTemps, outages, turns, curvePath } from './night.js';

const TOP_C = 11; // the same scale for every night, so a colder night sits visibly lower
const BOTTOM_C = -5;
const yOf = (c) => ((TOP_C - c) / (TOP_C - BOTTOM_C)) * 100;
const pct = (min) => `${(min / HORIZON_MIN) * 100}%`;

const $ = (id) => document.getElementById(id);

// names: field_id -> short farmer name
export function createStrip({ names, onPick, onMinute }) {
  const lane = $('lane');
  const blocks = new Map(); // kept between plans, so a moved turn slides instead of jumping

  $('zero').style.top = `${yOf(0)}%`;
  $('damage').style.top = `${yOf(DAMAGE.tcrit_c.potato)}%`;
  $('damage').style.height = `${yOf(DAMAGE.tcrit_c.mustard) - yOf(DAMAGE.tcrit_c.potato)}%`;
  $('freezing').setAttribute('height', String(100 - yOf(0)));
  $('freezing').setAttribute('y', String(yOf(0)));
  $('slider').addEventListener('input', (e) => onMinute(Number(e.target.value)));

  function block(b) {
    let node = blocks.get(b.key);
    if (!node) {
      node = document.createElement('button');
      node.type = 'button';
      node.className = 'block';
      node.append(Object.assign(document.createElement('i'), { className: 'fill' }), document.createElement('span'));
      node.addEventListener('click', () => onPick(b.field_id));
      blocks.set(b.key, node);
      lane.append(node);
    }
    return node;
  }

  // before: the plan in force until the power cut, shown as faint outlines once turns have moved
  function setPlan(plan, before = null) {
    const temps = villageTemps(plan);
    const line = curvePath(temps, yOf);
    $('curve').setAttribute('d', line);
    $('ice').setAttribute('d', `${line}L${HORIZON_MIN},0L0,0Z`);

    const now = turns(plan, before);
    for (const [key, node] of blocks) {
      if (!now.some((b) => b.key === key)) {
        node.remove();
        blocks.delete(key);
      }
    }
    for (const b of now) {
      const node = block(b);
      const label = `${names.get(b.field_id)}, ${b.part ? 'part watered' : 'turn'} ${clock(b.start)} to ${clock(b.end)}`;
      node.style.left = pct(b.start);
      node.style.width = pct(b.end - b.start);
      node.classList.toggle('part', b.part);
      node.lastChild.textContent = names.get(b.field_id);
      node.title = label;
      node.setAttribute('aria-label', label);
      node.dataset.start = b.start;
      node.dataset.end = b.end;
    }
    $('lane-empty').hidden = now.length > 0;

    const old = $('lane-old');
    old.replaceChildren();
    old.parentElement.classList.toggle('moved', Boolean(before));
    for (const b of before ? turns(before) : []) {
      const ghost = document.createElement('span');
      ghost.style.left = pct(b.start);
      ghost.style.width = pct(b.end - b.start);
      ghost.textContent = names.get(b.field_id);
      old.append(ghost);
    }
    if (before) old.append(Object.assign(document.createElement('span'), { className: 'tag', textContent: 'before the cut' }));
  }

  // The cut is shown on its own, because in "Watch the night" the power fails before the plan changes.
  function setOutage(times) {
    const gap = $('gap');
    gap.hidden = !times;
    if (!times) return;
    gap.style.left = pct(times[0]);
    gap.style.width = pct(times[1] - times[0]);
    $('gap-label').textContent = `Power off ${clock(times[0])} to ${clock(times[1])}`;
  }

  function setMinute(plan, minute, { powered, watering }) {
    $('slider').value = String(minute);
    $('slider').setAttribute('aria-valuetext', clock(minute));
    $('head').style.left = pct(minute);
    const temp = tempAt(villageTemps(plan), minute);
    $('dot').style.top = `calc(var(--sky) * ${yOf(temp) / 100})`;
    $('clock').textContent = clock(minute);
    $('village-temp').textContent = `Village ${temp.toFixed(1).replace('-', '−')}°C`;
    $('power').textContent = powered ? 'Power on' : 'Power off';
    $('power').classList.toggle('off', !powered);
    for (const node of blocks.values()) {
      const [start, end] = [Number(node.dataset.start), Number(node.dataset.end)];
      node.firstChild.style.transform = `scaleX(${Math.max(0, Math.min(1, (minute - start) / (end - start)))})`;
      node.classList.toggle('now', Boolean(watering) && minute >= start && minute < end);
    }
  }

  return { setPlan, setOutage, setMinute, outageOf: (plan) => outages(plan)[0] ?? null };
}
