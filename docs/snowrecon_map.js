/* Interactive Leaflet map for SnowRecon Plot Swipe cards.
   Relative fetches only, so GitHub Pages and rawcdn.githack both work. */
(function (global) {
  const NOTES_KEY = 'snowrecon_map_notes_v1';
  const ROOMS_KEY = 'snowrecon_map_notes_by_room_v1';
  const PENDING_KEY = 'snowrecon_map_notes_pending_v1';
  const LOCAL_SCOPE = 'local';
  const ESRI_SAT = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
  const GSI_PHOTO = 'https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg';
  const GSI_STD = 'https://cyberjapandata.gsi.go.jp/xyz/std/{z}/{x}/{y}.png';
  const OPENTOPO = 'https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png';
  const USGS_TOPO = 'https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}';

  let plotsFc = null, parcelsFc = null, loadPromise = null;
  let map = null, currentId = null, pinMode = false, pinSeq = 1;
  let plotLayer = null, neighborLayer = null, pinLayer = null, slopeLayer = null;
  let baseLayer = null, fittedZoom = 14, japan = false;
  let notesCache = null;
  let activeScope = LOCAL_SCOPE;
  const RECORD_PREFIX = 'snowrecon_map_plot_v2:';
  const unsaved = new Map(); // Keep Sync usable even if local storage is full.
  let noteTimer = null, noteDraft = null;
  let syncGen = 0, session = null, syncListenOff = null, syncError = '';
  const writing = new Map();
  let openPinDraft = null; // {plotId, pinId, text}
  let popupDelegateBound = false;

  function roomScope(db, room) {
    if (!db || !room) return LOCAL_SCOPE;
    return String(db) + '\n' + String(room);
  }
  function readJSON(key, fallback) {
    try { return JSON.parse(localStorage.getItem(key) || 'null') || fallback; }
    catch (e) { return fallback; }
  }
  function writeJSON(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); return true; }
    catch (e) { return false; }
  }
  // A single storage write commits the plot and its edit identities together.
  // No tab ever saves a cached snapshot of the other plots or rooms.
  function prefix(scope) { return RECORD_PREFIX + JSON.stringify(scope) + ':'; }
  function stateFor(scope, id) {
    const key = prefix(scope) + id;
    return unsaved.has(key) ? JSON.parse(unsaved.get(key)) : readJSON(key, {});
  }
  function saveWarning() {
    const start = prefix(activeScope);
    for (const key of unsaved.keys()) {
      if (key.startsWith(start)) return 'Plot notes and pins could not be saved on this device. Export them before leaving.';
    }
    return '';
  }
  function showSaveWarning() {
    const warning = global.document?.getElementById('snowSaveWarning');
    if (!warning) return;
    warning.textContent = saveWarning();
    warning.hidden = !warning.textContent;
  }
  function saveState(scope, id, state) {
    const key = prefix(scope) + id;
    try {
      if (state.record) localStorage.setItem(key, JSON.stringify(state));
      else localStorage.removeItem(key);
      unsaved.delete(key);
    } catch (err) {
      unsaved.set(key, JSON.stringify(state));
      if (scope === activeScope) session?.onError?.(saveWarning(), err);
    }
    if (scope === activeScope) showSaveWarning();
    if (scope === activeScope && notesCache) {
      if (state.record) notesCache[id] = state.record;
      else delete notesCache[id];
    }
  }
  function editId() {
    return global.crypto?.randomUUID?.() || Date.now().toString(36) + Math.random().toString(36);
  }
  function migrateNotes() {
    const local = readJSON(NOTES_KEY, null);
    const rooms = readJSON(ROOMS_KEY, null);
    const pending = readJSON(PENDING_KEY, null);
    if (!local && !rooms && !pending) return;
    for (const [scope, records] of Object.entries({...rooms, [LOCAL_SCOPE]:local || {}})) {
      for (const [id, record] of Object.entries(records)) {
        const key = prefix(scope) + id;
        if (readJSON(key, null)) continue;
        const edits = pending?.[scope]?.[id];
        if (edits) {
          edits.changed ||= {};
          edits.deleted ||= {};
          if (edits.note) edits.note = editId();
          for (const change of Object.values(edits.changed || {})) change.token = editId();
          for (const pin of Object.keys(edits.deleted || {})) edits.deleted[pin] = editId();
        }
        if (!writeJSON(key, {record:cleanRecord(record), pending:edits})) return;
      }
    }
    for (const key of [NOTES_KEY, ROOMS_KEY, PENDING_KEY]) localStorage.removeItem(key);
  }

  function markPending(state, patch) {
    const cur = state.pending ||= { changed:{}, deleted:{} };
    if (patch.note) cur.note = editId();
    if (patch.pin) {
      const added = patch.add || cur.changed[patch.pin]?.added;
      cur.changed[patch.pin] = { added: !!added, token:editId() };
      delete cur.deleted[patch.pin];
    }
    if (patch.remove) {
      delete cur.changed[patch.remove];
      cur.deleted[patch.remove] = editId();
    }
  }

  function acknowledge(state, sent) {
    const cur = state.pending;
    if (!cur) return;
    if (cur.note === sent.note) delete cur.note;
    for (const [key, edit] of Object.entries(sent.changed)) {
      if (cur.changed[key]?.token === edit.token) delete cur.changed[key];
      else if (cur.changed[key]) cur.changed[key].added = false;
    }
    for (const [key, token] of Object.entries(sent.deleted)) {
      if (cur.deleted[key] === token) delete cur.deleted[key];
    }
    if (!cur.note && !Object.keys(cur.changed).length && !Object.keys(cur.deleted).length) {
      delete state.pending;
    }
  }

  function isMapPin(p) {
    return !!(p && Number.isFinite(+p.lat) && Number.isFinite(+p.lon));
  }
  function cleanPin(p, n) {
    if (!isMapPin(p)) return null;
    return {
      id: (typeof p.id === 'string' && p.id) ? p.id : ('p' + n),
      n: p.n || n,
      lat: +(+p.lat).toFixed(6),
      lon: +(+p.lon).toFixed(6),
      text: typeof p.text === 'string' ? p.text : '',
      ts: p.ts || 0
    };
  }
  function cleanRecord(v) {
    const pins = [];
    (v && Array.isArray(v.pins) ? v.pins : []).forEach((p, i) => {
      const c = cleanPin(p, i + 1);
      if (c) pins.push(c);
    });
    return { note: (v && typeof v.note === 'string') ? v.note : '', pins, ts: (v && v.ts) || 0 };
  }
  // snowrecon_notes_v1 belongs to Slides. Even note-only records there
  // may belong to a private room and have no reliable map provenance.
  function loadBucket(scope) {
    const start = prefix(scope), records = {};
    try {
      for (let i = 0; i < localStorage.length; ++i) {
        const key = localStorage.key(i);
        if (!key?.startsWith(start)) continue;
        const state = readJSON(key, {});
        if (state.record) records[key.slice(start.length)] = cleanRecord(state.record);
      }
    } catch (e) { /* Storage may be blocked. */ }
    for (const [key, value] of unsaved) {
      if (!key.startsWith(start)) continue;
      const id = key.slice(start.length), state = JSON.parse(value);
      if (state.record) records[id] = cleanRecord(state.record);
      else delete records[id];
    }
    return records;
  }
  function loadNotes() {
    return notesCache ||= loadBucket(activeScope);
  }
  migrateNotes();
  global.addEventListener?.('storage', event => {
    if (event.key && !event.key.startsWith(prefix(activeScope))) return;
    notesCache = null;
    refreshCurrent();
  });

  function plotRecord(id, create) {
    const all = loadNotes();
    if (!all[id]) {
      if (!create) return { note: '', pins: [], ts: 0 };
      all[id] = { note: '', pins: [], ts: 0 };
    }
    if (!Array.isArray(all[id].pins)) all[id].pins = [];
    all[id].pins = all[id].pins.map((p, i) => cleanPin(p, i + 1)).filter(Boolean);
    return all[id];
  }
  function plotId(row) {
    return (row && (row.snowrecon_id || row.code)) || '';
  }
  function badge(id) {
    const rec = loadNotes()[id];
    if (!rec) return { pins: 0, note: false, total: 0 };
    const pins = (rec.pins || []).filter(isMapPin).length;
    const note = !!(rec.note && String(rec.note).trim());
    return { pins, note, total: pins + (note ? 1 : 0) };
  }
  function touch(id, patch) {
    const state = stateFor(activeScope, id);
    const local = plotRecord(id, true);
    local.ts = Date.now();
    // Re-read before modifying a field, even if a storage event is still queued.
    state.record = mergeRecords(local, state.record, {
      note: patch.note,
      changed: patch.pin ? {[patch.pin]:{added:patch.add}} : {},
      deleted: patch.remove ? {[patch.remove]:true} : {}
    });
    if (activeScope !== LOCAL_SCOPE) markPending(state, patch);
    saveState(activeScope, id, state);
    if (!patch.note) pushRecord(id);
  }

  function reportWriteError(opts, err) {
    syncError = 'Plot notes could not be saved to the Sync room. Export them before leaving.';
    if (opts.onError) opts.onError(syncError, err);
  }

  async function pushRecord(id) {
    const opts = session, gen = syncGen, scope = activeScope;
    if (!opts) return;
    const key = prefix(scope) + id;
    async function send() {
      if (gen !== syncGen) return;
      // Re-read after acquiring the lock. A different tab or a previous
      // session may already have committed this edit.
      const {record, pending:sent} = stateFor(scope, id);
      if (!sent) return;
      const result = await opts.transaction(id, current => mergeRecords(record, current, sent));
      if (!result.committed) throw new Error('Note transaction aborted');
      const state = stateFor(scope, id);
      // A listener may already have retired this write and seen newer work.
      if (!state.pending) return;
      acknowledge(state, sent);
      // Even after disconnect, retire only the edits in this receipt.
      if (gen === syncGen) {
        state.record = mergeRecords(state.record, result.snapshot.val(), state.pending);
      }
      saveState(scope, id, state);
      if (gen === syncGen) refreshCurrent();
    }
    // Serialize this tab's writes, including across a disconnect. Web Locks
    // extend the same exclusion to other tabs sharing this plot's storage.
    while (writing.has(key)) await writing.get(key);
    const flight = (global.navigator?.locks ? navigator.locks.request(key, send) : send())
      .catch(err => { if (gen === syncGen) reportWriteError(opts, err); });
    writing.set(key, flight);
    try { await flight; } finally { writing.delete(key); }
  }

  function flushNotes() {
    clearTimeout(noteTimer);
    noteTimer = null;
    const draft = noteDraft;
    noteDraft = null;
    if (draft && draft.scope === activeScope) pushRecord(draft.id);
  }

  function switchScope(next) {
    flushNotes();
    openPinDraft = null;
    setPinMode(false);
    if (map && pinLayer) {
      // Leaflet keeps closed popups in the DOM during its fade animation.
      pinLayer.eachLayer(marker => {
        const root = marker.getPopup().getElement();
        if (root) root.replaceChildren();
      });
      map.closePopup();
    }
    activeScope = next || LOCAL_SCOPE;
    notesCache = loadBucket(activeScope);
    showSaveWarning();
    if (map && currentId) drawPins(true);
    refreshBadge();
    const notes = global.document && document.getElementById('snowNotes');
    if (notes && currentId) notes.value = plotRecord(currentId).note || '';
  }

  function mergeRecords(local, remote, pend) {
    const rem = cleanRecord(remote);
    if (!pend) return rem;
    const loc = cleanRecord(local);
    const byId = new Map(rem.pins.map(p => [p.id, p]));
    for (const id of Object.keys(pend.deleted || {})) byId.delete(id);
    for (const pin of loc.pins) {
      const edit = pend.changed && pend.changed[pin.id];
      // Editing the text of a pin deleted by a peer must not recreate it.
      if (edit && (edit.added || byId.has(pin.id))) byId.set(pin.id, pin);
    }
    const pins = Array.from(byId.values());
    pins.forEach((p, i) => { p.n = i + 1; });
    return { note: pend.note ? loc.note : rem.note, pins, ts: Math.max(loc.ts, rem.ts) };
  }

  // Transactions use applyLocally:false. A matching room snapshot is
  // therefore a receipt even if the page closes before the promise settles.
  // Retire fields independently so a later draft stays queued.
  function acknowledgeSnapshot(state, value) {
    const {record, pending} = state;
    if (!pending) return;
    const remote = cleanRecord(value);
    const pins = new Map(remote.pins.map(p => [p.id, p]));
    const changed = {}, deleted = {};
    for (const pin of record.pins) {
      const edit = pending.changed[pin.id], saved = pins.get(pin.id);
      if (!edit || !saved) continue;
      // A pin observed in the room is no longer a new addition. Its
      // position in the list can change when other pins are removed.
      edit.added = false;
      if (pin.ts === saved.ts && pin.text === saved.text &&
          pin.lat === saved.lat && pin.lon === saved.lon) changed[pin.id] = edit;
    }
    for (const [id, token] of Object.entries(pending.deleted)) {
      if (!pins.has(id)) deleted[id] = token;
    }
    acknowledge(state, {note: record.note === remote.note ? pending.note : undefined, changed, deleted});
  }

  function reconcileRemote(remote, scope) {
    if (scope && scope !== activeScope) return;
    const all = notesCache = loadBucket(activeScope);
    for (const id of new Set([...Object.keys(all), ...Object.keys(remote)])) {
      const state = stateFor(activeScope, id);
      acknowledgeSnapshot(state, remote[id]);
      if (!remote[id] && !state.pending) delete state.record;
      else state.record = mergeRecords(state.record, remote[id], state.pending);
      saveState(activeScope, id, state);
    }
  }

  function walkCoords(coords, fn) {
    if (!coords) return;
    if (typeof coords[0] === 'number') { fn(coords[0], coords[1]); return; }
    for (let i = 0; i < coords.length; i++) walkCoords(coords[i], fn);
  }
  function geomBBox(geom) {
    let minX = 180, minY = 90, maxX = -180, maxY = -90, n = 0;
    if (!geom) return null;
    walkCoords(geom.coordinates, (x, y) => {
      n++;
      if (x < minX) minX = x; if (x > maxX) maxX = x;
      if (y < minY) minY = y; if (y > maxY) maxY = y;
    });
    return n ? { minX, minY, maxX, maxY } : null;
  }
  function nearBox(box, lon, lat, pad) {
    if (!box) return false;
    return !(box.maxX < lon - pad || box.minX > lon + pad || box.maxY < lat - pad || box.minY > lat + pad);
  }

  function load() {
    if (loadPromise) return loadPromise;
    loadPromise = Promise.all([
      fetch('snowrecon_plots.geojson', { cache: 'no-cache' }).then(r => r.ok ? r.json() : { features: [] }).catch(() => ({ features: [] })),
      fetch('snowrecon_parcels.geojson', { cache: 'no-cache' }).then(r => r.ok ? r.json() : { features: [] }).catch(() => ({ features: [] }))
    ]).then(([plots, parcels]) => {
      plotsFc = plots && plots.features ? plots : { features: [] };
      parcelsFc = parcels && parcels.features ? parcels : { features: [] };
      return true;
    });
    return loadPromise;
  }

  const polygons = g => g.type === 'Polygon' ? [g.coordinates] :
    g.type === 'MultiPolygon' ? g.coordinates : [];
  function ringArea(ring) {
    let sum = 0;
    for (let i = 1; i < ring.length; ++i) {
      const [x, y] = ring[i - 1], [u, v] = ring[i];
      sum += (x - u) * (y + v);
    }
    return Math.abs(sum) / 2;
  }
  function matchesArea(row, geometry, tolerance = 0.01) {
    let area = 0;
    for (const [outer, ...holes] of polygons(geometry)) {
      area += ringArea(outer);
      for (const hole of holes) area -= ringArea(hole);
    }
    return Math.abs(area * 111320 ** 2 * Math.cos(row.lat * Math.PI / 180) / row.m2 - 1) < tolerance;
  }

  // Older published lookups contain partial MT-U outlines. Check the
  // listing area before highlighting them, including while assets are cached.
  function unitBoundary(row, ft, parcels) {
    if (matchesArea(row, ft.geometry)) return ft;
    const numbers = (row.name || '').replace(/^Montana /, '').split(' + ');
    if (numbers.length < 2) return null;
    const coordinates = [];
    for (const number of numbers) {
      if (!/^\d{2}-\d{4}-\d{2}-\d-\d{2}-\d{2}$/.test(number)) return null;
      const id = number.replace(/-/g, '') + '0000';
      const lots = parcels.filter(p => p.properties?.parcel === id);
      if (!lots.length) return null;
      const first = JSON.stringify(lots[0].geometry);
      if (lots.some(p => JSON.stringify(p.geometry) !== first)) return null;
      coordinates.push(...polygons(lots[0].geometry));
    }
    const geometry = {type:'MultiPolygon', coordinates};
    return matchesArea(row, geometry) ? {...ft, geometry} : null;
  }

  const rankoshiLots = new Map([
    ['B03', '磯谷郡蘭越町 字立川 7'],
    ['PF-022', '磯谷郡蘭越町 字清水 136-1'],
    ['E01-02', '磯谷郡蘭越町 字水上 250-1']
  ]);

  function containsListing(row, geometry) {
    const {lon, lat} = row;
    function inside(ring) {
      let result = false;
      for (let i = 1; i < ring.length; ++i) {
        const [x, y] = ring[i - 1], [u, v] = ring[i];
        if ((y > lat) !== (v > lat) && lon < x + (lat - y) * (u - x) / (v - y)) result = !result;
      }
      return result;
    }
    return polygons(geometry).some(([outer, ...holes]) => inside(outer) && !holes.some(inside));
  }

  // A pin can be inside a displaced lot of the right area. Require its
  // entire perimeter to follow cadastral lines, with no subdivisions inside.
  // The legacy outlines simplify lines by up to about two metres.
  function cadastralFace(geometry, lines) {
    if (!lines?.features || polygons(geometry).length !== 1) return false;
    const eps = 0.000018;
    const {minX:west, minY:south, maxX:east, maxY:north} = geomBBox(geometry);
    const edges = [], boundary = [];
    function segments(line, target) {
      for (let i = 1; i < line.length; ++i) {
        const [x,y] = line[i-1], [u,v] = line[i];
        if (Math.max(x,u) < west-eps || Math.min(x,u) > east+eps ||
            Math.max(y,v) < south-eps || Math.min(y,v) > north+eps) continue;
        target.push([x,y,u,v]);
      }
    }
    for (const ft of lines.features) {
      if (ft.geometry?.type !== 'MultiLineString') return false;
      for (const line of ft.geometry.coordinates) segments(line, edges);
    }
    for (const ring of polygons(geometry)[0]) segments(ring, boundary);
    function onSegment(x, y, [a,b,c,d]) {
      const dx = c-a, dy = d-b;
      const t = Math.max(0, Math.min(1, ((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy)));
      return (x-a-t*dx)**2 + (y-b-t*dy)**2 <= eps**2;
    }
    for (const [x,y,u,v] of boundary) {
      if (edges.some(edge => onSegment(x,y,edge) && onSegment(u,v,edge))) continue;
      // A simplified edge may span several shorter cadastral segments.
      const steps = Math.ceil(Math.hypot(u-x,v-y) / eps);
      for (let i = 0; i <= steps; ++i) {
        if (!edges.some(edge => onSegment(x+(u-x)*i/steps, y+(v-y)*i/steps, edge))) return false;
      }
    }
    for (const [x,y,u,v] of edges) {
      const lon = (x+u)/2, lat = (y+v)/2;
      if (containsListing({lon,lat}, geometry) && !boundary.some(edge => onSegment(lon,lat,edge))) return false;
    }
    return true;
  }

  function plotBoundary(row, ft, parcels, lines) {
    if (!ft) return null;
    const id = ft.properties.id;
    // Verified against full source parcels, before clipping neighbor lines.
    if (ft.properties.verifiedParcel === true) {
      return row && containsListing(row, ft.geometry) && matchesArea(row, ft.geometry, 0.1 + Number.EPSILON)
        ? ft : null;
    }
    if (id.startsWith('MT-U')) return row ? unitBoundary(row, ft, parcels) : null;
    const label = rankoshiLots.get(id);
    if (!label) {
      if (ft.properties.deck !== 'japan') return ft;
      if (!row || !matchesArea(row, ft.geometry) || !containsListing(row, ft.geometry)) return null;
      // Ski areas and multi-lot units span multiple cadastral faces.
      if (/^(SR-|HR-N)/.test(id) || row.name?.includes('+')) return ft;
      return cadastralFace(ft.geometry, lines) ? ft : null;
    }
    const lots = parcels.filter(p => p.properties?.kind === 'jp-parcel' && p.properties.label === label);
    if (!row || lots.length !== 1) return null;
    const geometry = lots[0].geometry;
    return geometry && matchesArea(row, geometry) && containsListing(row, geometry) ? {...ft, geometry} : null;
  }

  function findPlot(id) {
    if (!plotsFc || !id) return null;
    const ft = plotsFc.features.find(ft => ft.properties?.id === id);
    return map._snowBoundary || plotBoundary(map._snowRow, ft, parcelsFc.features);
  }

  function satelliteLayer(isJapan) {
    if (isJapan) {
      return L.layerGroup([
        L.tileLayer(ESRI_SAT, { attribution: 'Esri World Imagery', maxZoom: 19 }),
        L.tileLayer(GSI_PHOTO, { attribution: 'GSI seamlessphoto', maxNativeZoom: 18, maxZoom: 19 })
      ]);
    }
    return L.tileLayer(ESRI_SAT, { attribution: 'Esri World Imagery', maxZoom: 19 });
  }
  function topoLayer(isJapan) {
    if (isJapan) return L.tileLayer(GSI_STD, { attribution: 'GSI std', maxNativeZoom: 18, maxZoom: 19 });
    return L.layerGroup([
      L.tileLayer(OPENTOPO, { attribution: '© OpenTopoMap', maxNativeZoom: 17, maxZoom: 19, subdomains: 'abc' }),
      L.tileLayer(USGS_TOPO, { attribution: 'USGS Topo', maxNativeZoom: 16, maxZoom: 19, opacity: 0.85 })
    ]);
  }
  // Terrarium stores metres as unsigned 16.8 fixed point with a 32768 m bias.
  function shadeSlope(pixels, tile) {
    const heights = new Float32Array(256 * 256);
    for (let i = 0; i < heights.length; i++) {
      const k = i * 4;
      heights[i] = pixels[k] * 256 + pixels[k + 1] + pixels[k + 2] / 256 - 32768;
    }
    const world = 256 * 2 ** tile.z;
    for (let y = 0; y < 256; y++) {
      const mercator = Math.PI * (1 - 2 * (tile.y * 256 + y + 0.5) / world);
      const metres = 40075016.686 / world / Math.cosh(mercator);
      for (let x = 0; x < 256; x++) {
        const i = y * 256 + x;
        // Central differences inside the tile, one-sided at its edges.
        const dx = (heights[x === 255 ? i : i + 1] - heights[x ? i - 1 : i]) / (x && x < 255 ? 2 : 1);
        const dy = (heights[y === 255 ? i : i + 256] - heights[y ? i - 256 : i]) / (y && y < 255 ? 2 : 1);
        const degrees = Math.atan(Math.sqrt(dx * dx + dy * dy) / metres) * 180 / Math.PI;
        const k = i * 4;
        pixels[k] = degrees >= 35 ? 255 : 158;
        pixels[k + 1] = degrees >= 35 ? 36 : 51;
        pixels[k + 2] = degrees >= 35 ? 187 : 255;
        pixels[k + 3] = degrees < 23 ? 0 : Math.min(195, 95 + 5 * (degrees - 23));
      }
    }
  }

  function makeSlope() {
    const layer = L.gridLayer({
      maxNativeZoom: 15, maxZoom: 19, zIndex: 250,
      className: 'snow-steepness', attribution: 'Elevation © Mapzen / AWS Terrain Tiles'
    });
    layer.createTile = function (coords, done) {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = 256;
      const image = new Image();
      image.crossOrigin = 'anonymous';
      image.onerror = () => done(new Error('Elevation tile unavailable'), canvas);
      image.onload = () => {
        try {
          const ctx = canvas.getContext('2d');
          ctx.drawImage(image, 0, 0);
          const rgb = ctx.getImageData(0, 0, 256, 256);
          shadeSlope(rgb.data, coords);
          ctx.putImageData(rgb, 0, 0);
        } catch (err) {
          canvas.width = 256;
          done(err, canvas);
          return;
        }
        done(null, canvas);
      };
      image.src = L.Util.template('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png', coords);
      return canvas;
    };
    return layer;
  }

  function bringFront(layer) {
    if (!layer) return;
    if (typeof layer.bringToFront === 'function') { layer.bringToFront(); return; }
    if (typeof layer.eachLayer === 'function') layer.eachLayer(bringFront);
  }

  function setBase(kind) {
    if (!map) return;
    if (baseLayer) map.removeLayer(baseLayer);
    baseLayer = kind === 'topo' ? topoLayer(japan) : satelliteLayer(japan);
    baseLayer.addTo(map);
    if (slopeLayer && map.hasLayer(slopeLayer)) bringFront(slopeLayer);
    if (neighborLayer) bringFront(neighborLayer);
    if (plotLayer) bringFront(plotLayer);
    const satBtn = document.getElementById('snowSat');
    const topoBtn = document.getElementById('snowTopo');
    if (satBtn) satBtn.classList.toggle('on', kind !== 'topo');
    if (topoBtn) topoBtn.classList.toggle('on', kind === 'topo');
  }

  function numberedIcon(n) {
    return L.divIcon({
      className: 'snow-pin',
      html: '<span><b>' + n + '</b></span>',
      iconSize: [28, 28],
      iconAnchor: [14, 28],
      popupAnchor: [0, -26]
    });
  }

  function pinPopupHtml(pin, editing) {
    const text = (pin.text || '').replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
    if (editing || !pin.text) {
      return '<div class="snow-pin-pop" data-pin-id="' + pin.id + '"><div class="snow-pin-n">Pin ' + pin.n + '</div>' +
        '<textarea class="snow-pin-input" rows="3" placeholder="Comment on this spot"></textarea>' +
        '<div class="snow-pin-btns"><button type="button" class="btn snow-pin-save">Save</button>' +
        '<button type="button" class="btn snow-pin-del">Delete</button></div></div>';
    }
    return '<div class="snow-pin-pop" data-pin-id="' + pin.id + '"><div class="snow-pin-n">Pin ' + pin.n + '</div>' +
      '<div class="snow-pin-text">' + text + '</div>' +
      '<div class="snow-pin-btns"><button type="button" class="btn snow-pin-edit">Edit</button>' +
      '<button type="button" class="btn snow-pin-del">Delete</button></div></div>';
  }

  function findPinMarker(pinId) {
    let found = null;
    if (!pinLayer) return null;
    pinLayer.eachLayer(m => {
      if (m._snowPinId === pinId) found = m;
    });
    return found;
  }
  function currentPin(pinId) {
    return (plotRecord(currentId).pins || []).find(p => p.id === pinId) || null;
  }

  function bindPopupDelegate() {
    if (popupDelegateBound || !global.document) return;
    popupDelegateBound = true;
    document.addEventListener('click', ev => {
      const btn = ev.target && ev.target.closest && ev.target.closest('.snow-pin-save, .snow-pin-edit, .snow-pin-del');
      if (!btn) return;
      const pop = btn.closest('.snow-pin-pop');
      if (!pop) return;
      ev.preventDefault();
      ev.stopPropagation();
      const pinId = pop.getAttribute('data-pin-id');
      const marker = findPinMarker(pinId);
      const pin = currentPin(pinId);
      if (!pin || !currentId) return;
      if (btn.classList.contains('snow-pin-save')) {
        const input = pop.querySelector('.snow-pin-input');
        pin.text = (input && input.value || '').trim();
        pin.ts = Date.now();
        openPinDraft = null;
        touch(currentId, { pin: pin.id });
        if (marker) {
          // The popup already reflects this edit. Its acknowledgement must
          // not replace the marker and close the Edit/Delete controls.
          pinLayer._snowSig = pinSignature(plotRecord(currentId).pins);
          marker.setPopupContent(pinPopupHtml(pin, false));
          marker.openPopup();
        }
        refreshBadge();
      } else if (btn.classList.contains('snow-pin-edit')) {
        openPinDraft = { plotId: currentId, pinId: pin.id, text: pin.text || '' };
        if (marker) {
          marker.setPopupContent(pinPopupHtml(pin, true));
          marker.openPopup();
          populatePinInput(marker, pin.id);
        }
      } else if (btn.classList.contains('snow-pin-del')) {
        const rec = plotRecord(currentId, true);
        rec.pins = rec.pins.filter(x => x.id !== pin.id);
        rec.pins.forEach((p, i) => { p.n = i + 1; });
        openPinDraft = null;
        touch(currentId, { remove: pin.id });
        drawPins(true);
        refreshBadge();
      }
    }, true);
    document.addEventListener('input', ev => {
      const input = ev.target;
      if (!input || !input.classList || !input.classList.contains('snow-pin-input')) return;
      const pop = input.closest('.snow-pin-pop');
      if (!pop || !currentId) return;
      openPinDraft = { plotId: currentId, pinId: pop.getAttribute('data-pin-id'), text: input.value };
    }, true);
  }

  function bindPinPopup(marker, pin) {
    const editing = !!(openPinDraft && openPinDraft.plotId === currentId && openPinDraft.pinId === pin.id);
    marker.bindPopup(pinPopupHtml(pin, editing || !pin.text), { closeOnClick: false, autoPan: true, maxWidth: 260 });
    marker.on('popupopen', () => populatePinInput(marker, pin.id));
  }

  function populatePinInput(marker, id) {
    const root = marker.getPopup().getElement();
    const input = root && root.querySelector('.snow-pin-input');
    if (!input) return;
    const draft = openPinDraft && openPinDraft.plotId === currentId && openPinDraft.pinId === id;
    input.value = draft ? openPinDraft.text : currentPin(id)?.text || '';
    setTimeout(() => input.focus(), 30);
  }

  function pinSignature(pins) {
    return (pins || []).filter(isMapPin).map(p => [p.id, p.n, p.lat, p.lon, p.text || ''].join(':')).join('|');
  }

  function drawPins(force) {
    if (!map) return;
    const rec = plotRecord(currentId);
    const sig = pinSignature(rec.pins);
    if (!force && pinLayer && pinLayer._snowSig === sig) return;
    const keepDraft = openPinDraft && openPinDraft.plotId === currentId ? Object.assign({}, openPinDraft) : null;
    if (pinLayer) { map.removeLayer(pinLayer); pinLayer = null; }
    pinLayer = L.featureGroup().addTo(map);
    pinLayer._snowSig = sig;
    pinSeq = 1;
    rec.pins.filter(isMapPin).forEach(pin => {
      pin.n = pin.n || pinSeq;
      pinSeq = Math.max(pinSeq, pin.n + 1);
      const m = L.marker([pin.lat, pin.lon], { icon: numberedIcon(pin.n), keyboard: true, riseOnHover: true });
      m._snowPinId = pin.id;
      bindPinPopup(m, pin);
      pinLayer.addLayer(m);
    });
    if (keepDraft) {
      openPinDraft = keepDraft;
      const marker = findPinMarker(keepDraft.pinId);
      if (marker) marker.openPopup();
      else openPinDraft = null;
    }
  }

  function refreshBadge() {
    const el = global.document && document.getElementById('snowNoteBadge');
    if (!el || !currentId) return;
    const b = badge(currentId);
    el.hidden = !b.total;
    el.textContent = (b.note ? 'Note' : '') + (b.note && b.pins ? ' · ' : '') + (b.pins ? (b.pins + ' pin' + (b.pins === 1 ? '' : 's')) : '');
  }

  function fitPlot() {
    if (!map) return;
    const ft = findPlot(currentId);
    if (ft && plotLayer) {
      try {
        map.fitBounds(plotLayer.getBounds().pad(0.35), { maxZoom: 16, animate: false });
        fittedZoom = map.getZoom();
        return;
      } catch (e) {}
    }
    const row = map._snowRow;
    if (row && row.lat != null) {
      map.setView([row.lat, row.lon], 14, { animate: false });
      fittedZoom = 14;
    }
  }
  function fitRegion() {
    if (!map) return;
    const z = Math.max(3, (fittedZoom || map.getZoom()) - 4);
    map.setZoom(z);
  }

  function setPinMode(on) {
    pinMode = !!on;
    const btn = global.document && document.getElementById('snowPinBtn');
    if (btn) {
      btn.classList.toggle('on', pinMode);
      btn.setAttribute('aria-pressed', pinMode ? 'true' : 'false');
      btn.textContent = pinMode ? 'Click map to pin' : 'Add comment pin';
    }
    if (map) map.getContainer().style.cursor = pinMode ? 'crosshair' : '';
  }

  function dropPin(latlng) {
    if (!currentId) return;
    const rec = plotRecord(currentId, true);
    const pin = {
      id: 'p' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
      n: rec.pins.length + 1,
      lat: +latlng.lat.toFixed(6),
      lon: +latlng.lng.toFixed(6),
      text: '',
      ts: Date.now()
    };
    rec.pins.push(pin);
    openPinDraft = { plotId: currentId, pinId: pin.id, text: '' };
    touch(currentId, { pin: pin.id, add: true });
    drawPins(true);
    refreshBadge();
    pinLayer.eachLayer(m => {
      if (m._snowPinId === pin.id) m.openPopup();
    });
    setPinMode(false);
  }

  function addNeighbors(row, inventory) {
    if (!map) return;
    if (neighborLayer) { map.removeLayer(neighborLayer); neighborLayer = null; }
    neighborLayer = L.featureGroup().addTo(map);
    const lat = row.lat, lon = row.lon;
    const pad = 0.18;
    const current = currentId;
    (plotsFc.features || []).forEach(ft => {
      const id = ft.properties && ft.properties.id;
      if (!id || id === current) return;
      if (!rankoshiLots.has(id) && !nearBox(geomBBox(ft.geometry), lon, lat, pad)) return;
      if (id.startsWith('MT-U') || ft.properties.deck === 'japan' || rankoshiLots.has(id)) {
        ft = plotBoundary(inventory.find(r => r.snowrecon_id === id), ft, parcelsFc.features);
        if (!ft) return;
      }
      if (rankoshiLots.has(id) && !nearBox(geomBBox(ft.geometry), lon, lat, pad)) return;
      const layer = L.geoJSON(ft, {
        style: { color: '#ffffff', weight: 1.4, opacity: 0.9, fillColor: '#ffffff', fillOpacity: 0.04 },
        onEachFeature: (f, lyr) => {
          const label = (f.properties && (f.properties.label || f.properties.id)) || '';
          lyr.bindTooltip(label, { sticky: true, direction: 'top' });
          lyr.bindPopup('<b>' + label + '</b>');
        }
      });
      neighborLayer.addLayer(layer);
    });
    // Fetch only this plot's clipped linework. Discard late results after a swipe.
    const group = neighborLayer;
    const currentPlot = plotsFc.features.find(ft => ft.properties?.id === current);
    if (currentPlot || (row.deck !== 'resort-belt' && (current?.startsWith('MT-U') || japan))) {
      fetch('snowrecon_neighbors/' + encodeURIComponent(current) + '.geojson')
        .then(response => {
          if (!response.ok) throw new Error('Parcel outlines unavailable');
          return response.json();
        })
        .then(data => {
          if (group !== neighborLayer) return;
          // Older western bundles include short edges rounded to a single point.
          for (const {geometry} of data.features) {
            if (geometry.type === 'MultiLineString') {
              geometry.coordinates = geometry.coordinates.filter(line =>
                line.some(([x,y]) => x !== line[0][0] || y !== line[0][1]));
            }
          }
          group.addLayer(L.geoJSON(data, {
            interactive: false,
            style: feature => feature.properties.forest
              ? { color: '#ff6e6e', opacity: 0.85, dashArray: '6 4', weight: 1.6 }
              : { color: '#ffffff', opacity: 0.88, weight: 1.35 }
          }));
          if (currentPlot?.properties.deck === 'japan' && !findPlot(current)) {
            map._snowBoundary = plotBoundary(row, currentPlot, parcelsFc.features, data);
            if (map._snowBoundary) {
              addCurrentPlot(row);
              fitPlot();
            }
          }
          bringFront(plotLayer);
        })
        .catch(err => console.warn('SnowRecon', err));
    }
    (parcelsFc.features || []).forEach(ft => {
      const box = geomBBox(ft.geometry);
      if (!nearBox(box, lon, lat, pad)) return;
      const layer = L.geoJSON(ft, {
        style: { color: '#f8fafc', weight: 1, opacity: 0.75, fill: false },
        onEachFeature: (f, lyr) => {
          const label = (f.properties && (f.properties.label || f.properties.chiban || f.properties.code)) || 'parcel';
          lyr.bindTooltip(label, { sticky: true, direction: 'top' });
        }
      });
      neighborLayer.addLayer(layer);
    });
  }

  function addCurrentPlot(row) {
    if (plotLayer) { map.removeLayer(plotLayer); plotLayer = null; }
    const ft = findPlot(currentId);
    if (ft) {
      plotLayer = L.geoJSON(ft, {
        style: { color: row.deck === 'honshu' ? '#ffffff' : '#22d3ee', weight: 3, opacity: 1, fillColor: '#facc15', fillOpacity: 0.22 }
      }).addTo(map);
      if (row.deck === 'honshu' && row.t === 'OSM footprint, not a parcel') {
        L.marker([row.lat, row.lon]).addTo(plotLayer);
      }
      plotLayer.bindTooltip(currentId, { permanent: false, direction: 'top' });
    } else if (row.lat != null && row.lon != null) {
      plotLayer = L.featureGroup([
        L.marker([row.lat, row.lon]).bindTooltip(currentId || 'plot')
      ]).addTo(map);
    }
  }

  function refreshNoteField(notes, id) {
    if (!notes || noteDraft?.field === notes) return;
    const value = plotRecord(id).note || '';
    // Focus alone isn't a draft. Avoid resetting the caret on unchanged echoes.
    if (notes.value !== value) notes.value = value;
  }

  function bindNotes(row) {
    const id = typeof row === 'string' ? row : plotId(row);
    if (!id) return;
    if (currentId && currentId !== id) flushNotes();
    currentId = id;
    const notes = document.getElementById('snowNotes');
    const exp = document.getElementById('snowExport');
    if (notes) {
      refreshNoteField(notes, id);
      notes.oninput = () => {
        const rec = plotRecord(id, true);
        if (rec.note === notes.value) return;
        rec.note = notes.value;
        touch(id, {note:true});
        refreshBadge();
        noteDraft = {id, scope:activeScope, field:notes};
        clearTimeout(noteTimer);
        noteTimer = setTimeout(flushNotes, 200);
      };
      notes.onblur = () => flushNotes();
    }
    showSaveWarning();
    if (exp) exp.onclick = () => exportNotes(exp);
    refreshBadge();
  }

  const overlays = new Map();
  async function decodeOverlay(response) {
    if (response.status === 404) return null;
    if (!response.ok) throw Error('Overlay unavailable');
    if (!response.arrayBuffer) return response.json();
    const bytes = new Uint8Array(await response.arrayBuffer());
    if (bytes[0] === 31 && bytes[1] === 139) {
      const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
      return new Response(stream).json();
    }
    return JSON.parse(new TextDecoder().decode(bytes));
  }
  function overlay(url) {
    if (!overlays.has(url)) {
      overlays.set(url, fetch(url).then(decodeOverlay).catch(error => {
        overlays.delete(url);
        throw error;
      }));
    }
    return overlays.get(url);
  }
  // Marker overlays are scoped to the run corridor, outside the parcel inventory.
  const beltOverlay = id => overlay('snowrecon_belt/' + encodeURIComponent(id) + '.json');
  const terrainFor = id => id.startsWith('RB-') ? beltOverlay(id).then(data => ({
    features:Object.entries(data.lines).map(([kind,geometry])=>({
      type:'Feature', properties:{id,class:kind}, geometry
    }))
  })) : overlay('snowrecon_terrain/' + encodeURIComponent(id) + '.geojson');
  const terrainState = {flag:'has_lines', load:terrainFor};
  const tbarState = {flag:'has_tbar', load:id => id.startsWith('RB-')
    ? beltOverlay(id).then(data=>({properties:{id,kind:'tbar'},geometry:data.tbar}))
    : overlay('snowrecon_tbar/' + encodeURIComponent(id) + '.geojson')};

  function drawTbar(target, data) {
    const ends = data.geometry.coordinates.map(([lon,lat]) => L.latLng(lat,lon));
    const pane = target.createPane('snowTbar');
    pane.style.zIndex = 420;
    pane.style.pointerEvents = 'none';
    const layer = L.polyline([], {pane:'snowTbar', interactive:false, color:'#ffffff',
      weight:3, opacity:1, lineCap:'butt'});
    function update() {
      const [a,b] = ends.map(p => target.latLngToLayerPoint(p));
      const d = b.subtract(a);
      const tick = L.point(-d.y,d.x).multiplyBy(6/Math.max(1,Math.hypot(d.x,d.y)));
      layer.setLatLngs([ends, ...[a,b].map(p => [p.subtract(tick),p.add(tick)]
        .map(q => target.layerPointToLatLng(q)))]);
    }
    update();
    target.on('zoomend', update);
    return layer.addTo(target);
  }

  function bindTbar(target, id, button, rows, nextId) {
    bindLines(target, id, button, rows, nextId, tbarState);
  }

  function bindLines(target, id, button, rows = {}, nextId, state = terrainState) {
    if (!button) return;
    let layer, enabled = false;
    function pressed(on) {
      enabled = state.on = on;
      button.classList.toggle('on', on);
      button.setAttribute('aria-pressed', String(on));
    }
    async function toggle(on) {
      pressed(on);
      clearTimeout(state.timer);
      if (!enabled) {
        if (layer) target.removeLayer(layer);
        return;
      }
      try {
        const summary = rows?.then ? await rows : rows;
        if (!enabled || !button.isConnected) return;
        if (nextId && summary[nextId]?.[state.flag]) {
          state.timer = setTimeout(() => {
            if (enabled && button.isConnected) state.load(nextId).catch(() => {});
          }, 1200);
        }
        const available = summary[id]?.[state.flag];
        if (available === false || (state === tbarState && !available)) return;
        if (layer) return layer.addTo(target);
        const data = await state.load(id);
        if (!data || !enabled || layer || !button.isConnected) return;
        if (state === tbarState) {
          if (data.properties.id !== id || data.properties.kind !== 'tbar') throw Error('Unexpected alignment');
          layer = drawTbar(target, data);
          return;
        }
        const pane = target.createPane('snowLines');
        pane.style.zIndex = 410; // Above parcel paths, below marker pins.
        pane.style.pointerEvents = 'none';
        layer = L.geoJSON(data.features.filter(f => f.properties.id === id), {
          pane:'snowLines', interactive:false,
          style: f => ({
            color: f.properties.class === 'steep' ? '#8020dc' : '#16d766',
            weight:1, fillOpacity:0.6
          })
        }).addTo(target);
      } catch (error) {
        if (button.isConnected && enabled) pressed(false);
        console.warn('SnowRecon', error);
      }
    }
    button.onclick = () => toggle(!enabled);
    if (state.on) toggle(true);
  }

  function bindLifts(target, id, button) {
    if (!button) return;
    let layer, enabled = false;
    function pressed(on) {
      enabled = on;
      button.classList.toggle('on', on);
      button.setAttribute('aria-pressed', String(on));
    }
    button.onclick = async () => {
      pressed(!enabled);
      if (!enabled) {
        if (layer) target.removeLayer(layer);
        return;
      }
      if (layer) return layer.addTo(target);
      try {
        const data = await overlay('snowrecon_lifts/' + encodeURIComponent(id) + '.geojson');
        if (!enabled || layer || !button.isConnected) return;
        if (!data) throw Error('Missing lift lines');
        const pane = target.createPane('snowLifts');
        pane.style.zIndex = 420;
        pane.style.pointerEvents = 'none';
        layer = L.geoJSON(data, {pane:'snowLifts', interactive:false,
          style:{color:'#ffffff', weight:2, dashArray:'6 5'}}).addTo(target);
      } catch (error) {
        pressed(false);
        console.warn('SnowRecon', error);
      }
    };
  }

  function bindToolbar(options) {
    bindLifts(map, currentId, document.getElementById('snowLifts'));
    bindTbar(map, currentId, document.getElementById('snowTbar'), options.terrain, options.nextId);
    bindLines(map, currentId, document.getElementById('snowLines'), options.terrain, options.nextId);
    const sat = document.getElementById('snowSat');
    const topo = document.getElementById('snowTopo');
    const slope = document.getElementById('snowSlope');
    const fit = document.getElementById('snowFit');
    const region = document.getElementById('snowRegion');
    const full = document.getElementById('snowFullMap');
    const pinBtn = document.getElementById('snowPinBtn');
    if (sat) sat.onclick = () => setBase('sat');
    if (topo) topo.onclick = () => setBase('topo');
    if (slope) slope.onclick = () => {
      if (!map) return;
      const enabled = !map.hasLayer(slopeLayer);
      if (enabled) slopeLayer.addTo(map);
      else map.removeLayer(slopeLayer);
      slope.classList.toggle('on', enabled);
      slope.setAttribute('aria-pressed', String(enabled));
    };
    if (fit) fit.onclick = fitPlot;
    if (region) region.onclick = fitRegion;
    if (full) full.onclick = () => {
      const wrap = document.getElementById('snowMapStage') || document.getElementById('snowMapWrap');
      if (!wrap) return;
      const on = wrap.classList.toggle('full');
      full.textContent = on ? 'Exit full screen' : 'Full screen';
      setTimeout(() => { try { map.invalidateSize(); } catch (e) {} }, 60);
    };
    if (pinBtn) pinBtn.onclick = () => setPinMode(!pinMode);
    bindNotes(currentId);
    setPinMode(false);
    refreshBadge();
  }

  function exportNotes(btn) {
    const text = JSON.stringify(exportObject(), null, 2);
    const done = () => { if (btn) { const old = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = old; }, 1200); } };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
    } else fallbackCopy(text, done);
  }
  function fallbackCopy(text, done) {
    const ta = document.createElement('textarea');
    ta.value = text; document.body.appendChild(ta); ta.select();
    let copied = false;
    try { copied = document.execCommand('copy'); } catch (e) {}
    ta.remove();
    if (copied) done();
    else prompt('Copy notes & pins JSON', text);
  }

  function unmountMap() {
    clearTimeout(terrainState.timer);
    clearTimeout(tbarState.timer);
    setPinMode(false);
    if (map) {
      try { map.remove(); } catch (e) {}
    }
    map = null; plotLayer = null; neighborLayer = null; pinLayer = null;
    slopeLayer = null; baseLayer = null;
    const wrap = global.document && (document.getElementById('snowMapStage') || document.getElementById('snowMapWrap'));
    if (wrap) wrap.classList.remove('full');
  }

  function showRoutes(target, id, summary) {
    const panel = document.getElementById('snowRoutes');
    if (!panel) return;
    const request = summary ? Promise.resolve(summary) : overlay('snowrecon_routes.json');
    request.then(rows => {
      if (map !== target || currentId !== id || !panel.isConnected) return;
      const row = rows?.[id];
      if (!row) return;
      panel.replaceChildren();
      let active, line;
      for (const [vehicle, label] of [['cat','Cat ≤25°'], ['tracked','Tracked SxS ≤15°']]) {
        const route = row[vehicle];
        const item = document.createElement('div');
        panel.append(item);
        if (!route?.feasible) {
          item.textContent = label + (route ? ' · No path in search area' : ' · Unverified');
          continue;
        }
        const km = route[vehicle + '_route_km'];
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'btn';
        button.textContent = label;
        button.setAttribute('aria-pressed', 'false');
        button.disabled = km === 0;
        button.onclick = async () => {
          if (line) target.removeLayer(line);
          active?.setAttribute('aria-pressed', 'false');
          if (active === button) { active = line = null; return; }
          active = button;
          button.setAttribute('aria-pressed', 'true');
          line = null;
          let paths;
          try {
            paths = id.startsWith('RB-') ? (await beltOverlay(id)).paths : await overlay('snowrecon_routes/' + encodeURIComponent(id) + '.json');
          } catch (error) {
            console.warn('SnowRecon', error);
          }
          if (map !== target || active !== button || line || !panel.isConnected) return;
          if (!paths?.[vehicle] || paths[vehicle].length < 2) {
            button.setAttribute('aria-pressed', 'false');
            active = null;
            if (paths === null) button.disabled = true;
            return;
          }
          line = L.polyline(paths[vehicle].map(([lon, lat]) => [lat, lon]), {
            color:'#facc15', weight:3, dashArray:'7 5', interactive:false, smoothFactor:0
          }).addTo(target);
          target.fitBounds(line.getBounds(), {padding:[24,24], maxZoom:17});
        };
        const ratio = route.round_trip_m_per_km ?? '—';
        item.append(button, ' ' + km + ' km · max ' + route.max_grade + '° · ' + ratio + ' m/km round trip');
      }
    }).catch(error => console.warn('SnowRecon', error));
  }

  function unmount() {
    flushNotes();
    unmountMap();
    currentId = null;
    openPinDraft = null;
  }

  async function mount(row, inventory = [], options = {}) {
    flushNotes();
    unmountMap();
    const el = document.getElementById('snowMap');
    if (!el || !row) return;
    bindNotes(row);
    japan = row.cf === 'Japan' || (row.lat != null && row.lat > 20 && row.lon > 120 && row.lon < 150);
    bindPopupDelegate();
    await load();
    if (document.getElementById('snowMap') !== el || map) return;
    map = L.map(el, {
      zoomControl: true,
      scrollWheelZoom: true,
      touchZoom: true,
      doubleClickZoom: true,
      boxZoom: true,
      attributionControl: true
    });
    map._snowRow = row;
    showRoutes(map, plotId(row), options.routes);
    setBase('sat');
    slopeLayer = makeSlope().addTo(map);
    addNeighbors(row, inventory);
    addCurrentPlot(row);
    drawPins(true);
    fitPlot();
    map.on('click', e => {
      if (!pinMode) return;
      dropPin(e.latlng);
    });
    bindToolbar(options);
    setTimeout(() => { try { map.invalidateSize(); fitPlot(); } catch (e) {} }, 80);
  }

  function applyRemote(remote, gen) {
    if (gen != null && gen !== syncGen) return;
    if (!remote || typeof remote !== 'object') remote = {};
    reconcileRemote(remote, activeScope);
    refreshCurrent();
  }

  function refreshCurrent() {
    if (currentId) {
      refreshNoteField(document.getElementById('snowNotes'), currentId);
      drawPins(false);
      refreshBadge();
    }
  }

  function detachSync() {
    syncGen += 1;
    if (syncListenOff) { try { syncListenOff(); } catch (e) {} }
    syncListenOff = null;
    session = null;
  }

  async function adoptLocal(opts, gen) {
    const local = loadBucket(LOCAL_SCOPE);
    for (const [id, record] of Object.entries(local)) {
      if (gen !== syncGen) return;
      if (loadNotes()[id]) continue;
      try {
        // Never replace a record created after our initial read.
        const result = await opts.transaction(id, current => current == null ? cleanRecord(record) : undefined);
        if (!result.committed) continue;
        const saved = stateFor(LOCAL_SCOPE, id);
        if (JSON.stringify(saved.record) === JSON.stringify(record)) {
          saveState(LOCAL_SCOPE, id, {});
        }
        if (gen !== syncGen) return;
        const state = stateFor(activeScope, id);
        state.record = mergeRecords(state.record, result.snapshot.val(), state.pending);
        saveState(activeScope, id, state);
        refreshCurrent();
      } catch (err) {
        if (gen === syncGen) reportWriteError(opts, err);
        return;
      }
    }
  }

  async function attachSync(opts) {
    detachSync();
    const gen = syncGen;
    const next = roomScope(opts.db, opts.room);
    if (next === LOCAL_SCOPE) throw new Error('Missing Sync database or room');
    // Keep edits local until the first read confirms access to this room.
    if (next !== activeScope && activeScope !== LOCAL_SCOPE) switchScope(LOCAL_SCOPE);
    syncError = '';
    function readFailed(err) {
      if (gen !== syncGen) return;
      detachSync();
      syncError = activeScope === LOCAL_SCOPE
        ? 'Plot notes could not be read from the Sync room. Notes are local only.'
        : 'Plot notes could not be read from the Sync room. Note writes are paused.';
      if (opts.onError) opts.onError(syncError, err);
    }
    try {
      // Read after outstanding receipts for this destination. Otherwise a
      // pending patch could mask the peer value in the reconnect snapshot.
      const flights = [...writing].filter(([key]) => key.startsWith(prefix(next)));
      if (flights.length) await Promise.all(flights.map(([, done]) => done));
      if (gen !== syncGen) return;
      const remote = await opts.read();
      if (gen !== syncGen) return;
      if (next !== activeScope) switchScope(next);
      applyRemote(remote || {}, gen);
      session = opts;
      if (opts.listen) syncListenOff = opts.listen(val => applyRemote(val, gen), readFailed);
    } catch (err) {
      if (gen !== syncGen) return;
      readFailed(err);
      throw err;
    }
    if (gen !== syncGen) return;
    await Promise.all(Object.keys(loadNotes()).filter(id => stateFor(next, id).pending).map(pushRecord));
    if (opts.adoptLocal && gen === syncGen) await adoptLocal(opts, gen);
  }

  // A lost connection retains the known room for offline edits. An
  // explicit disconnect ends that association, including for exports.
  function disconnectSync() {
    flushNotes();
    detachSync();
    syncError = '';
    if (activeScope !== LOCAL_SCOPE) switchScope(LOCAL_SCOPE);
  }

  function exportObject() {
    flushNotes();
    return { exported_at: new Date().toISOString(), plots: loadBucket(activeScope) };
  }

  function resetForTests() {
    flushNotes();
    notesCache = null;
    activeScope = LOCAL_SCOPE;
    currentId = null;
    noteDraft = null;
    openPinDraft = null;
    detachSync();
    syncGen = 0;
  }

  global.SnowReconMap = {
    bindLines, bindTbar, shadeSlope, unitBoundary, plotBoundary, load, mount, unmount, bindNotes, plotId, badge, loadNotes, applyRemote,
    exportObject, NOTES_KEY, ROOMS_KEY, attachSync, disconnectSync, flushNotes,
    switchScope, roomScope, mergeRecords, reconcileRemote, resetForTests,
    getScope: () => activeScope, getSyncError: () => saveWarning() || syncError, isMapPin
  };
})(typeof window !== 'undefined' ? window : global);
