// The drawing behind the story: a farmer's room, his field and the shared pump. An illustration, not a real place.
// CSS (home.css) changes it for each step through data-beat on the stage.

// Always the same "random" numbers, so the drawing never changes between visits
function dice(seed) {
  let s = seed;
  return () => (s = (s * 16807) % 2147483647) / 2147483647;
}

function stars() {
  const r = dice(7);
  return Array.from({ length: 130 }, () => `<circle cx="${(r() * 1600).toFixed(0)}" cy="${(r() * 560).toFixed(0)}" r="${(0.6 + r() * 1.5).toFixed(1)}" opacity="${(0.25 + r() * 0.6).toFixed(2)}"/>`).join('');
}

// Rows of plants running towards the horizon, nearer ones larger
function field() {
  const r = dice(11);
  const far = { x: 1130, y: 560 };
  let furrows = '';
  let plants = '';
  for (let i = 0; i <= 12; i += 1) {
    const x = 560 + i * 120;
    furrows += `<path d="M${far.x + (x - far.x) * 0.16} ${far.y} L${x - 22} 900 L${x + 22} 900 Z"/>`;
  }
  for (let row = 0; row < 9; row += 1) {
    const k = 0.2 + 0.8 * (row / 8) ** 1.5;
    const y = far.y + 340 * k - 14;
    for (let i = 0; i <= 12; i += 1) {
      const x = far.x + (560 + i * 120 + 60 - far.x) * k;
      if (x < 700 || x > 1640) continue;
      const s = (k * (0.85 + r() * 0.35)).toFixed(2);
      plants += `<use href="#plant" transform="translate(${x.toFixed(0)} ${y.toFixed(0)}) scale(${s})"/>`;
    }
  }
  return { furrows, plants };
}

const straw = [[880, 790, 1], [1010, 806, 1.05], [1255, 792, 1], [1385, 806, 1.05]]
  .map(([x, y, s]) => `<g transform="translate(${x} ${y}) scale(${s})"><path d="M-52 22 Q-40-30 0-34 Q42-30 54 22 Z" fill="#d9a94a"/><path d="M-40 20 L-24-18 M-18 22 L-8-28 M6 22 L8-30 M28 22 L22-22 M44 20 L34-8" stroke="#a8782a" stroke-width="3"/></g>`).join('');

const houses = [[742, 541, 34], [790, 548, 26], [835, 540, 38], [1500, 540, 40], [1556, 548, 28]]
  .map(([x, y, w]) => `<path d="M${x} ${y}h${w}v${564 - y}h-${w}z" fill="#0f1a42"/><rect class="lamp" x="${x + w / 2 - 4}" y="${y + 7}" width="8" height="8" fill="#ffc86b"/>`).join('');

// Standing, wrapped in a shawl
const wrapped = (shawl, trim) => `
  <path d="M-15-8 L-11-72 L13-72 L15-8 Z" fill="#e9e2d0"/><path d="M-20-6h17v7h-20zM4-6h17q4 4 3 7H4z" fill="#3b2418"/>
  <path d="M-30-62 Q-38-140-17-163 Q0-174 18-163 Q38-140 31-62 Q0-50-30-62Z" fill="${shawl}"/>
  <path d="M-30-62 Q0-50 31-62 L31-73 Q0-61-31-73Z" fill="${trim}"/><path d="M-14-160 Q10-128 26-92" stroke="${trim}" stroke-width="4" fill="none" opacity=".7"/>`;

const DEFS = `<defs>
  <radialGradient id="glow"><stop offset="0" stop-color="#ffd889" stop-opacity=".95"/><stop offset=".35" stop-color="#ffb84d" stop-opacity=".35"/><stop offset="1" stop-color="#ffb84d" stop-opacity="0"/></radialGradient>
  <radialGradient id="phoneglow"><stop offset="0" stop-color="#bfe3ff" stop-opacity=".9"/><stop offset="1" stop-color="#5cb8ff" stop-opacity="0"/></radialGradient>
  <linearGradient id="soil" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b2b50"/><stop offset="1" stop-color="#17203b"/></linearGradient>
  <linearGradient id="wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#b86a3c"/><stop offset="1" stop-color="#8d4a2c"/></linearGradient>
  <linearGradient id="beam" x1="0" x2="1"><stop offset="0" stop-color="#ffe9b0" stop-opacity=".75"/><stop offset="1" stop-color="#ffe9b0" stop-opacity="0"/></linearGradient>
  <g id="plant"><path d="M0 4 Q-30-8-34-30 Q-12-28 0 0 Q-10-34 2-48 Q16-30 3 0 Q16-28 36-28 Q30-6 0 4Z"/></g>
</defs>`;

const HOUSE = `<g class="house">
  <path d="M96 806V506L366 452 640 506v300z" fill="url(#wall)"/>
  <path d="M70 512L366 440 666 512l-6 22L366 466 76 534z" fill="#5b2f22"/>
  <path d="M130 788V540h476v248z" fill="#4b2a33"/><path class="warm" d="M130 788V540h476v248z"/>
  <path d="M130 758h476v30H130z" fill="#371f2a"/><path d="M96 806V790h544v16z" fill="#6f3a25"/>
  <g stroke="#f4e3c8" stroke-width="4" fill="none" opacity=".75"><path d="M106 600l8-10 8 10-8 10zM106 640l8-10 8 10-8 10zM106 680l8-10 8 10-8 10z"/><path d="M614 600l8-10 8 10-8 10zM614 640l8-10 8 10-8 10zM614 680l8-10 8 10-8 10z"/></g>
  <path d="M498 576h74v78h-74z" fill="#0d1638"/><path d="M535 576v78M498 615h74" stroke="#7a4630" stroke-width="5"/><path d="M494 572h82v86h-82z" fill="none" stroke="#7a4630" stroke-width="8"/>
  <path d="M176 572h50v60h-50z" fill="#eaf1fb"/><path d="M176 572h50v14h-50z" fill="#ff5a4d"/><path d="M184 598h34M184 608h34M184 618h22" stroke="#8fa0d8" stroke-width="3"/>
  <path d="M252 586h70" stroke="#2b1820" stroke-width="5"/>
  <g class="pegs"><path d="M262 588 q-12 52 4 84 q16 4 22-2 q10-44-4-82z" fill="#b5274f"/><path d="M264 662 q14 6 24 0" stroke="#ffc53d" stroke-width="5" fill="none"/><path d="M296 590 q-4 22 18 22 q20-2 14-22 q-14-14-32 0z" fill="#ffc53d"/></g>
  <path d="M420 540v26" stroke="#1d1018" stroke-width="3"/><circle class="lamp" cx="420" cy="574" r="150" fill="url(#glow)"/><circle class="lamp" cx="420" cy="574" r="9" fill="#fff3cf"/><circle class="bulb-off" cx="420" cy="574" r="9" fill="#75606a"/>
  <path d="M196 776v-72M496 776v-60" stroke="#2c171a" stroke-width="11" stroke-linecap="round"/><path d="M190 728h312" stroke="#7a4630" stroke-width="11" stroke-linecap="round"/>
  <path d="M204 724 q4-22 30-22 h28 q12 8 6 22z" fill="#f4e3c8"/>
  <g class="sleeper"><circle cx="246" cy="696" r="20" fill="#8a5634"/><path d="M226 694 q0-22 22-22 q8 0 12 4 q-14 4-18 22z" fill="#d9dbe4"/><path d="M256 692h7M252 706 q6 3 11 0" stroke="#3a2016" stroke-width="2.5" fill="none" stroke-linecap="round"/><path d="M250 702q8-3 13 1" stroke="#e8e8e8" stroke-width="4" fill="none"/>
    <g class="quilt"><path d="M256 726 Q262 676 314 672 Q398 664 440 690 Q486 688 498 726Z" fill="#b5274f"/><path d="M286 726 Q292 684 322 671M330 726 Q336 680 362 668M374 726 Q380 682 404 672M418 726 Q424 694 440 690M458 726 Q462 704 470 696" stroke="#ffc53d" stroke-width="5" fill="none"/><g fill="#eaf1fb"><circle cx="310" cy="702" r="4"/><circle cx="354" cy="698" r="4"/><circle cx="398" cy="700" r="4"/><circle cx="440" cy="708" r="4"/></g></g>
    <g class="zzz" fill="#eaf1fb" font-weight="700"><text x="270" y="660" font-size="22">z</text><text x="288" y="636" font-size="28">z</text><text x="310" y="606" font-size="34">z</text></g></g>
  <g class="emptybed"><path d="M256 726 q10-34 60-30 q30-20 70 2 q60-6 90 28z" fill="#b5274f"/><path d="M300 724 q4-20 26-28M366 724 q2-18 18-26M430 724 q0-14 12-20" stroke="#ffc53d" stroke-width="5" fill="none"/></g>
  <path d="M534 776v-52M574 776v-52" stroke="#2c171a" stroke-width="7"/><path d="M526 724h56" stroke="#7a4630" stroke-width="10" stroke-linecap="round"/>
  <circle class="ring" cx="554" cy="700" r="72" fill="url(#phoneglow)"/><g class="handset"><rect x="543" y="684" width="22" height="36" rx="4" fill="#0d1638"/><rect x="546" y="688" width="16" height="27" rx="1.5" fill="#bfe3ff"/></g>
</g>`;

const PUMP = `<path d="M1394 636V536l62-30 62 30v100z" fill="#3a4a8c"/><path d="M1384 540l72-36 72 36-6 9-66-32-66 32z" fill="#22306a"/><path d="M1436 636v-62h40v62z" fill="#0d1638"/><path d="M1396 600h-18v20" stroke="#8fa0d8" stroke-width="9" fill="none"/>
  <circle class="lamp" cx="1456" cy="556" r="78" fill="url(#glow)"/><circle class="lamp" cx="1456" cy="556" r="6" fill="#fff3cf"/><circle class="bulb-off" cx="1456" cy="556" r="6" fill="#5a6494"/>`;

const GHOST = `<g class="ghost"><g transform="translate(1290 742)"><g class="shiver">${wrapped('none', 'none')}<circle cy="-182" r="21"/><path d="M-21-187 Q-2-222 22-189"/></g><g class="breath"><circle cx="34" cy="-178" r="5"/><circle cx="50" cy="-186" r="8"/></g></g></g>`;

const STANDING = `<g class="standing"><g transform="translate(1030 790) scale(1.15)"><path class="torch" d="M26-100 L260-30 L240 24Z" fill="url(#beam)"/>${wrapped('#b5274f', '#ffc53d')}<circle cy="-182" r="19" fill="#8a5634"/><path d="M-24-186 Q-22-214 2-214 Q28-212 23-184 Q0-198-24-186Z" fill="#ffc53d"/><path d="M-22-190 Q2-206 24-192M-18-198 Q4-212 22-200" stroke="#d98a12" stroke-width="3" fill="none"/><path d="M-9-172 Q0-166 10-172" stroke="#e8e8e8" stroke-width="5" stroke-linecap="round" fill="none"/><rect x="20" y="-106" width="14" height="8" rx="2" fill="#dfe6f7"/></g></g>`;

// Sita, her head covered, carrying straw to her plants
const SITA = `<g class="sita"><g transform="translate(1108 772) scale(1.08)"><path d="M-30 0 L-18-78 H18 L32 0 Z" fill="#e0662f"/><path d="M-31-4 L-29-14 H31 L32-4Z" fill="#ffd36b"/><circle cy="-166" r="18" fill="#9a6240"/><path d="M-28-58 Q-36-128-20-168 Q-14-196 4-194 Q24-190 22-160 Q17-178 2-178 Q-10-176-8-152 Q-2-138 14-138 Q32-120 28-58 Q0-46-28-58Z" fill="#1f9486"/><path d="M-27-160 Q-18-197 5-194 Q25-190 22-160" stroke="#ffd36b" stroke-width="4" fill="none"/><path d="M4-118 Q34-112 52-96" stroke="#9a6240" stroke-width="9" stroke-linecap="round" fill="none"/><path d="M34-118 Q62-132 88-108 Q80-78 50-82 Q32-92 34-118Z" fill="#d9a94a"/><path d="M42-112 L74-90M52-120 L82-100M42-98 L62-84" stroke="#a8782a" stroke-width="3"/></g></g>`;

const CHANNEL = 'M1392 618 C1300 640 1250 650 1160 690 S960 800 900 900';

export function drawScene(sky, ground) {
  sky.innerHTML = `<g fill="#eaf1fb">${stars()}</g>
    <g class="moon"><circle r="78" fill="#eaf1fb" opacity=".07"/><circle r="33" fill="#f3f1df"/><circle cx="-9" cy="-7" r="6" fill="#d9d6c2"/><circle cx="11" cy="9" r="8" fill="#dfdccb"/></g>`;
  const { furrows, plants } = field();
  ground.innerHTML = `${DEFS}
    <path class="hills" d="M0 560 Q200 520 420 545 T900 540 T1300 546 T1600 530 V600 H0Z" fill="#101b45"/>
    <g fill="#0f1a42"><path d="M660 560v-44h6v44z"/><ellipse cx="663" cy="505" rx="34" ry="20"/><path d="M1245 558v-40h5v40z"/><ellipse cx="1248" cy="508" rx="30" ry="17"/></g>
    ${houses}
    <path d="M0 560H1600V900H0Z" fill="url(#soil)"/><path class="daylight" d="M0 560H1600V900H0Z"/>
    <g fill="#111a35" opacity=".75">${furrows}</g>
    <path class="water channel" pathLength="1" d="${CHANNEL}"/><path class="water shine" pathLength="1" d="${CHANNEL}"/>
    <g class="plants">${plants}</g><g class="straw">${straw}</g>
    ${PUMP}${SITA}${GHOST}${STANDING}${HOUSE}`;
}
