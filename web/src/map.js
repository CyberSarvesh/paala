import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { STATUS, NAMES_ZOOM } from './config.js';
import { baseStyle, addFieldLayers, fieldFeatures, centroid, bounds } from './basemap.js';
import { tempAt, clock } from './state.js';
import { drops } from './story.js';

const name = (p) => String(p.farmer || p.field_id).replace(' (fictional)', '');

function newMap(el, fields, options) {
  const map = new maplibregl.Map({
    container: el,
    style: baseStyle(import.meta.env.VITE_MAP_KEY),
    bounds: bounds(fields),
    maxZoom: 19,
    dragRotate: false,
    pitchWithRotate: false,
    attributionControl: { compact: true },
    ...options,
  });
  const ready = new Promise((resolve) => map.once('style.load', () => { // do not wait for the photo: plots show first
    addFieldLayers(map);
    if (fields.pump_lonlat) {
      const pump = document.createElement('div');
      pump.className = 'pump';
      pump.textContent = '💧 Pump (assumed)';
      new maplibregl.Marker({ element: pump, offset: [0, -24] }) // above the pump, clear of plot labels.setLngLat(fields.pump_lonlat).addTo(map);
    }
    resolve();
  }));
  return { map, ready };
}

export function createMap(el, fields, onPick) {
  const { map, ready } = newMap(el, fields, { fitBoundsOptions: { padding: 40 } });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left');

  const markers = new Map();
  for (const f of fields.features) {
    const id = f.properties.field_id;
    const node = document.createElement('button');
    node.className = 'marker';
    node.type = 'button';
    node.addEventListener('click', (e) => { e.stopPropagation(); onPick(id); });
    const m = new maplibregl.Marker({ element: node }).setLngLat(centroid(f)).addTo(map);
    markers.set(id, { marker: m, node, feature: f });
  }
  // zoomed out, only pump turns are named so the plots stay visible; the rest are dots
  const names = () => el.classList.toggle('far', map.getZoom() < NAMES_ZOOM);
  map.on('zoom', names);
  names();
  const popup = new maplibregl.Popup({ closeButton: true, offset: 16, maxWidth: '280px' });

  function update(plan, minute, wateringId) {
    ready.then(() => map.getSource('fields').setData(fieldFeatures(fields, plan, { watering: wateringId })));
    const byId = new Map(plan.fields.map((x) => [x.field_id, x]));
    for (const [id, { node, feature }] of markers) {
      const p = byId.get(id);
      if (!p) continue;
      const s = STATUS[p.status];
      const who = name(feature.properties);
      // add and remove only our own classes: MapLibre's class is what keeps the label on its field
      node.classList.remove('st-SAFE', 'st-SCHEDULED', 'st-COVER', 'st-DONE');
      node.classList.add(`st-${p.status}`);
      node.classList.toggle('watering', id === wateringId);
      node.style.setProperty('--c', s.color);
      node.textContent = p.status === 'SCHEDULED' ? `${s.symbol} ${who} ${clock(p.start_min)}` : `${s.symbol} ${who}`;
      node.title = `${who}'s field: ${s.word}, about ${tempAt(p.temps_c, minute).toFixed(1)}°C at ${clock(minute)}`;
    }
  }

  function focus(id, plan) {
    const entry = markers.get(id);
    if (!entry) return;
    const p = plan.fields.find((x) => x.field_id === id);
    const fp = entry.feature.properties;
    map.easeTo({ center: centroid(entry.feature), zoom: Math.max(map.getZoom(), 17.5), duration: 800 });
    if (!p) return;
    const turn = p.start_min != null ? `${clock(p.start_min)} to ${clock(p.end_min)}` : 'none';
    const div = document.createElement('div');
    div.className = 'pop';
    const rows = [
      ['Farmer', `${name(fp)} (${id})`],
      ['Crop', `${fp.crop}, ${fp.area_m2} m²`],
      ['Tonight', `${STATUS[p.status].symbol} ${STATUS[p.status].word}`],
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

  // the water line and its drops, used by "Watch the night"
  const nothing = { type: 'FeatureCollection', features: [] };
  ready.then(() => {
    map.addSource('water-line', { type: 'geojson', data: nothing });
    map.addSource('water-drops', { type: 'geojson', data: nothing });
    map.addLayer({ id: 'water-line', type: 'line', source: 'water-line', paint: { 'line-color': '#4fc3ff', 'line-width': 4, 'line-opacity': 0.8 } });
    map.addLayer({ id: 'water-drops', type: 'circle', source: 'water-drops', paint: { 'circle-color': '#e8f8ff', 'circle-radius': 5, 'circle-stroke-color': '#1f8fe0', 'circle-stroke-width': 2 } });
  });

  function water(id, phase) {
    if (!map.getSource('water-line')) return;
    const to = id ? centroid(markers.get(id).feature) : null;
    map.getSource('water-line').setData(to ? { type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [fields.pump_lonlat, to] } } : nothing);
    map.getSource('water-drops').setData(drops(fields.pump_lonlat, to, phase));
  }

  // a tilted camera for the story, straight down otherwise
  function tilt(on) {
    const view = map.cameraForBounds(bounds(fields), { padding: 40 });
    map.easeTo({ ...view, pitch: on ? 52 : 0, bearing: on ? -18 : 0, zoom: view.zoom + (on ? 0.35 : 0), duration: 2500 });
  }

  return { map, ready, update, focus, water, tilt };
}

// The farmer page: their own plot among the neighbours'. Still, so the page scrolls normally.
export function createMiniMap(el, fields) {
  const { map, ready } = newMap(el, fields, { interactive: false, fitBoundsOptions: { padding: 12 } });
  return {
    async update(plan, mine) {
      await ready;
      map.getSource('fields').setData(fieldFeatures(fields, plan, { mine }));
    },
  };
}
