// The satellite photo and the field layer shared by both pages. No map library here, so it can be tested.
import { STATUS, AWS_REGION, ESRI_TILES, ESRI_ATTRIBUTION, PHOTO_MAX_ZOOM } from './config.js';

export function baseStyle(key) {
  if (key) return `https://maps.geo.${AWS_REGION}.amazonaws.com/v2/styles/Satellite/descriptor?key=${key}`;
  return {
    version: 8,
    sources: { photo: { type: 'raster', tiles: [ESRI_TILES], tileSize: 256, maxzoom: PHOTO_MAX_ZOOM, attribution: ESRI_ATTRIBUTION } },
    layers: [{ id: 'photo', type: 'raster', source: 'photo' }],
  };
}

export function fieldFeatures(fields, plan, { watering = null, mine = null } = {}) {
  const byId = new Map((plan?.fields || []).map((x) => [x.field_id, x]));
  return {
    type: 'FeatureCollection',
    features: fields.features.map((f) => {
      const id = f.properties.field_id;
      return { ...f, properties: { ...f.properties, status: byId.get(id)?.status || 'SAFE', watering: id === watering, mine: id === mine } };
    }),
  };
}

// Colour says what to do tonight. Never a temperature: differences between plots are not measured.
const colour = ['match', ['get', 'status'], ...Object.entries(STATUS).flatMap(([k, v]) => [k, v.color]), '#ffffff'];

// How dark the photo is at a minute of the night, so the plots stand out and midnight looks like midnight.
export const NIGHT_COLOR = '#0a1340';
export function nightShade(minute, powerOff = false) {
  if (powerOff) return 0.84;
  const deep = Math.min(1, minute / 240, (750 - minute) / 120); // full dark from 22:00 until dawn nears
  return 0.3 + 0.28 * Math.max(0, deep);
}

export const shortName = (p) => String(p.farmer || p.field_id).replace(' (fictional)', '');

export function addFieldLayers(map) {
  map.addSource('fields', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  map.addLayer({
    id: 'field-fill', type: 'fill', source: 'fields',
    paint: { 'fill-color': colour, 'fill-opacity': ['case', ['any', ['get', 'watering'], ['get', 'mine']], 0.75, ['==', ['get', 'status'], 'SAFE'], 0.14, ['==', ['get', 'status'], 'COVER'], 0.3, 0.5] },
  });
  map.addLayer({
    id: 'field-line', type: 'line', source: 'fields',
    paint: { 'line-color': ['case', ['any', ['get', 'mine'], ['get', 'watering']], '#ffffff', colour], 'line-width': ['case', ['any', ['get', 'watering'], ['get', 'mine']], 4, 2] },
  });
}

export function centroid(feature) {
  const ring = feature.geometry.coordinates[0].slice(0, -1);
  return [0, 1].map((i) => ring.reduce((s, p) => s + p[i], 0) / ring.length);
}

export function bounds(fields) {
  const all = fields.features.flatMap((f) => f.geometry.coordinates[0]);
  const xs = all.map((p) => p[0]);
  const ys = all.map((p) => p[1]);
  return [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]];
}
