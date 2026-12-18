// What the farmer page shows. No DOM here, so it can be tested.

export function clockHi(minute) {
  const total = 18 * 60 + minute;
  const hour = Math.floor(total / 60) % 24;
  const part = hour >= 17 && hour < 20 ? 'शाम' : hour >= 4 && hour < 12 ? 'सुबह' : 'रात';
  return `${part} ${hour % 12 || 12}:${String(total % 60).padStart(2, '0')}`;
}

export function headline(field) {
  switch (field.status) {
    case 'SCHEDULED':
      return { big: `आपकी बारी ${clockHi(field.start_min)} बजे`, english: 'You have a pump turn', tone: 'turn' };
    case 'COVER':
      return { big: 'फसल ढक दीजिए', english: 'No pump turn in time: cover the crop', tone: 'cover' };
    case 'DONE':
      return { big: 'पानी लग चुका है', english: 'Already watered', tone: 'done' };
    default:
      return { big: 'आज खतरा कम है', english: 'Low risk tonight', tone: 'safe' };
  }
}

// The night a moment belongs to in India; before noon counts as the previous night (backend/paala_api/clock.py).
export function nightOf(now) {
  return new Date(now.getTime() + (5.5 - 12) * 3600e3).toISOString().slice(0, 10);
}

// null when this answer really is tonight's live forecast, otherwise what to warn.
export function liveNote(answer, now = new Date()) {
  if (answer.mode !== 'live') return 'यह आज का पूर्वानुमान नहीं है। This is not a live forecast.';
  if (answer.night !== nightOf(now)) {
    return `आज का पूर्वानुमान अभी नहीं आया। Tonight's forecast is not in yet; this one is from ${answer.night}.`;
  }
  if (answer.stale) return 'नया पूर्वानुमान नहीं मिल सका। The latest forecast update failed; this is an older one.';
  return null;
}
