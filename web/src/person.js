// One farmer's night, worked out from the plans before and after the power cut.
// Every time and number the front page says comes from here. No DOM, so it can be tested.
import { tempAt, HORIZON_MIN } from './state.js';
import { damageChance, outages } from './night.js';

export const WAKE_LEAD_MIN = 15; // ASSUMPTION: long enough to dress and walk to the field
export const BEATS = ['question', 'evening', 'cut', 'news', 'turn', 'other', 'morning'];

// Minutes after 18:00 as people say it: 12:19 AM
export function clock12(minute) {
  const total = (18 * 60 + Math.round(minute)) % 1440;
  const hour = Math.floor(total / 60);
  return `${hour % 12 || 12}:${String(total % 60).padStart(2, '0')} ${hour < 12 ? 'AM' : 'PM'}`;
}

export const wakeMinute = (field) => (field.status === 'SCHEDULED' ? Math.max(0, field.start_min - WAKE_LEAD_MIN) : null);

// When the alarm should ring. The night starts at 18:00 in India on the plan's date, whatever the phone is set to.
export function wakeTime(night, field) {
  const minute = wakeMinute(field);
  return minute === null ? null : new Date(Date.parse(`${night}T18:00:00+05:30`) + minute * 60e3);
}

// What a set alarm does with a newer plan: 'move' follows it, 'lost' wakes the farmer now so they can cover the crop
export function alarmChange(had, now) {
  if (now.status === 'COVER') return 'lost';
  return wakeMinute(now) === wakeMinute(had) ? 'keep' : 'move';
}

const find = (plan, id) => plan.fields.find((f) => f.field_id === id);

export function personNight(id, crop, before, after) {
  const was = find(before, id);
  const now = find(after, id);
  const [cutStart, cutEnd] = outages(after)[0];
  const moved = was.start_min != null && now.start_min != null && now.start_min > was.start_min;
  const waiting = moved ? tempAt(was.temps_c, (was.start_min + now.start_min) / 2) : null;
  return {
    id,
    cutStart,
    cutEnd,
    was,
    now,
    moved,
    lost: was.start_min != null && now.start_min == null,
    spared: moved ? now.start_min - was.start_min : 0, // minutes he would have waited beside the pump
    waiting,
    dryAtOldTurn: was.start_min != null && was.start_min >= cutStart && was.start_min < cutEnd,
    dry: now.p_damage,
    wet: damageChance(crop, now.tmin_c, { watered: true }),
  };
}

// The farmer the story follows second: the one with most at stake among those who lost their turn
export function whoLost(before, after) {
  const lost = before.fields.filter((f) => f.start_min != null && find(after, f.field_id).start_min == null);
  return lost.sort((a, b) => b.benefit_inr - a.benefit_inr)[0]?.field_id ?? null;
}

export function beatMinute(beat, one) {
  return { question: 0, evening: 0, cut: one.cutStart, news: one.cutStart, turn: one.now.start_min, other: one.cutStart, morning: HORIZON_MIN }[beat];
}
