// Display constants for the control room. None of them change a plan number.
// All are ASSUMPTION; listed in crew/reports/WO-06.md for config/assumptions.yaml.

// Satellite photo. Amazon Location when the build has VITE_MAP_KEY, otherwise Esri World Imagery.
export const AWS_REGION = 'ap-south-1';
export const ESRI_TILES = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
export const ESRI_ATTRIBUTION = 'Imagery: Esri, Maxar, Earthstar Geographics';
export const PHOTO_MAX_ZOOM = 18; // ASSUMPTION: sharpest level with imagery at the village

export const NAMES_ZOOM = 17.6; // ASSUMPTION: below this zoom, only pump turns are labelled

// Status style. Every status also has a symbol and a word, so colour is never the only signal.
export const STATUS = {
  SAFE: { color: '#9fb3c8', symbol: '○', word: 'Low risk' },
  SCHEDULED: { color: '#4cd97b', symbol: '▶', word: 'Gets water' },
  COVER: { color: '#ffb347', symbol: '▲', word: 'Cover the crop' },
  DONE: { color: '#5ce0e6', symbol: '✓', word: 'Watered' },
};

export const FROST_REPORT_URL =
  'https://scroll.in/video/1041976/watch-frost-on-crops-ice-in-pipes-as-temperature-drops-below-freezing-point-in-rajasthan';

export const PLAY_STEP_MIN = 5; // ASSUMPTION: slider step and play speed, 5 min per tick
export const PLAY_TICK_MS = 120;
