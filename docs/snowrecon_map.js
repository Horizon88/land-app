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
  let pendingCache = null;
  let noteTimer = null, noteDraft = null;
  let syncGen = 0, session = null, syncListenOff = null, syncError = '';
  let writing = new Set();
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
  function roomsStore() { return readJSON(ROOMS_KEY, {}); }
  function pendingStore() {
    if (!pendingCache) pendingCache = readJSON(PENDING_KEY, {});
    return pendingCache;
  }
  function savePending() { writeJSON(PENDING_KEY, pendingStore()); }
  function pendingFor(scope) {
    const all = pendingStore();
    if (!all[scope]) all[scope] = {};
    return all[scope];
  }
  // Each edit gets its own identity. An acknowledgement can clear only the
  // edits included in that transaction, even if the same field changed again.
  function markPending(id, patch) {
    if (activeScope === LOCAL_SCOPE) return;
    const bucket = pendingFor(activeScope);
    const cur = bucket[id] || {};
    cur.changed = cur.changed || {};
    cur.deleted = cur.deleted || {};
    if (patch.note) cur.note = {};
    if (patch.pin) {
      const added = patch.add || cur.changed[patch.pin]?.added;
      cur.changed[patch.pin] = { added: !!added };
      delete cur.deleted[patch.pin];
    }
    if (patch.remove) {
      delete cur.changed[patch.remove];
      cur.deleted[patch.remove] = {};
    }
    bucket[id] = cur;
    savePending();
  }

  function acknowledge(id, sent) {
    const bucket = pendingFor(activeScope);
    const cur = bucket[id];
    if (cur.note === sent.note) delete cur.note;
    for (const field of ['changed', 'deleted']) {
      for (const [key, edit] of Object.entries(sent[field])) {
        if (cur[field][key] === edit) delete cur[field][key];
        else if (field === 'changed' && cur[field][key]) cur[field][key].added = false;
      }
    }
    if (!cur.note && !Object.keys(cur.changed || {}).length && !Object.keys(cur.deleted || {}).length) {
      delete bucket[id];
    }
    savePending();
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
    if (scope === LOCAL_SCOPE) return readJSON(NOTES_KEY, {});
    const rooms = roomsStore();
    return rooms[scope] ? JSON.parse(JSON.stringify(rooms[scope])) : {};
  }
  function saveBucket(scope, bucket) {
    if (scope !== LOCAL_SCOPE) {
      const rooms = roomsStore();
      rooms[scope] = bucket;
      writeJSON(ROOMS_KEY, rooms);
    } else {
      writeJSON(NOTES_KEY, bucket);
    }
  }
  function loadNotes() {
    if (notesCache) return notesCache;
    notesCache = loadBucket(activeScope);
    Object.keys(notesCache).forEach(id => { notesCache[id] = cleanRecord(notesCache[id]); });
    return notesCache;
  }
  function saveNotes() {
    saveBucket(activeScope, loadNotes());
  }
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
    const rec = plotRecord(id, true);
    rec.ts = Date.now();
    saveNotes();
    markPending(id, patch);
    pushRecord(id);
  }

  function reportWriteError(opts, err) {
    syncError = 'Plot notes could not be saved to the Sync room. They are still on this phone.';
    if (opts.onError) opts.onError(syncError, err);
  }

  async function pushRecord(id) {
    const opts = session, gen = syncGen;
    const pend = pendingFor(activeScope)[id];
    if (!opts || !pend || writing.has(id)) return;
    const sent = { note: pend.note, changed: {...pend.changed}, deleted: {...pend.deleted} };
    const local = cleanRecord(loadNotes()[id]);
    writing.add(id);
    try {
      const result = await opts.transaction(id, current => mergeRecords(local, current, sent));
      if (gen !== syncGen) return;
      if (!result.committed) throw new Error('Note transaction aborted');
      acknowledge(id, sent);
      const remaining = pendingFor(activeScope)[id];
      loadNotes()[id] = mergeRecords(loadNotes()[id], result.snapshot.val(), remaining);
      saveNotes();
      refreshCurrent();
      writing.delete(id);
      if (remaining) return pushRecord(id);
    } catch (err) {
      if (gen !== syncGen) return;
      writing.delete(id);
      reportWriteError(opts, err);
    }
  }

  function flushNotes() {
    if (noteTimer) { clearTimeout(noteTimer); noteTimer = null; }
    if (!noteDraft) return;
    const draft = noteDraft;
    noteDraft = null;
    const prevScope = activeScope;
    const prevCache = notesCache;
    if (draft.scope !== activeScope) {
      activeScope = draft.scope;
      notesCache = loadBucket(activeScope);
    }
    const rec = plotRecord(draft.id, true);
    if (rec.note !== draft.value) {
      rec.note = draft.value;
      rec.ts = Date.now();
      saveNotes();
      markPending(draft.id, { note: true });
      if (draft.scope === prevScope) pushRecord(draft.id);
    }
    if (draft.scope !== prevScope) {
      activeScope = prevScope;
      notesCache = prevCache;
    } else {
      refreshBadge();
    }
  }

  function switchScope(next) {
    flushNotes();
    saveNotes();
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
    Object.keys(notesCache).forEach(id => { notesCache[id] = cleanRecord(notesCache[id]); });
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

  function reconcileRemote(remote, scope) {
    if (scope && scope !== activeScope) return;
    const all = loadNotes(), pending = pendingFor(activeScope);
    for (const id of new Set([...Object.keys(all), ...Object.keys(remote)])) {
      if (!remote[id] && !pending[id]) delete all[id];
      else all[id] = mergeRecords(all[id], remote[id], pending[id]);
    }
    saveNotes();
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

  function findPlot(id) {
    if (!plotsFc || !id) return null;
    return (plotsFc.features || []).find(ft => ft.properties && ft.properties.id === id) || null;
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

  function addNeighbors(row) {
    if (!map) return;
    if (neighborLayer) { map.removeLayer(neighborLayer); neighborLayer = null; }
    neighborLayer = L.featureGroup().addTo(map);
    const lat = row.lat, lon = row.lon;
    const pad = 0.18;
    const current = currentId;
    (plotsFc.features || []).forEach(ft => {
      const id = ft.properties && ft.properties.id;
      if (!id || id === current) return;
      const box = geomBBox(ft.geometry);
      if (!nearBox(box, lon, lat, pad)) return;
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
    if (findPlot(current)) {
      fetch('snowrecon_neighbors/' + encodeURIComponent(current) + '.geojson')
        .then(response => {
          if (!response.ok) throw new Error('Parcel outlines unavailable');
          return response.json();
        })
        .then(data => {
          if (group !== neighborLayer) return;
          group.addLayer(L.geoJSON(data, {
            interactive: false,
            style: feature => feature.properties.forest
              ? { color: '#ff6e6e', opacity: 0.85, dashArray: '6 4', weight: 1.6 }
              : { color: '#ffffff', opacity: 0.88, weight: 1.35 }
          }));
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
        style: { color: '#22d3ee', weight: 3, opacity: 1, fillColor: '#facc15', fillOpacity: 0.22 }
      }).addTo(map);
      plotLayer.bindTooltip(currentId, { permanent: false, direction: 'top' });
    } else if (row.lat != null && row.lon != null) {
      plotLayer = L.featureGroup([
        L.marker([row.lat, row.lon]).bindTooltip(currentId || 'plot')
      ]).addTo(map);
    }
  }

  function bindNotes(row) {
    const id = typeof row === 'string' ? row : plotId(row);
    if (!id) return;
    if (currentId && currentId !== id) flushNotes();
    currentId = id;
    const notes = document.getElementById('snowNotes');
    const exp = document.getElementById('snowExport');
    if (notes) {
      if (document.activeElement !== notes) notes.value = plotRecord(id).note || '';
      notes.oninput = () => {
        noteDraft = { id: id, scope: activeScope, value: notes.value };
        clearTimeout(noteTimer);
        noteTimer = setTimeout(flushNotes, 200);
      };
      notes.onblur = () => flushNotes();
    }
    if (exp) exp.onclick = () => exportNotes(exp);
    refreshBadge();
  }

  function bindToolbar() {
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
    try { document.execCommand('copy'); done(); } catch (e) { prompt('Copy notes & pins JSON', text); }
    ta.remove();
  }

  function unmountMap() {
    setPinMode(false);
    if (map) {
      try { map.remove(); } catch (e) {}
    }
    map = null; plotLayer = null; neighborLayer = null; pinLayer = null;
    slopeLayer = null; baseLayer = null;
    const wrap = global.document && (document.getElementById('snowMapStage') || document.getElementById('snowMapWrap'));
    if (wrap) wrap.classList.remove('full');
  }

  function unmount() {
    flushNotes();
    unmountMap();
    currentId = null;
    openPinDraft = null;
  }

  async function mount(row) {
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
    setBase('sat');
    slopeLayer = makeSlope().addTo(map);
    addNeighbors(row);
    addCurrentPlot(row);
    drawPins(true);
    fitPlot();
    map.on('click', e => {
      if (!pinMode) return;
      dropPin(e.latlng);
    });
    bindToolbar();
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
      const notes = document.getElementById('snowNotes');
      if (notes && document.activeElement !== notes && !(noteDraft && noteDraft.id === currentId)) {
        notes.value = plotRecord(currentId).note || '';
      }
      drawPins(false);
      refreshBadge();
    }
  }

  function detachSync() {
    syncGen += 1;
    if (syncListenOff) { try { syncListenOff(); } catch (e) {} }
    syncListenOff = null;
    session = null;
    writing = new Set();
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
        const saved = loadBucket(LOCAL_SCOPE);
        if (JSON.stringify(saved[id]) === JSON.stringify(record)) {
          delete saved[id];
          saveBucket(LOCAL_SCOPE, saved);
        }
        if (gen !== syncGen) return;
        loadNotes()[id] = mergeRecords(loadNotes()[id], result.snapshot.val(), pendingFor(activeScope)[id]);
        saveNotes();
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
    if (next !== activeScope) switchScope(next);
    syncError = '';
    function readFailed(err) {
      if (gen !== syncGen) return;
      detachSync();
      syncError = 'Plot notes could not be read from the Sync room. Note writes are paused.';
      if (opts.onError) opts.onError(syncError, err);
    }
    try {
      const remote = await opts.read();
      if (gen !== syncGen) return;
      applyRemote(remote || {}, gen);
      session = opts;
      if (opts.listen) syncListenOff = opts.listen(val => applyRemote(val, gen), readFailed);
    } catch (err) {
      if (gen !== syncGen) return;
      readFailed(err);
      throw err;
    }
    if (gen !== syncGen) return;
    await Promise.all(Object.keys(pendingFor(next)).map(pushRecord));
    if (opts.adoptLocal && gen === syncGen) await adoptLocal(opts, gen);
  }

  function disconnectSync() {
    flushNotes();
    detachSync();
    // Retain the room bucket for offline edits until the next connection.
  }

  function exportObject() {
    flushNotes();
    return { exported_at: new Date().toISOString(), plots: loadNotes() };
  }

  function resetForTests() {
    flushNotes();
    notesCache = null;
    pendingCache = null;
    activeScope = LOCAL_SCOPE;
    currentId = null;
    noteDraft = null;
    openPinDraft = null;
    detachSync();
    syncGen = 0;
  }

  global.SnowReconMap = {
    shadeSlope, load, mount, unmount, bindNotes, plotId, badge, loadNotes, applyRemote,
    exportObject, NOTES_KEY, ROOMS_KEY, attachSync, disconnectSync, flushNotes,
    switchScope, roomScope, mergeRecords, reconcileRemote, resetForTests,
    getScope: () => activeScope, getSyncError: () => syncError, isMapPin
  };
})(typeof window !== 'undefined' ? window : global);
