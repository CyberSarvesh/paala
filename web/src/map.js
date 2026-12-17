import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import {
  TERRAIN_TILES, TERRAIN_MAX_ZOOM, TERRAIN_ATTRIBUTION, HEIGHT_EXAGGERATION, TEMP_STOPS, STATUS,
} from './config.js';
import { tempAt, clock } from './state.js';

function centroid(feature) {
  const ring = feature.geometry.coordinates[0].slice(0, -1);
  const x = ring.reduce((s, p) => s + p[0], 0) / ring.length;
  const y = ring.reduce((s, p) => s + p[1], 0) / ring.length;
  return [x, y];
}

function bounds(fc) {
  const b = new maplibregl.LngLatBounds();
  for (const f of fc.features) for (const p of f.geometry.coordinates[0]) b.extend(p);
  return b;
}

const demSource = {
  type: 'raster-dem',
  tiles: [TERRAIN_TILES],
  encoding: 'terrarium',
  tileSize: 256,
  maxzoom: TERRAIN_MAX_ZOOM,
  attribution: TERRAIN_ATTRIBUTION,
};

export function createMap(el, fields, onPick) {
  const map = new maplibregl.Map({
    container: el,
    bounds: bounds(fields),
    fitBoundsOptions: { padding: 60 },
    maxPitch: 75,
    attributionControl: { compact: false },
    style: {
      version: 8,
      sources: {
        terrain: demSource,
        shade: { ...demSource },
        relief: { ...demSource },
        fields: { type: 'geojson', data: { type: 'FeatureCollection', features: [] } },
      },
      sky: {
        'sky-color': '#04070f',
        'horizon-color': '#0f1d38',
        'fog-color': '#08101f',
        'sky-horizon-blend': 0.6,
        'horizon-fog-blend': 0.6,
        'fog-ground-blend': 0.2,
      },
      terrain: { source: 'terrain', exaggeration: HEIGHT_EXAGGERATION },
      layers: [
        { id: 'night', type: 'background', paint: { 'background-color': '#0a1222' } },
        {
          // Village ground is roughly 340 to 385 m; colour makes its few metres of relief readable.
          id: 'relief', type: 'color-relief', source: 'relief',
          paint: {
            'color-relief-color': ['interpolate', ['linear'], ['elevation'],
              340, '#0a1426', 355, '#142a3f', 362, '#24463f', 370, '#4a6b45', 385, '#8a8a58'],
            'color-relief-opacity': 0.85,
          },
        },
        {
          id: 'hillshade', type: 'hillshade', source: 'shade',
          paint: {
            'hillshade-shadow-color': '#02040a',
            'hillshade-highlight-color': '#8fb0e0',
            'hillshade-accent-color': '#0d1a30',
            'hillshade-exaggeration': 1,
          },
        },
        {
          id: 'field-fill', type: 'fill', source: 'fields',
          paint: {
            'fill-color': ['interpolate', ['linear'], ['get', 'temp'], ...TEMP_STOPS.flat()],
            'fill-opacity': 0.9,
          },
        },
        {
          id: 'field-line', type: 'line', source: 'fields',
          paint: {
            'line-color': ['match', ['get', 'status'], ...Object.entries(STATUS).flatMap(([k, v]) => [k, v.color]), '#ffffff'],
            'line-width': ['case', ['get', 'watering'], 5, 2.5],
          },
        },
      ],
    },
  });
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-left');

  const ready = new Promise((resolve) => map.once('load', () => {
    map.easeTo({ pitch: 55, bearing: -20, duration: 1200 });
    resolve();
  }));

  const markers = new Map();
  for (const f of fields.features) {
    const id = f.properties.field_id;
    const node = document.createElement('button');
    node.className = 'marker';
    node.type = 'button';
    node.addEventListener('click', (e) => { e.stopPropagation(); onPick(id); });
    const m = new maplibregl.Marker({ element: node, anchor: 'bottom', offset: [0, -6] })
      .setLngLat(centroid(f)).addTo(map);
    markers.set(id, { marker: m, node, feature: f });
  }
  const popup = new maplibregl.Popup({ closeButton: true, offset: 28, maxWidth: '280px' });

  function update(plan, minute, wateringId) {
    const byId = new Map(plan.fields.map((x) => [x.field_id, x]));
    const features = fields.features.map((f) => {
      const p = byId.get(f.properties.field_id);
      return {
        ...f,
        properties: {
          ...f.properties,
          status: p ? p.status : 'SAFE',
          temp: p ? tempAt(p.temps_c, minute) : 0,
          watering: f.properties.field_id === wateringId,
        },
      };
    });
    const src = map.getSource('fields');
    if (src) src.setData({ type: 'FeatureCollection', features });
    else map.once('load', () => map.getSource('fields').setData({ type: 'FeatureCollection', features }));

    for (const [id, { node }] of markers) {
      const p = byId.get(id);
      if (!p) continue;
      const s = STATUS[p.status];
      const t = tempAt(p.temps_c, minute);
      const extra = p.status === 'SCHEDULED' ? clock(p.start_min) : `${t.toFixed(1)}°C`;
      node.className = `marker st-${p.status}${id === wateringId ? ' watering' : ''}`;
      node.style.setProperty('--c', s.color);
      node.textContent = `${s.symbol} ${id} · ${extra}`;
      node.title = `${id}: ${s.word}, ${t.toFixed(1)}°C at ${clock(minute)}`;
    }
  }

  function focus(id, plan) {
    const entry = markers.get(id);
    if (!entry) return;
    const p = plan.fields.find((x) => x.field_id === id);
    const fp = entry.feature.properties;
    map.easeTo({ center: centroid(entry.feature), zoom: Math.max(map.getZoom(), 16.5), duration: 800 });
    if (!p) return;
    const turn = p.start_min != null ? `${clock(p.start_min)} to ${clock(p.end_min)}` : 'none';
    const div = document.createElement('div');
    div.className = 'pop';
    const rows = [
      ['Field', `${id}, ${fp.farmer}`],
      ['Crop', `${fp.crop}, ${fp.area_m2} m²`],
      ['Status', `${STATUS[p.status].symbol} ${STATUS[p.status].word}`],
      ['Lowest', `${p.tmin_c.toFixed(1)}°C`],
      ['Damage chance', `${Math.round(p.p_damage * 100)}%`],
      ['Pump turn', turn],
    ];
    for (const [k, v] of rows) {
      const r = document.createElement('div');
      const b = document.createElement('b');
      b.textContent = k + ': ';
      r.append(b, v);
      div.append(r);
    }
    const why = document.createElement('p');
    why.textContent = p.why;
    div.append(why);
    popup.setLngLat(centroid(entry.feature)).setDOMContent(div).addTo(map);
  }

  return { map, ready, update, focus };
}
