import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { STATUS, NAMES_ZOOM } from './config.js';
import { baseStyle, addFieldLayers, fieldFeatures, centroid, bounds, shortName, nightShade, NIGHT_COLOR } from './basemap.js';
import { tempAt, clock } from './state.js';
import { DAMAGE, damageChance } from './night.js';
import { drops } from './story.js';

const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function newMap(node, fields, { shade, ...options }) {
  const map = new maplibregl.Map({
    container: node,
    style: baseStyle(import.meta.env.VITE_MAP_KEY),
    bounds: bounds(fields),
    maxZoom: 19,
    dragRotate: false,
    pitchWithRotate: false,
    attributionControl: { compact: true },
    ...options,
  });
  const ready = new Promise((resolve) => map.once('style.load', () => { // do not wait for the photo: plots show first
    map.addLayer({ id: 'shade', type: 'background', paint: { 'background-color': NIGHT_COLOR, 'background-opacity': shade } });
    addFieldLayers(map);
    if (fields.pump_lonlat) {
      // above the pump's spot, clear of plot labels
      new maplibregl.Marker({ element: el('div', 'pump', 'Pump (assumed)'), offset: [0, -24] }).setLngLat(fields.pump_lonlat).addTo(map);
    }
    resolve();
  }));
  return { map, ready };
}

const degrees = (c) => `${c.toFixed(1).replace('-', '−')}°C`;

// Why this plot: the chance of damage without and with water, and the decision that follows
function whyCard(id, props, p) {
  const card = el('div', 'why');
  const crop = props.crop[0].toUpperCase() + props.crop.slice(1);
  card.append(el('h4', null, `${shortName(props)}'s ${props.crop}, ${props.area_m2.toLocaleString('en-IN')} m²`));
  const times = p.start_min != null ? `${clock(p.start_min)} to ${clock(p.end_min)}` : '';
  const decision = {
    SCHEDULED: `Gets water ${times}`,
    DONE: `Watered ${times}`,
    COVER: 'No pump turn: cover the crop',
    SAFE: 'Low risk: nothing to do tonight',
  }[p.status];
  card.append(el('div', 'decision', `${STATUS[p.status].symbol} ${decision}`));

  const wet = damageChance(props.crop, p.tmin_c, { watered: true });
  if (wet !== null) {
    const odds = el('div', 'odds');
    for (const [label, chance, cls] of [['Damage chance, dry', p.p_damage, ''], ['Watered in time', wet, 'wet']]) {
      const bar = el('i', cls);
      const share = `${Math.round(chance * 100)}%`;
      bar.style.setProperty('--p', share);
      odds.append(el('span', null, label), bar, el('b', null, share));
    }
    card.append(odds);
    card.append(el('p', null, `This plot falls to about ${degrees(p.tmin_c)}. ${crop}'s damage point is ${degrees(DAMAGE.tcrit_c[props.crop])}. We assume water warms a field by ${DAMAGE.gain_c}°C.`));
  }
  if (p.status === 'COVER') card.append(el('p', null, `${p.why}.`));
  return card;
}

export function createMap(node, fields, onPick) {
  const { map, ready } = newMap(node, fields, { shade: nightShade(0), fitBoundsOptions: { padding: 40 } });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left');

  const markers = new Map();
  for (const f of fields.features) {
    const id = f.properties.field_id;
    const label = el('button', 'marker');
    label.type = 'button';
    label.append(el('i'), el('span'));
    label.addEventListener('click', (e) => { e.stopPropagation(); onPick(id); });
    const m = new maplibregl.Marker({ element: label }).setLngLat(centroid(f)).addTo(map);
    markers.set(id, { marker: m, node: label, feature: f });
  }
  ready.then(() => {
    map.on('click', 'field-fill', (e) => onPick(e.features[0].properties.field_id));
    map.on('mouseenter', 'field-fill', () => (map.getCanvas().style.cursor = 'pointer'));
    map.on('mouseleave', 'field-fill', () => (map.getCanvas().style.cursor = ''));
  });
  // zoomed out, only pump turns are named so the plots stay visible; the rest show their symbol
  const names = () => node.classList.toggle('far', map.getZoom() < NAMES_ZOOM);
  map.on('zoom', names);
  names();
  const popup = new maplibregl.Popup({ closeButton: true, anchor: 'bottom', offset: 18, maxWidth: '330px' });

  function update(plan, minute, wateringId) {
    ready.then(() => map.getSource('fields').setData(fieldFeatures(fields, plan, { watering: wateringId })));
    const byId = new Map(plan.fields.map((x) => [x.field_id, x]));
    for (const [id, { node: label, feature }] of markers) {
      const p = byId.get(id);
      if (!p) continue;
      const s = STATUS[p.status];
      const who = shortName(feature.properties);
      // add and remove only our own classes: MapLibre's class is what keeps the label on its field
      label.classList.remove('st-SAFE', 'st-SCHEDULED', 'st-COVER', 'st-DONE');
      label.classList.add(`st-${p.status}`);
      label.classList.toggle('watering', id === wateringId);
      label.style.setProperty('--c', s.color);
      label.firstChild.textContent = s.symbol;
      label.lastChild.textContent = p.status === 'SCHEDULED' && id !== wateringId ? `${who} ${clock(p.start_min)}` : who;
      label.title = `${who}'s field: ${s.word}, about ${tempAt(p.temps_c, minute).toFixed(1)}°C at ${clock(minute)}`;
      label.setAttribute('aria-label', label.title);
    }
  }

  // the photo darkens through the night, and goes almost black while the power is off
  function shade(minute, powerOff) {
    ready.then(() => map.setPaintProperty('shade', 'background-opacity', nightShade(minute, powerOff)));
  }

  function focus(id, plan) {
    const entry = markers.get(id);
    const p = entry && plan.fields.find((x) => x.field_id === id);
    if (!p) return;
    const below = Math.max(0, Math.min(node.clientHeight / 2 - 40, 150)); // the plot sits low, so the card above it fits
    map.easeTo({ center: centroid(entry.feature), offset: [0, below], zoom: Math.max(map.getZoom(), 17.5), duration: calm() ? 0 : 800 });
    popup.setLngLat(centroid(entry.feature)).setDOMContent(whyCard(id, entry.feature.properties, p)).addTo(map);
  }

  // the water line and its drops, used by "Watch the night"
  const nothing = { type: 'FeatureCollection', features: [] };
  ready.then(() => {
    map.addSource('water-line', { type: 'geojson', data: nothing });
    map.addSource('water-drops', { type: 'geojson', data: nothing });
    const round = { 'line-cap': 'round' };
    map.addLayer({ id: 'water-glow', type: 'line', source: 'water-line', layout: round, paint: { 'line-color': STATUS.SCHEDULED.color, 'line-width': 22, 'line-blur': 16, 'line-opacity': 0.75 } });
    map.addLayer({ id: 'water-line', type: 'line', source: 'water-line', layout: round, paint: { 'line-color': STATUS.SCHEDULED.color, 'line-width': 5 } });
    map.addLayer({ id: 'water-drops', type: 'circle', source: 'water-drops', paint: { 'circle-color': '#ffffff', 'circle-radius': 5, 'circle-blur': 0.2 } });
  });

  function water(id, phase) {
    if (!map.getSource('water-line')) return;
    const to = id ? centroid(markers.get(id).feature) : null;
    map.getSource('water-line').setData(to ? { type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [fields.pump_lonlat, to] } } : nothing);
    map.getSource('water-drops').setData(drops(fields.pump_lonlat, to, phase));
  }

  // a tilted camera for the story, with room for the words on the left; straight down otherwise
  function tilt(on) {
    popup.remove();
    map.resize(); // the stage has just changed size
    const wide = node.clientWidth > 800;
    let padding = 40;
    if (on) padding = wide ? { top: 40, bottom: node.clientHeight * 0.2, left: node.clientWidth * 0.3, right: 60 } : { top: 140, bottom: 110, left: 20, right: 20 };
    const view = map.cameraForBounds(bounds(fields), { padding });
    map.easeTo({ ...view, pitch: on ? 50 : 0, bearing: on ? -18 : 0, zoom: view.zoom + (on ? 0.1 : 0), duration: calm() ? 0 : 2500 });
  }

  return { map, ready, update, shade, focus, water, tilt };
}

// The farmer page: their own plot among the neighbours'. Still, so the page scrolls normally.
export function createMiniMap(node, fields) {
  const { map, ready } = newMap(node, fields, { shade: 0.25, interactive: false, fitBoundsOptions: { padding: { top: 12, right: 12, left: 12, bottom: 44 } } });
  return {
    async update(plan, mine) {
      await ready;
      map.getSource('fields').setData(fieldFeatures(fields, plan, { mine }));
    },
  };
}
