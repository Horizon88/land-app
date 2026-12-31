// Each file owns complete rings. Its index bounds include overhanging parcels.
const indexes = new Map(), cache = new Map();
async function read(path, signal) {
  const response = await fetch('parcel_context/' + path, {signal});
  if (!response.ok) throw new Error('Parcel data unavailable');
  return response;
}

export async function decode(region, key, signal) {
  if (cache.has(key)) return cache.get(key);
  const response = await read(region + '/' + key + '.bin', signal);
  // A static host may have already decoded the gzip content.
  const bytes = new Uint8Array(await response.arrayBuffer());
  const packed = bytes[0] === 31 && bytes[1] === 139;
  const words = new Int32Array(packed
    ? await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()
    : bytes.buffer);
  if (!(words[0] > 0 && words[0] < words.length)) throw new Error('Invalid parcel file');
  const rings = [];
  let offset = words[0] + 1;
  for (let i = 1; i <= words[0]; i++) {
    if (words[i] < 4 || offset + words[i] * 2 > words.length) throw new Error('Invalid ring');
    let x = 0, y = 0;
    const ring = [];
    for (let j = 0; j < words[i]; j++) {
      x += words[offset++];
      y += words[offset++];
      ring.push([y / 1e6, x / 1e6]);
    }
    rings.push(ring);
  }
  if (offset !== words.length) throw new Error('Incomplete parcel data');
  if (cache.size >= 12) cache.delete(cache.keys().next().value);
  cache.set(key, rings);
  return rings;
}

export async function attach(map, region, id, fallback, host = map) {
  const controller = new AbortController();
  const {signal} = controller;
  map.once('unload', () => controller.abort());
  if (!indexes.has(region)) indexes.set(region, read(region + '/index.json')
    .then(r => r.json()).catch(e => { indexes.delete(region); throw e; }));
  const {tiles, notes} = await indexes.get(region);
  if (signal.aborted) return;
  const note = L.DomUtil.create('div', 'leaflet-control-attribution');
  const control = L.control({position:'bottomleft'});
  control.onAdd = () => note;
  const message = text => {
    note.textContent = text || '';
    if (text && !note.isConnected) control.addTo(map);
    else if (!text) control.remove();
  };
  const pane = map.createPane('parcelContext');
  pane.style.zIndex = 390;
  pane.style.pointerEvents = 'none';
  // Switching grid modes removes the map while a redraw can still be queued.
  const ParcelCanvas = L.Canvas.extend({
    _redraw() {
      if (this._ctx) L.Canvas.prototype._redraw.call(this);
    }
  });
  const renderer = new ParcelCanvas({pane:'parcelContext', padding:0.15});
  if (host !== map) {
    const sync = () => { pane.hidden = !map.hasLayer(host); };
    host.on('add remove', sync);
    sync();
  }
  const stage = map.getContainer().closest('.map-deck');
  stage?.addEventListener('parcel-visibility', refresh, {signal});
  const active = new Map();
  let revision = 0;
  async function refresh() {
    // A queued moveend can fire after Leaflet removes the map panes.
    if (signal.aborted) return;
    const token = ++revision;
    if (stage?.classList.contains('hide-parcels')) {
      message('');
      return;
    }
    const bounds = map.getBounds().pad(0.12);
    const visible = map.getZoom() >= 11;
    const keys = visible ? tiles.filter(([,x,y,X,Y]) =>
      bounds.intersects([[y/1e6,x/1e6],[Y/1e6,X/1e6]])).map(t => t[0]) : [];
    for (const [key, layer] of active) {
      if (!keys.includes(key)) { layer.remove(); active.delete(key); }
    }
    // Outside the packed coverage (e.g. Alaska), keep the local outlines.
    if (visible && !keys.length) {
      fallback.addTo(host);
      message(notes[id]);
      return;
    }
    try {
      await Promise.all(keys.filter(k => !active.has(k)).map(async key => {
        const rings = await decode(region, key, signal);
        if (signal.aborted || token !== revision) return;
        const layer = L.polyline(rings, {renderer, interactive:false, smoothFactor:0,
          color:'#fff', weight:1.6, opacity:1}).addTo(map);
        active.set(key, layer);
      }));
      if (signal.aborted || token !== revision) return;
      host.removeLayer(fallback);
      message(notes[id] || (!visible ? 'Zoom in for parcel lines.' : ''));
    } catch {
      if (signal.aborted || token !== revision) return;
      fallback.addTo(host);
      message('Some parcel lines could not load.');
    }
  }
  map.on('moveend', refresh);
  refresh();
}
