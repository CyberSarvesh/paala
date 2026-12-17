// Display constants for the control room. None of them change a plan number.
// All are ASSUMPTION; listed in crew/reports/WO-06.md for config/assumptions.yaml.

// AWS Open Data Terrain Tiles (Mapzen / Tilezen), terrarium encoding, max zoom 15
export const TERRAIN_TILES = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png';
export const TERRAIN_MAX_ZOOM = 15;
export const TERRAIN_ATTRIBUTION =
  '<a href="https://registry.opendata.aws/terrain-tiles/">Terrain Tiles</a> on AWS Open Data ' +
  '(<a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md">Mapzen, SRTM, GMTED2010, ETOPO1 and others</a>)';

// ASSUMPTION: relief between fields is about 15 m, so it is exaggerated to be visible
export const HEIGHT_EXAGGERATION = 4;

// ASSUMPTION: colour stops for field temperature at the slider time, degC
export const TEMP_STOPS = [
  [-4, '#c04cff'],
  [-2, '#7a5cff'],
  [0, '#3d8bff'],
  [3, '#2fb8c9'],
  [8, '#28566e'],
];

// Status style. Every status also has a symbol and a word, so colour is never the only signal.
export const STATUS = {
  SAFE: { color: '#9fb3c8', symbol: '○', word: 'Safe' },
  SCHEDULED: { color: '#4cd97b', symbol: '▶', word: 'Pump turn' },
  COVER: { color: '#ffb347', symbol: '▲', word: 'Cover crop' },
  DONE: { color: '#5ce0e6', symbol: '✓', word: 'Watered' },
};

export const FROST_REPORT_URL =
  'https://scroll.in/video/1041976/watch-frost-on-crops-ice-in-pipes-as-temperature-drops-below-freezing-point-in-rajasthan';

export const PLAY_STEP_MIN = 5; // ASSUMPTION: slider step and play speed, 5 min per tick
export const PLAY_TICK_MS = 120;
