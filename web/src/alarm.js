// The sound and the screen lock behind "wake me". A web page can only ring while it is open,
// so the page says so and keeps the screen on while an alarm is set.
let audio = null;
let ringing = null;
let lock = null;

// Phones allow sound later only if it was started during a tap, so this runs when the farmer presses the button
export function unlockSound() {
  audio ||= new AudioContext();
  audio.resume();
}

export async function keepScreenOn(on) {
  if (!on) {
    await lock?.release().catch(() => {});
    lock = null;
    return;
  }
  try {
    lock = await navigator.wakeLock.request('screen');
  } catch {
    lock = null; // not offered by this phone, or the battery is low
  }
}

function bell(at, pitch) {
  const tone = audio.createOscillator();
  const volume = audio.createGain();
  tone.type = 'triangle';
  tone.frequency.value = pitch;
  volume.gain.setValueAtTime(0.0001, at);
  volume.gain.exponentialRampToValueAtTime(0.5, at + 0.02);
  volume.gain.exponentialRampToValueAtTime(0.0001, at + 0.7);
  tone.connect(volume).connect(audio.destination);
  tone.start(at);
  tone.stop(at + 0.75);
}

export function ring() {
  if (ringing) return;
  unlockSound();
  const strike = () => {
    const t = audio.currentTime + 0.05;
    [880, 1175, 880, 1175].forEach((pitch, i) => bell(t + i * 0.22, pitch));
    navigator.vibrate?.([300, 120, 300]);
  };
  strike();
  ringing = setInterval(strike, 1800);
}

export function hush() {
  clearInterval(ringing);
  ringing = null;
  navigator.vibrate?.(0);
}
