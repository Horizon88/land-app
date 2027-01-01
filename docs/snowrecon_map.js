/* Interactive Leaflet map for SnowRecon Plot Swipe cards.
   Relative fetches only, so GitHub Pages and rawcdn.githack both work. */
(function (global) {
  // The published Japanese reports share this script. Keep the reviewed reports
  // available for evidence while routing their original bookmarks into Swipe.
  const reports = {
    candidate_book:'top-picks', g02_22_resume:'top-picks', niseko_g02_22:'top-picks',
    fringe_g02_22:'fringe', capacity_new_sites:'capacity-new-sites',
    rankoshi_resume:'rankoshi-resume', ashibetsu_g02_22:'ashibetsu', furano_roads:'furano-roads'
  };
  const report = global.location?.pathname?.match(/\/snowrecon_(\w+)\.html$/);
  if (report && Object.hasOwn(reports, report[1])) {
    const url = new URL(global.location.href);
    if (!url.searchParams.has('evidence') && url.hash !== '#roads') {
      const [id, layers] = url.hash.slice(1).split('?');
      const plot = id || url.searchParams.get('plot') || (report[1] === 'niseko_g02_22' ? 'R96-994343341272' : '');
      if (plot) url.searchParams.set('plot', decodeURIComponent(plot));
      url.pathname = url.pathname.replace(/[^/]+$/, 'index.html');
      url.hash = 'snowrecon-' + reports[report[1]] + (layers ? '?' + layers : '');
      global.location.replace(url);
    }
  }
  const NOTES_KEY = 'snowrecon_map_notes_v1';
  const ROOMS_KEY = 'snowrecon_map_notes_by_room_v1';
  const PENDING_KEY = 'snowrecon_map_notes_pending_v1';
  const LOCAL_SCOPE = 'local';
  const ESRI_SAT = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
  const GSI_PHOTO = 'https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg';
  const GSI_STD = 'https://cyberjapandata.gsi.go.jp/xyz/std/{z}/{x}/{y}.png';
  const OPENTOPO = 'https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png';
  const USGS_TOPO = 'https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}';

  const STYLE = {
    base:{color:'#ffffff'}, skithru:{color:'#35ed89', dashArray:'8 5'},
    parcel:{color:'#ffffff'}, lot:{color:'#f8fafc'}, plot:{color:'#22d3ee'},
    forest:{color:'#ff6e6e', dashArray:'6 4'},
    steep:{color:'#000000'}, returnLine:{color:'#16d766'},
    tbar:{color:'#ffffff', lineCap:'butt'}, lifts:{color:'#ffffff', dashArray:'6 5'},
    returnTrack:{color:'#ff8a00', dashArray:'9 4'},
    route:{color:'#facc15', dashArray:'7 5'},
    // Degrees and unpremultiplied sRGB + alpha bytes. Display only.
    slope:[
      {degrees:18, rgba:[255,220,0,0]},
      {degrees:23, rgba:[255,220,0,112]},
      {degrees:29, rgba:[255,128,0,144]},
      {degrees:35, rgba:[244,32,32,168]},
      {degrees:45, rgba:[150,32,220,195]}
    ]
  };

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
  // The Northwest shard is optional so an unavailable source cannot hide existing cards.
  const northwest = new Map();
  async function appendNorthwest(read, paths, listings, facts, westernListing) {
    const data = await read(paths['#snowrecon-west-us']).catch(() => null);
    if (!Array.isArray(data?.rows)) return;
    northwest.clear();
    const older = listings.filter(r => r.deck === 'west-us');
    const added = data.rows.map(({geometry,...v}) => {
      northwest.set(v.snowrecon_id, v);
      facts.set(v.snowrecon_id, v);
      return {...westernListing(v),westGeometry:geometry};
    });
    const tier = row => {
      const v = facts.get(row.snowrecon_id);
      return ({pass:0,discretion:1,near:2,unverified:3,fail:4})[v.tier ?? v.calibration?.tier] ?? (v.passed ? 0 : 4);
    };
    [...added,...older].sort((a,b) => tier(a)-tier(b)).forEach((row,i) => {
      row.deck_rank = i+1;
      facts.get(row.snowrecon_id).deck_rank = i+1;
    });
    listings.push(...added);
  }

  function northwestBadge(v) {
    if (v.tier === 'Not a lead' || v.tier === 'Owner not checked') return;
    const verdict = document.getElementById('snowVerdict');
    if (!verdict || verdict.querySelector('[data-northwest]')) return;
    const label = {pass:'Pass',discretion:'Discretion',near:'Near miss',unverified:'Unverified'}[v.tier];
    const reason = {floor:'snowline',capacity:'terrain capacity'}[v.binding_gate];
    const badge = document.createElement('span');
    badge.className = 'pill';
    badge.dataset.northwest = v.tier;
    badge.style.color = {pass:'#7ce38b',discretion:'#ffd183',near:'#ffcc80',unverified:'#aecaff'}[v.tier];
    badge.textContent = 'NW · '+v.zone+' · '+label+(reason?' · '+reason:'');
    if (v.discretion) {
      const d = v.discretion;
      const metric = {return:'return',floor:'above-floor vertical',relief:'relief'}[v.binding_gate];
      badge.style.whiteSpace = 'normal';
      badge.textContent += ' · '+metric+' '+d.measured_m+' m — '+d.shortfall_m+' m under '+
        d.threshold_m+' m'+(v.tier==='discretion'?', included by discretion':' · snowline and capacity unverified');
    }
    verdict.prepend(badge);
    const blocker = verdict.querySelector('strong');
    if (blocker) blocker.textContent = 'Title and access unverified';
    const card = document.querySelector('#snow-section-snow .snow-metrics');
    if (!card) return;
    const edge = [v.usfs_adjacent?'USFS':'',v.blm_adjacent?'BLM':''].filter(Boolean).join(' + ');
    const publicLine = document.querySelector('.snow-public-land');
    if (publicLine) publicLine.textContent = (edge || (v.public_adjacent?'Other public land':'No public edge'))+
      ' within 50 m · PAD-US fee land. Private candidate only. Title, access and permits unverified.';
    const capacity = v.active_capacity_days==null?'capacity unverified':v.active_capacity_days.toFixed(2)+' days above floor';
    const detail = document.createElement('div');
    detail.textContent = '4 riders · 6 laps/day · '+capacity+' · 3–5 day target'+(edge?' · '+edge+' within 50 m':'');
    if (!card.textContent.includes('4 riders above floor')) card.insertBefore(detail,card.children[1] || null);
    for (const line of card.children) {
      if (line.textContent.startsWith('Pilot estimates')) line.textContent = 'Pilot estimates · gross 12-rider scenario · '+v.pilot_capacity_days+' days · SNOTEL '+v.station+' · '+v.pilot_storm_days+' days between storms';
    }
    const summary = document.querySelector('#snow-section-snow summary span');
    if (summary) summary.textContent = capacity;
  }

  function plotId(row) {
    return (row && (row.snowrecon_id || row.code)) || '';
  }
  function plotStats(row, facts) {
    const ha = row.surveyArea ? row.surveyArea.area/10000 : row.metrics?.area_ha ?? (row.m2 != null ? row.m2 / 10000 : row.ac * 0.404686);
    const vertical = facts.drop ?? row.metrics?.vertical_m ?? facts.relief_m ?? row.mt_vert;
    const stats = [];
    if (Number.isFinite(ha) && ha > 0) stats.push(ha.toFixed(1) + ' ha');
    if (Number.isFinite(vertical)) stats.push(Math.round(vertical) + ' m vertical');
    return stats;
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

  function landGeometry(row) {
    if(row.surveyArea) return row.surveyArea.geometry;
    if(row.plotGeometry || row.westGeometry) return row.plotGeometry || row.westGeometry;
    const ft=plotsFc?.features.find(f=>f.properties?.id===row.snowrecon_id);
    return plotBoundary(row,ft,parcelsFc?.features||[])?.geometry;
  }

  function findPlot(id) {
    const row = map?._snowRow;
    if (row?.surveyArea && row.snowrecon_id===id)
      return {type:'Feature',properties:{id},geometry:row.surveyArea.geometry||row.surveyArea.window};
    if (row?.plotGeometry && row.snowrecon_id === id) {
      return {type:'Feature', properties:{id}, geometry:row.plotGeometry};
    }
    if (row?.deck === 'west-us' && row.snowrecon_id === id && row.westGeometry) {
      return {type:'Feature', properties:{id}, geometry:row.westGeometry};
    }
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
        slopeColor(degrees, pixels, k);
      }
    }
  }

  // Write directly into ImageData to avoid allocating an array per pixel.
  function slopeColor(degrees, pixels, k) {
    const stops = STYLE.slope;
    let j = 1;
    while (j < stops.length - 1 && degrees > stops[j].degrees) j++;
    const a = stops[j - 1], b = stops[j];
    const t = Math.max(0, Math.min(1, (degrees - a.degrees) / (b.degrees - a.degrees)));
    for (let c = 0; c < 4; c++) pixels[k + c] = a.rgba[c] + (b.rgba[c] - a.rgba[c]) * t;
  }

  function slopeLegend() {
    const stops = STYLE.slope;
    const start = stops[0].degrees, end = stops[stops.length - 1].degrees;
    const position = d => (d - start) * 100 / (end - start) + '%';
    const colors = stops.map(({degrees,rgba:[r,g,b,a]}) =>
      'rgba('+[r,g,b,a/255]+') '+position(degrees));
    const labels = stops.map(({degrees:d}) =>
      '<span style="position:absolute;left:'+position(d)+';transform:translateX(-50%)">'+
      d+'°'+(d === end ? '+' : '')+'</span>');
    return '<span class="snow-slope-key" style="display:block;padding:5px 18px;background:#101e2a;color:white;border-radius:5px;font:12px/16px system-ui;width:180px;box-sizing:content-box">'+
      '<span style="display:block;height:9px;background:linear-gradient(to right,'+colors.join(',')+')"></span>'+
      '<span style="display:block;position:relative;height:16px">'+labels.join('')+'</span></span>';
  }

  function makeSlope({inlineLegend = false} = {}) {
    const layer = L.gridLayer({
      maxNativeZoom: 15, maxZoom: 19, zIndex: 250,
      className: 'snow-steepness', attribution: 'Elevation © Mapzen / AWS Terrain Tiles'
    });
    // Standalone reports and review maps have no layer panel of their own.
    if (!inlineLegend) {
      const key = L.control({position:'bottomleft'});
      key.onAdd = () => {
        const el = L.DomUtil.create('div');
        el.style.pointerEvents = 'none';
        el.innerHTML = slopeLegend();
        return el;
      };
      layer.on('add', () => key.addTo(layer._map));
      layer.on('remove', () => key.remove());
    }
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
      btn.textContent = pinMode ? 'Tap map' : 'Add pin';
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

  function whenParcelsVisible(target, load) {
    if (readLand().parcels) load();
    else target.once('showparcels', load);
  }

  function addNeighbors(row, inventory, fallback) {
    if (!map) return;
    if (neighborLayer) { map.removeLayer(neighborLayer); neighborLayer = null; }
    neighborLayer = L.featureGroup().addTo(map);
    if (row.site?.representative===row.snowrecon_id && row.site?.return_line) {
      neighborLayer.addLayer(L.geoJSON({type:'LineString',coordinates:row.site.return_line},{
        interactive:false,style:{className:'assembly-return',color:'#00e5c0',weight:4,opacity:1}
      }));
    }
    if (row.studyRoutes) {
      neighborLayer.addLayer(L.geoJSON({type:'LineString',coordinates:row.studyRoutes.ski},{
        interactive:false,style:{className:'study-return',color:'#00e5c0',weight:4,opacity:1}
      }));
      neighborLayer.addLayer(L.geoJSON({type:'LineString',coordinates:row.studyRoutes.road},{
        interactive:false,style:{className:'private-road',color:'#ffcf55',weight:4,opacity:1,dashArray:'6 4'}
      }));
    }
    if (row.westNeighbors) {
      // Shadow sites include local boundaries even outside the live parcel tile index.
      (row.r2State ? neighborLayer : fallback).addLayer(L.geoJSON(row.westNeighbors, {
        interactive:false, style:{color:STYLE.parcel.color, weight:1.35, opacity:0.9, fill:false, className:'mt-neighbors'}
      }));
    }
    const lat = row.lat, lon = row.lon;
    const outlines = row.review?.map?.outlines ?? row.review?.neighbors;
    if (outlines?.type || outlines?.[0]?.type) {
      fallback.addLayer(L.geoJSON(outlines, {
        interactive:false, style:{color:STYLE.parcel.color, weight:1.35, fill:false, className:'review-neighbors'}
      }));
    }
    const pad = 0.18;
    const current = currentId;
    (plotsFc.features || []).forEach(ft => {
      const id = ft.properties && ft.properties.id;
      if (!id || id === current) return;
      // Never redraw the raw sampling strips as adjoining parcels.
      if (ft.properties.deck==='north44'){
        const geometry=inventory.find(r=>r.snowrecon_id===id)?.surveyArea?.geometry;
        if(!geometry) return;
        ft={...ft,geometry};
      }
      if (!rankoshiLots.has(id) && !nearBox(geomBBox(ft.geometry), lon, lat, pad)) return;
      if (id.startsWith('MT-U') || ft.properties.deck === 'japan' || rankoshiLots.has(id)) {
        ft = plotBoundary(inventory.find(r => r.snowrecon_id === id), ft, parcelsFc.features);
        if (!ft) return;
      }
      if (rankoshiLots.has(id) && !nearBox(geomBBox(ft.geometry), lon, lat, pad)) return;
      const layer = L.geoJSON(ft, {
        style: { className:"map-neighbor", color: STYLE.parcel.color, weight: 1.4, opacity: 0.9, fillColor: STYLE.parcel.color, fillOpacity: 0.04 },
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
    const nw = northwest.has(current);
    if (row.neighborFile) {
      whenParcelsVisible(map, () => fetch(row.neighborFile).then(response => {
        if (!response.ok) throw new Error('Parcel outlines unavailable');
        return response.json();
      }).then(lines => {
        if (group !== neighborLayer) return;
        fallback.addLayer(L.geoJSON(lines, {interactive:false, style:{className:"map-neighbor",color:STYLE.parcel.color,weight:1.35}}));
        bringFront(plotLayer);
      }).catch(err => console.warn('SnowRecon', err)));
    } else if (!row.review && !row.edge && (nw || currentPlot || (row.deck !== 'resort-belt' && (current?.startsWith('MT-U') || japan)))) {
      // Japan bundles also verify the selected face and supply independent forest lines.
      const loadLines = () => fetch((nw ? 'snowrecon_us/panhandle/neighbors/' : 'snowrecon_neighbors/') + encodeURIComponent(current) + '.geojson')
        .then(response => {
          if (!response.ok) throw new Error('Parcel outlines unavailable');
          return response.json();
        })
        .then(data => {
          if (group !== neighborLayer) return;
          // Older western bundles include short edges rounded to a single point.
          for (const {geometry} of (nw ? [] : data.features)) {
            if (geometry.type === 'MultiLineString') {
              geometry.coordinates = geometry.coordinates.filter(line =>
                line.some(([x,y]) => x !== line[0][0] || y !== line[0][1]));
            }
          }
          // Forest overlays are independent of the cadastral fallback.
          if (!nw) group.addLayer(L.geoJSON(data, {
            filter: feature => !!feature.properties.forest,
            interactive:false, style:{...STYLE.forest, opacity:0.85, weight:1.6}
          }));
          fallback.addLayer(L.geoJSON(data, {
            filter: feature => nw || !feature.properties.forest,
            interactive: false,
            style: { className:"map-neighbor", color: STYLE.parcel.color, opacity: 0.88, weight: 1.35 }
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
      if (japan) loadLines();
      else whenParcelsVisible(map, loadLines);
    }
    (parcelsFc.features || []).forEach(ft => {
      const box = geomBBox(ft.geometry);
      if (!nearBox(box, lon, lat, pad)) return;
      const layer = L.geoJSON(ft, {
        style: { className:ft.properties?.id === current ? "selected-lot" : "map-neighbor", color: STYLE.lot.color, weight: 1, opacity: 0.75, fill: false },
        onEachFeature: (f, lyr) => {
          const label = (f.properties && (f.properties.label || f.properties.chiban || f.properties.code)) || 'parcel';
          lyr.bindTooltip(label, { sticky: true, direction: 'top' });
        }
      });
      neighborLayer.addLayer(layer);
    });
  }

  function stationMarker(row) {
    if (row.batch?.lane !== 'restation' || !Number.isFinite(row.lat) || !Number.isFinite(row.lon)) return null;
    return L.marker([row.lat, row.lon]).bindTooltip('DEM1A station · ' + row.osm_road_m + ' m to road');
  }

  function addCurrentPlot(row) {
    if (plotLayer) { map.removeLayer(plotLayer); plotLayer = null; }
    const ft = findPlot(currentId);
    if (ft) {
      // Also runs when late cadastral linework verifies a Japanese boundary.
      map._onPlotGeometry?.(ft.geometry, row.searchOnly);
      const members = row.members || row.nevada?.parcel_shapes;
      const searchStyle={className:'map-search',color:'#ffc857',weight:2,dashArray:'7 6',fill:false,opacity:.95};
      plotLayer = L.geoJSON(members || ft, {
        smoothFactor:0,
        style: row.searchOnly ? searchStyle : members ? {...STYLE.parcel, weight:1.35, className:row.review?'review-member':'nevada-member', fillColor:STYLE.route.color, fillOpacity:0.055} : { className:'map-outline', color: row.westNeighbors || ['honshu','hokkaido-batch'].includes(row.deck) ? STYLE.parcel.color : STYLE.plot.color, weight: 3, opacity: 1, fillColor: STYLE.route.color, fillOpacity: 0.055 }
      }).addTo(map);
      if(row.surveyArea?.geometry){
        for(const lot of row.surveyArea.lots){
          if(row.surveyArea.lots.length>1) plotLayer.addLayer(L.geoJSON(lot.geometry,
            {interactive:false,style:{className:'selected-lot',color:STYLE.parcel.color,weight:1,fill:false}}));
        }
        plotLayer.addLayer(L.geoJSON(row.surveyArea.window,{interactive:false,style:searchStyle}));
      }
      if (row.edge) {
        plotLayer.setStyle({opacity:0,fill:false,interactive:false});
        row.edge.lots.forEach((p,i)=>{
          const lot=L.geoJSON(p.geometry,{style:{...(i?STYLE.skithru:STYLE.base),className:i?'':'map-outline',weight:3,fillOpacity:0.08}});
          lot.bindTooltip(p.地番+(i?' · protected, no clearing':' · base'),{sticky:true});
          plotLayer.addLayer(lot);
        });
        L.circleMarker([row.lat,row.lon],{radius:5,color:'#fff',fillColor:'#102436',fillOpacity:1})
          .bindTooltip('DEM1A low on base').addTo(plotLayer);
      }
      if (row.wySweep) plotLayer.setStyle({...STYLE.parcel, fill:false});
      if (members || row.wySweep) {
        plotLayer.addLayer(L.geoJSON(ft, {interactive:false, style:{
          className:"map-outline", color:STYLE.plot.color, weight:3, opacity:1, fill:false, smoothFactor:0
        }}));
      }
      // Draw individual cadastral rings over the cyan footprint.
      const wave = waveTwo.get(currentId);
      if (wave) wave.parcels.forEach((geometry,i) => {
        const lot = L.geoJSON(geometry, {style:{className:"selected-lot",color:STYLE.parcel.color,weight:1.75,opacity:1,fill:false}});
        lot.bindTooltip(wave.parcel.split(' + ')[i], {sticky:true});
        plotLayer.addLayer(lot);
      });
      if (row.handoff_lane === 'bst' || row.batch?.lane === 'trim-bst' || (row.batch?.lane === 'doyu-outside' && row.skithru_parcels?.length)) {
        const layer = plotLayer;
        beltOverlay(currentId).then(data => {
          if (layer !== plotLayer) return;
          layer.setStyle({opacity:0,fillOpacity:0});
          if (data.lines.dropped) layer.addLayer(L.geoJSON(data.lines.dropped, {style:{...STYLE.forest, weight:3, fill:false}}));
          for (const kind of ['base','skithru']) {
            layer.addLayer(L.geoJSON(data.lines[kind], {style:{...STYLE[kind], className:kind==='base'?'map-outline':'', weight:3, fill:false}}));
          }
        }).catch(() => layer.setStyle({color:'#999',fillOpacity:0}));
      }
      if (row.deck === 'honshu' && row.t === 'OSM footprint, not a parcel') {
        L.marker([row.lat, row.lon]).addTo(plotLayer);
      }
      if(map._alternatives?.length){
        const context=L.geoJSON(map._alternatives,{interactive:false,smoothFactor:0,
          style:{className:'land-alternative',color:'#ffd783',weight:2,dashArray:'6 5',fill:false}});
        plotLayer.addLayer(context);
        context.bringToBack();
      }
      if (!row.edge) plotLayer.bindTooltip(currentId, { permanent: false, direction: 'top' });
      // Keep internal boundaries visible inside a contiguous assembly.
      const nw = northwest.get(currentId);
      if (nw) nw.parcels.forEach((geometry,i) => {
        const lot = L.geoJSON(geometry, {style:{className:"selected-lot",color:STYLE.parcel.color,weight:1.75,opacity:1,fill:false}});
        lot.bindTooltip(nw.parcel.split(' + ')[i], {sticky:true});
        plotLayer.addLayer(lot);
      });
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

  const waveTwo = new Map();
  async function westernDeck(read, shards) {
    const sources = await Promise.allSettled(shards['#snowrecon-west-us'].map(path => read(path)));
    const rows = sources.flatMap(s => Array.isArray(s.value?.rows) ? s.value.rows : []);
    // Adjoining variants from one seed share the same clipped parcel lines.
    for (const {value} of sources) {
      if (value?.contexts) for (const row of value.rows) row.neighbors = value.contexts[row.seed];
    }
    const sites=sources.find(s=>Array.isArray(s.value?.sites) && s.value?.weights)?.value.sites || [];
    const index=new Map(rows.map(v=>[v.snowrecon_id,v]));
    for(const access of sources.find(s=>Array.isArray(s.value?.paths))?.value.paths || []){
      const row=index.get(access.representative);
      if(row) row.winterAccess=access;
    }
    sites.forEach((site,i)=>{
      if (!site.members?.every(id=>index.has(id)) || !site.members.includes(site.representative)) return;
      const entry={...site,rank:i+1};
      for(const id of site.members) index.get(id).site=entry;
    });
    const adjustments = sources.find(s=>s.value?.adjustments)?.value.adjustments || {};
    for (const v of rows) {
      const update = adjustments[v.snowrecon_id];
      // A calibrated shortfall supersedes the older whole-metre adjustment.
      if (update && !v.calibration?.shortfall) Object.assign(v,update,{zone:v.area,parcels:[v.geometry]});
    }
    const order = v => ({pass:0, discretion:1, near:2, unverified:3, fail:4})[v.tier ?? v.calibration?.tier] ?? (v.passed ? 0 : 5);
    // Stable sorting keeps the original order within each tier. Combined ranks change.
    // Keep each original group of western cards in place, ordering only #240 variants.
    const ranked=rows.filter(v=>v.site).sort((a,b)=>a.site.rank-b.site.rank ||
      Number(b.snowrecon_id===b.site.representative)-Number(a.snowrecon_id===a.site.representative));
    let pos=0;
    rows.forEach((v,i)=>{ if(v.site) rows[i]=ranked[pos++]; });
    rows.sort((a,b) => order(a)-order(b));
    rows.forEach((v,i) => {
      v.deck_rank = i+1;
      if (v.wave === 2 || v.wave === 'rich' || v.wave === 'truckee' || (adjustments[v.snowrecon_id] && !v.calibration?.shortfall)) waveTwo.set(v.snowrecon_id, v);
    });
    return {rows};
  }

  function waveBadge(v) {
    if (v.tier === 'Owner not checked') return;
    const verdict = document.getElementById('snowVerdict');
    if (!verdict || verdict.querySelector('[data-wave-tier]')) return;
    const label = {pass:'Pass',discretion:'Discretion',near:'Near miss',unverified:'Unverified'}[v.tier];
    const reason = {intermediate:'15–25° return',floor:'snowline',capacity:'terrain capacity'}[v.binding_gate];
    const badge = document.createElement('span');
    badge.className = 'pill';
    badge.dataset.waveTier = v.tier;
    badge.style.color = {pass:'#7ce38b',discretion:'#ffd183',near:'#ffcc80',unverified:'#aecaff'}[v.tier];
    badge.textContent = (v.wave===2?'Wave 2 · ':'Western · ')+v.zone+' · '+label+(reason?' · '+reason:'');
    if (v.wave === 'truckee') {
      badge.style.whiteSpace = 'normal';
      if (v.mapped_lifts) badge.textContent += ' · Mapped lifts · control only';
      badge.textContent += ' · '+v.drop+' m relief · '+v.vert_above_snowline_m+' m above floor · '+v.return_15_25_m+' m return';
    }
    if (v.discretion) {
      const d = v.discretion;
      const metric = {return:'return',floor:'above-floor vertical',relief:'relief'}[v.binding_gate];
      badge.style.whiteSpace = 'normal';
      badge.textContent += ' · '+metric+' '+d.measured_m+' m — '+d.shortfall_m+' m under '+
        d.threshold_m+' m'+(v.tier==='discretion'?', included by discretion':' · snowline and capacity unverified');
    }
    verdict.prepend(badge);
    const blocker = verdict.querySelector('strong');
    if (blocker) blocker.textContent = 'Title and access unverified';
    const card = document.querySelector('#snow-section-snow .snow-metrics');
    if (!card) return;
    const edge = [v.usfs_adjacent?'USFS':'',v.blm_adjacent?'BLM':''].filter(Boolean).join(' + ');
    const detail = document.createElement('div');
    detail.textContent = '4 riders · 6 laps/day · '+(v.active_capacity_days==null?'above-floor capacity unverified':
      v.active_capacity_days.toFixed(2)+' days above floor · '+v.ski_ac_above_floor.toFixed(1)+' skiable ac')+
      (edge?' · '+edge+' within 50 m':'');
    if (!card.textContent.includes('4 riders above floor')) card.insertBefore(detail, card.children[1] || null);
    // The legacy card has a binary verdict and describes the separate gross scenario.
    for (const line of card.children) {
      if (line.textContent.startsWith('Pilot estimates')) line.textContent = 'Pilot estimates · gross 12-rider scenario · '+v.pilot_capacity_days+' days · SNOTEL '+v.station+' · '+v.pilot_storm_days+' days between storms';
    }
    const summary = document.querySelector('#snow-section-snow summary span');
    if (summary) summary.textContent = 'Above-floor vertical · '+(v.vert_above_snowline_m==null?'unverified':v.vert_above_snowline_m+' m');
  }

  let easementLabels;
  function showEasementLabel(id) {
    const card=document.querySelector?.('#triageCard');
    if (!card || typeof fetch !== 'function') return;
    easementLabels ??= fetch('snowrecon_us/easement-labels/cards.json')
      .then(r=>r.ok?r.json():{}).catch(()=>({}));
    easementLabels.then(rows=>{
      if (id!==currentId || !card.isConnected || !Object.hasOwn(rows,id) ||
          card.querySelector('[data-easement-label]')) return;
      const panel=document.createElement('section');
      panel.className='snow-metrics';
      panel.dataset.easementLabel=id;
      panel.style.overflowWrap='anywhere';
      const [first,...rest]=rows[id];
      panel.textContent=first;
      if (rest.length) {
        const details=document.createElement('details');
        const summary=document.createElement('summary');
        summary.textContent='Easement comparison';
        details.append(summary);
        for (const line of rest) {
          const p=document.createElement('p');
          p.textContent=line;
          details.append(p);
        }
        panel.append(details);
      }
      // A historical single-source figure can read as an all-layer clearance.
      for (const line of card.querySelectorAll('[data-sale-title] div')) {
        if (line.textContent.includes('Mapped easement share ')) {
          line.textContent=first.includes('terms unverified —') && line.textContent.includes('Mapped easement share 0.00%')
            ? line.textContent.replace('Mapped easement share 0.00%.','See conservation layers for current coverage.')
            : 'Earlier title screen · '+line.textContent;
        }
      }
      const anchor=card.querySelector('.snow-access, [data-lead-title], [data-sale-title]');
      if (anchor) anchor.after(panel);
      else card.append(panel);
    });
  }

  let topLeadData;
  function topLead(id) {
    if (!/^(UT-|NV-ELKO-|FSE-)/.test(id)) return null;
    topLeadData ??= fetch('snowrecon_us/top-leads/cards.json')
      .then(r=>r.ok?r.json():{}).catch(()=>({}));
    return topLeadData.then(rows=>Object.hasOwn(rows,id)?rows[id]:null);
  }
  function showTopLead(id) {
    const target=document.querySelector?.('#triageCard [data-lead-title], #triageCard [data-sale-title]');
    if (!target) return;
    topLead(id)?.then(record=>{
      if (!record || !target.isConnected || id!==currentId || target.previousElementSibling?.hasAttribute('data-top-lead')) return;
      const panel=document.createElement('section');
      panel.className='snow-metrics';
      panel.dataset.topLead=id;
      panel.style.overflowWrap='anywhere';
      const heading=document.createElement('strong');
      heading.textContent='Original lots · records review';
      panel.append(heading);
      for (const text of record.lines) {
        const line=document.createElement('div');
        line.textContent=text;
        panel.append(line);
      }
      const link=document.createElement('a');
      link.href='snowrecon_us/top-leads/'+encodeURIComponent(id)+'.json';
      link.textContent='Lot records, crossing chain and sources';
      panel.append(link);
      // Keep the PAD-US fallback until the current layout's multi-layer review loads.
      const card=target.closest('#triageCard');
      if (record.overlap.length) {
        for (const line of card.querySelectorAll('[data-sale-title] > div, [data-us-gap] > div')) {
          const revised=line.textContent.replace(/Mapped easement (?:share|overlap) \d+(?:\.\d+)?%(?:\.|\s*·)\s*/, '');
          if (revised!==line.textContent) line.textContent=revised;
        }
        for (const line of card.querySelectorAll('[data-dd-west] > div')) {
          if (line.textContent.startsWith('No PAD-US easement intersection')) line.hidden=true;
        }
      }
      target.before(panel);
    });
  }

  let comparisonRecords;
  function showComparisonRecords(id) {
    if (!/^(UT-|FSE-|OBW-UT-)/.test(id)) return;
    const target=document.querySelector?.('#triageCard [data-lead-title], #triageCard [data-sale-title]');
    if (!target) return;
    comparisonRecords ??= fetch('snowrecon_us/handoff-dd/cards.json')
      .then(r=>r.ok?r.json():{}).catch(()=>({}));
    comparisonRecords.then(rows=>{
      const card=target.closest('#triageCard');
      if (!card || !target.isConnected || id!==currentId || !Object.hasOwn(rows,id) || card.querySelector('[data-handoff-dd]')) return;
      const record=rows[id], panel=document.createElement('section');
      panel.className='snow-metrics';
      panel.dataset.handoffDd=id;
      panel.style.overflowWrap='anywhere';
      function add(tag,text) {
        const item=document.createElement(tag);
        item.textContent=text;
        panel.append(item);
        return item;
      }
      if(record.original)add('div',record.original);
      if(record.lines.length){
        add('strong','Alternative lots · records review');
        for(const line of record.lines)add('div',line);
        add('a','Lot evidence and approach').href='snowrecon_us/handoff-dd/'+encodeURIComponent(id)+'.json';
      }else{
        add('a','County sources').href='snowrecon_us/handoff-dd/owners.json';
      }
      (card.querySelector('[data-top-lead]')||target).before(panel);
    });
  }

  let singlesRecords;
  function showSinglesRecords(id) {
    if (!/^(UT-CACHE-|FSE-MonteCristo-|NV-ELKO-|OBW-UT-)/.test(id)) return;
    const target=document.querySelector?.('#triageCard [data-lead-title], #triageCard [data-sale-title]');
    if (!target) return;
    singlesRecords ??= fetch('snowrecon_us/singles-dd/cards.json')
      .then(r=>r.ok?r.json():{}).catch(()=>({}));
    singlesRecords.then(rows=>{
      const card=target.closest('#triageCard');
      if (!card || !target.isConnected || id!==currentId || !Object.hasOwn(rows,id) || card.querySelector('[data-singles-dd]')) return;
      for (const option of rows[id]) {
        const panel=document.createElement('section');
        panel.className='snow-metrics';
        panel.dataset.singlesDd=option.key;
        panel.style.overflowWrap='anywhere';
        const heading=document.createElement('strong');
        heading.textContent=option.heading;
        panel.append(heading);
        for (const text of option.lines) {
          if (id==='UT-CACHE-17-009-0001--17-009-0002' && text.startsWith('Approach ')) {
            const note=document.createElement('strong');
            note.textContent='Earlier UDOT-only check';
            panel.append(note);
          }
          const line=document.createElement('div');
          line.textContent=text;
          panel.append(line);
        }
        const link=document.createElement('a');
        link.href='snowrecon_us/singles-dd/'+encodeURIComponent(option.key)+'.json';
        link.textContent='Option evidence and sources';
        panel.append(link);
        target.before(panel);
      }
    });
  }

  let lotFlags;
  function showLotFlags(id) {
    const body=document.querySelector?.('#triageCard .snow-body');
    if (!body || !/^(ASM-MT-|MT-|W2-MT-|NW-ID-|CW-MT-|OBW-(ID|UT)-|FSE-|UT-|NV-ELKO-7070007-7080091$)/.test(id)) return;
    lotFlags ??= fetch('snowrecon_us/lot-flags/cards.json')
      .then(r=>r.ok?r.json():{}).catch(()=>({}));
    lotFlags.then(rows=>{
      if (!body.isConnected || id!==currentId || !Object.hasOwn(rows,id) || body.querySelector('[data-lot-flags]')) return;
      const panel=document.createElement('section');
      panel.className='snow-metrics';
      panel.dataset.lotFlags=id;
      panel.style.overflowWrap='anywhere';
      function add(tag,text) {
        const item=document.createElement(tag);
        item.textContent=text;
        panel.append(item);
        return item;
      }
      const record=rows[id];
      add('strong',record.layouts?'Building and value flags · advisory only':'County records recheck');
      for(const text of record.lines) add(text.endsWith(' lots')?'strong':'div',text);
      if(record.layouts) add('a','Lot sources and value thresholds').href='snowrecon_us/lot-flags/lots.json';
      if(record.retry) add('a',' County recheck evidence').href='snowrecon_us/lot-flags/retries.json';
      const story=body.querySelector('[data-story]');
      if (story) story.after(panel);
      else body.prepend(panel);
    });
  }

  let topFiveRecords;
  function showTopFive(id) {
    const body=document.querySelector?.('#triageCard .snow-body');
    if (!body || !/^(MB-|NW-ID-|WEC-|NV-ELKO-|W2-MT-|MT-24AF4791F228FF97$)/.test(id)) return;
    topFiveRecords ??= fetch('snowrecon_us/top5-pair/cards.json')
      .then(r=>r.ok?r.json():{}).catch(()=>({}));
    topFiveRecords.then(rows=>{
      if (!body.isConnected || id!==currentId || !Object.hasOwn(rows,id) || body.querySelector('[data-top5-dd]')) return;
      const panel=document.createElement('section');
      panel.className='snow-metrics';
      panel.dataset.top5Dd=id;
      panel.style.overflowWrap='anywhere';
      function add(tag,text) {
        const item=document.createElement(tag);
        item.textContent=text;
        panel.append(item);
        return item;
      }
      const record=rows[id];
      add('strong',record.heading+' · records review · 31 Dec 2026');
      for (const line of record.lines) add('div',line);
      add('a','Parcel and road evidence').href=record.evidence;
      add('a',' · Unsent county packet').href='snowrecon_us/top5-pair/'+record.packet;
      if (record.contacts) add('a',' · Neighbour audit').href=record.contacts;
      if (record.external) add('a',' · Nine-lot review').href=record.external;
      const story=body.querySelector('[data-story]');
      if (story) story.after(panel);
      else body.prepend(panel);
    });
  }

  const rankFiles=new Map();
  function showRankPanel(id,folder,attribute,label) {
    const body=document.querySelector?.('#triageCard .snow-body');
    if (!body) return;
    if (!rankFiles.has(folder)) rankFiles.set(folder,fetch('snowrecon_us/'+folder+'/cards.json')
      .then(r=>r.ok?r.json():{}).catch(()=>({})));
    rankFiles.get(folder).then(rows=>{
      if (!body.isConnected || currentId!==id || !rows[id] || body.querySelector('['+attribute+']')) return;
      const panel=document.createElement('section');
      panel.setAttribute(attribute,id);
      if (attribute==='data-western-rank' && ['MT-O70','UT-WEBER-230440009--230440010','UT-IRON-D-0316-0319-0000'].includes(id)) {
        const historical=document.createElement('div');
        historical.textContent='Earlier terrain screen · see the parcel check above for current verification';
        panel.append(historical);
      }
      panel.className='snow-metrics';
      panel.style.overflowWrap='anywhere';
      for (const [i,text] of rows[id].lines.entries()) {
        const item=document.createElement(i?'div':'strong');
        item.textContent=text;
        panel.append(item);
      }
      const link=document.createElement('a');
      link.href='snowrecon_us/'+folder+'/'+id+'.json';
      link.textContent=label;
      panel.append(link);
      // Fetches can complete in any order. Keep the latest evidence first.
      const order=['data-us72','data-west67','data-ut65','data-ut63','data-ut-follow','data-capacity-review','data-block-review','data-parcel-review','data-western-rank'];
      const previous=order.slice(0,order.indexOf(attribute)).reverse()
        .map(key=>body.querySelector('['+key+']')).find(Boolean);
      if (previous) previous.after(panel);
      else body.prepend(panel);
    });
  }
  const blockReviewIds=new Set(["UT-WEBER-230440009--230440010", "UT-IRON-D-0316-0319-0000", "UT-WEBER-230120211--231280034", "UT-SEVIER-5-79-1--5-79-2", "ASM-ID-1A879EAD67FA1217", "NW-ID-RP59N03W010001A", "RICH-UT-RICH-26-24-000-0001", "NW-ID-RP59N02W080002A", "NW-ID-RP62N02W210000A", "NW-ID-RP59N02W040001A", "NW-ID-RP61N01W210010A"]);
  const capacityReviewIds=new Set(["UT-WEBER-230440009--230440010", "UT-IRON-D-0316-0319-0000", "UT-WEBER-230120211--231280034", "RICH-UT-RICH-26-24-000-0001", "UT-SANJUAN-27S25E030000", "UT-SEVIER-5-80-1--5-80-2", "UT-SEVIER-4-343-6--4-343-7", "UT-BEAVER-0100100059"]);
  const utFollowIds=new Set(["UT-WEBER-230440009--230440010", "RICH-UT-RICH-26-24-000-0001", "UT-IRON-D-0316-0319-0000", "RICH-UT-WEBER-230110005", "UT-SEVIER-4-344-1--4-344-7", "UT-SEVIER-5-82-5--5-83-1", "UT-SEVIER-5-80-6", "UT-PIUTE-04-0005-0440"]);
  const ut63Ids=new Set(["RICH-UT-WEBER-230110005", "RICH-UT-RICH-26-24-000-0001", "UT-SEVIER-4-343-3--4-343-4", "UT-WASATCH-00-0013-3368", "UT-WASATCH-00-0020-1820--00-0020-1821", "UT-SEVIER-5-2-14--5-2-3"]);
  const ut65Ids=new Set(["RICH-UT-WEBER-230110005", "UT-SEVIER-4-275-5", "UT-SUMMIT-PCH-2-D", "UT-WASATCH-00-0007-8597", "UT-SEVIER-5-80-8--5-80-9", "UT-SANJUAN-27S25E060000--27S25E062400", "UT-SANPETE-6238--6239", "UT-SEVIER-4-158-1--4-158-6", "UT-SEVIER-5-79-4--5-80-7"]);
  const west67Ids=new Set(["RICH-UT-WEBER-230110005", "SC-53077-15131941001-15133011001", "WEC-41037-38S20E000001900-38S20E000004900", "NW-ID-RP58N02W042400A-RP58N02W044200A", "WW-53041-037550000000", "SC-53077-16142111001-16142811001", "WEC-06049-026-010-022-000-026-030-006-000", "WEC-41037-39S20E000004200-39S20E000004301", "EOR-41025-31S34E000000700-31S34E000000800", "EOR-41025-36S32VE000000500", "EOR-41063-200954-3000-201009-9100", "EOR-41023-14S32E00400-14S32E01704", "NV-SHADOW-AE81907E11771EA2", "UT-SEVIER-5-82-3--5-82-4", "EOR-41023-09S27E04200-10S27E00601", "EOR-41023-12S33E02700-12S33E03200", "EOR-41063-197629-1502-197681-2400", "NW-ID-RP59N01W192100A-RP59N01W194200A-RP59N01W194650A", "SC-53039-05111900000100-05111900000200", "UT-WASATCH-00-0017-2499", "WEC-41037-39S20E000002400-39S21E000002100", "EOR-41001-09S44E03300-09S44E03700", "EOR-41025-32S33E000000402-32S33E000000800", "UT-SEVIER-5-79-5--5-79-9", "EOR-41023-12S29E00800-12S29E01903", "EOR-41023-12S31E00800-12S31E01900", "EOR-41023-14S32E00201-14S32E01706", "WEC-53037-20-17-22000-0003-20-17-22030-0001", "NV-SHADOW-CBE18A0925A0C721", "WEC-53037-20-16-11000-0001-20-16-12000-0001", "EOR-41025-32S33E000000401-32S33E000000600", "SC-41065-3S_14E_0_2300-3S_14E_0_2400", "SC-53039-04112700000900-04112800000100", "WEC-41037-36S20E000000101-36S21E000002000", "UT-SEVIER-4-158-2--4-158-3", "UT-SEVIER-5-83-2--5-83-3"]);
  function showParcelReview(id) {
    if (id==='UT-CACHE-17-008-0003--17-009-0004') showRankPanel(id,'us72','data-us72','Cache ownership, access and terrain evidence');
    if (west67Ids.has(id)) showRankPanel(id,'west67','data-west67','Snow floor and parcel evidence');
    if (ut65Ids.has(id)) showRankPanel(id,'ut65','data-ut65','House, terrain and resort evidence');
    if (ut63Ids.has(id)) showRankPanel(id,'ut63','data-ut63','Utah checks and outstanding questions');
    if (utFollowIds.has(id)) showRankPanel(id,'ut-follow','data-ut-follow','Boundary, parcel and terrain evidence');
    if (capacityReviewIds.has(id)) showRankPanel(id,'weber-capacity','data-capacity-review','Layout and source evidence');
    if (blockReviewIds.has(id)) showRankPanel(id,'weber-blocks','data-block-review','Ownership blocks and terrain evidence');
    if (['MT-O70','UT-WEBER-230440009--230440010','UT-IRON-D-0316-0319-0000','CW-ID-RP37N05E120001','ASM-ID-799497B29AD7CDC1','OBW-ID-6F1190BF641EAA5E','IDS-RP41N02E280001','IDS-RP15N04E330006-RP15N04E331805','OBW-ID-C277CE1D6F9E563B'].includes(id))
      showRankPanel(id,'ut-verify','data-parcel-review','Parcel evidence and layout ledger');
  }
  function showWesternRank(id) {
    if (!['MT-O64','MT-O79','MT-O70','UT-WEBER-230440009--230440010','UT-IRON-D-0316-0319-0000'].includes(id)) return;
    showRankPanel(id,'rank-w-mt-ut','data-western-rank','Lot contacts and lidar measurements');
  }

  function bindNotes(row) {
    const id = typeof row === 'string' ? row : plotId(row);
    if (!id) return;
    showTopLead(id);
    showEasementLabel(id);
    showComparisonRecords(id);
    showSinglesRecords(id);
    showLotFlags(id);
    showTopFive(id);
    showWesternRank(id);
    showParcelReview(id);
    if (waveTwo.has(id)) waveBadge(waveTwo.get(id));
    if (currentId && currentId !== id) flushNotes();
    currentId = id;
    if (northwest.has(id)) northwestBadge(northwest.get(id));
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
  const beltOverlay = id => overlay((id.startsWith('HB-')?'snowrecon_batch/':'snowrecon_belt/') + encodeURIComponent(id) + '.json');
  const terrainFor = id => /^(RB|HB)-/.test(id) ? beltOverlay(id).then(data => ({
    features:Object.entries(data.lines).filter(([kind])=>kind==='return'||kind==='steep').map(([kind,geometry])=>({
      type:'Feature', properties:{id,class:kind}, geometry
    }))
  })) : overlay('snowrecon_terrain/' + encodeURIComponent(id) + '.geojson');
  const returnState = {flag:'return_track_km', load:id=>beltOverlay(id).then(data=>data.return_track)};
  const terrainState = {flag:'has_lines', load:terrainFor};
  const tbarState = {flag:'has_tbar', load:id => /^(RB|HB)-/.test(id)
    ? beltOverlay(id).then(data=>({properties:{id,kind:'tbar'},geometry:data.tbar}))
    : overlay('snowrecon_tbar/' + encodeURIComponent(id) + '.geojson')};

  function drawTbar(target, data) {
    const ends = data.geometry.coordinates.map(([lon,lat]) => L.latLng(lat,lon));
    const pane = target.createPane('snowTbar');
    pane.style.zIndex = 420;
    pane.style.pointerEvents = 'none';
    const layer = L.polyline([], {pane:'snowTbar', interactive:false, ...STYLE.tbar,
      weight:3, opacity:1});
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

  function bindLines(target, id, button, rows = {}, nextId, state = terrainState, failed) {
    if (!button) return;
    let layer, enabled = false;
    function pressed(on) {
      enabled = on;
      if (!failed) state.on = on;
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
        if (!enabled || layer || !button.isConnected) return;
        if (!data) return failed?.();
        if (state === returnState) {
          if (data.properties.kind !== 'return_track') throw Error('Unexpected return track');
          layer = L.geoJSON(data, {interactive:false, style:{...STYLE.returnTrack, weight:4}}).addTo(target);
          return;
        }
        if (state === tbarState) {
          if (data.properties.id !== id || data.properties.kind !== 'tbar') throw Error('Unexpected alignment');
          layer = drawTbar(target, data);
          return;
        }
        const pane = target.createPane('snowLines');
        pane.style.zIndex = 410; // Above parcel paths, below marker pins.
        pane.style.pointerEvents = 'none';
        const features=data.features.filter(f=>f.properties.id===id);
        const steep=f=>f.properties.class==='steep';
        const options={pane:'snowLines',interactive:false};
        layer=L.featureGroup([
          L.geoJSON(features.filter(steep),{...options,style:()=>({color:'#fff',weight:6,fill:false})}),
          L.geoJSON(features,{...options,style:f=>({
            color:steep(f)?STYLE.steep.color:STYLE.returnLine.color,
            weight:steep(f)?3:1,fillOpacity:0.6
          })})
        ]).addTo(target);
      } catch (error) {
        if (button.isConnected && enabled) failed ? failed() : pressed(false);
        console.warn('SnowRecon', error);
      }
    }
    if (failed) return toggle;
    button.onclick = () => toggle(!enabled);
    if (state.on) toggle(true);
  }

  function bindLifts(target, id, button, failed) {
    let layer, enabled = false;
    return async on => {
      enabled = on;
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
          style:{...STYLE.lifts, weight:2}}).addTo(target);
      } catch (error) {
        if (enabled) failed();
        console.warn('SnowRecon', error);
      }
    };
  }

  function meshBounds(code) {
    const y=Number(code.slice(0,2))*80+Number(code[4])*10+Number(code[6]);
    const x=Number(code.slice(2,4))*80+Number(code[5])*10+Number(code[7]);
    return [[y/120,100+x/80],[(y+1)/120,100+(x+1)/80]];
  }
  function bindOpportunity(target,id,{options,button},delta=false) {
    const select=document.createElement('select');
    select.id='snowGridMode';
    select.setAttribute('aria-label','Opportunity grid floor policy');
    for (const key of ['active','v1','v2']) select.add(new Option(key,key));
    select.value=options.gridMode;
    select.onchange=()=>options.changeGrid(select.value);
    if(!delta) button.after(select);
    const layer=L.layerGroup();
    // Leaflet can redraw synchronously on moveend while a frame is pending.
    // That clears the frame ID before teardown can cancel the callback.
    const GridCanvas=L.Canvas.extend({
      _redraw() {
        if (this._ctx) L.Canvas.prototype._redraw.call(this);
      }
    });
    const renderer=new GridCanvas({padding:0.2});
    // Switching floor modes remounts the map. Remove rectangles while Leaflet
    // still has a canvas context, before the renderer cancels its last redraw.
    target.once('unload',()=>{
      target.off('moveend',draw);
      layer.clearLayers();
    });
    function draw() {
      layer.clearLayers();
      const bounds=target.getBounds().pad(.1);
      if(delta){
        if(target.getZoom()<9) return;
        for(const code in options.delta){
          const box=meshBounds(code);
          if(!bounds.intersects(box)) continue;
          const [,,old,current]=options.delta[code];
          if(old==null || current==null) continue;
          const change=current-old;
          const color=change>0?'#41c5ff':change<0?'#ff8952':'#cdd6da';
          L.rectangle(box,{renderer,color,weight:1,opacity:.7,fillOpacity:Math.min(.75,.18+Math.abs(change)/60)})
            .bindTooltip((change>0?'+':'')+change+' cm · '+code).addTo(layer);
        }
        button.dataset.visible=layer.getLayers().length;
        return;
      }
      for (const group of options.grid.cells) {
        const pass=group[select.value]==='pass';
        const open=pass && group.screen==='open';
        const unknown=pass && ['unknown','parcel_unknown','no_parcel','limit'].includes(group.screen);
        if (!open && target.getZoom()<10) continue;
        const color=open?'#21d59b':unknown?'#f3b546':'#8793a2';
        for (const code of group.codes) {
          const box=meshBounds(code);
          if (!bounds.intersects(box)) continue;
          L.rectangle(box,{renderer,interactive:false,color,weight:1,opacity:.55,
            fillOpacity:open?.32:unknown?.16:.06}).addTo(layer);
        }
      }
    }
    return on=>{
      if (on) {
        layer.addTo(target);
        target.on('moveend',draw);
        draw();
      } else {
        target.off('moveend',draw);
        target.removeLayer(layer);
      }
    };
  }

  const LAYER_KEY = 'snowrecon_layers_v1';
  const presets = {planner:['slope','lines','route','tbar'], clean:[]};
  const always = () => true;
  const base = (key, label) => ({
    key, label, group:'base', legend:[], available:always,
    bind:() => on => { if (on) setBase(key); }
  });
  const envelopes=[
    {key:'envelopeT1',label:'T1 clearable',color:'#fff',tier:1},
    {key:'envelopeT2',label:'T2 ski-through',color:'#6bff95',tier:2},
    {key:'envelopeT3',label:'T3 info only',color:'#c5cbd1',tier:3}
  ];
  function envelopeLayer(target,capacity,spec){
    const r=capacity.tiers[spec.tier];
    const outline=L.geoJSON(r.outline,{interactive:false,style:{
      color:spec.color,weight:2.5,dashArray:spec.tier===1?'2 6':spec.tier===2?'5 5':'9 6',fill:false
    }});
    const group=L.featureGroup([outline]);
    if(spec.tier===3 && r.extension){
      const extra=L.geoJSON(r.extension,{interactive:false,style:{stroke:false,fill:true,fillOpacity:1}});
      extra.on('add',()=>extra.eachLayer(part=>{
        const path=part.getElement(), svg=path.ownerSVGElement;
        const id='capHatch'+L.stamp(target);
        if(!svg.querySelector('#'+id)){
          const defs=document.createElementNS('http://www.w3.org/2000/svg','defs');
          defs.innerHTML=`<pattern id="${id}" width="8" height="8" patternUnits="userSpaceOnUse"><path d="M0 8L8 0" stroke="#c5cbd1" stroke-width="2"/></pattern>`;
          svg.prepend(defs);
        }
        path.setAttribute('fill','url(#'+id+')');
      }));
      group.addLayer(extra);
    }
    return group;
  }
  function fitEnvelope(target,layer){
    target.fitBounds(layer.getBounds(),{padding:[14,14],animate:false});
  }
  const LAYERS = [
    ...envelopes.map(spec=>({...spec,group:'capacity',available:row=>!!row.capacity,
      legend:[{swatch:{color:spec.color,dashArray:'3 4'},text:spec.label}],
      bind:(target,id,{options})=>{
        const group=envelopeLayer(target,options.capacity,spec);
        return on=>{
          if(!on) return target.removeLayer(group);
          group.addTo(target);
          fitEnvelope(target,group);
        };
      }})),
    base('sat', 'Satellite'), base('topo', 'Topo'),
    {key:'slope', label:'Steepness', group:'terrain', available:always,
      legend:[{swatch:STYLE.slope}],
      bind:target => on => on ? slopeLayer.addTo(target) : target.removeLayer(slopeLayer)},
    {key:'gaps', label:'LiDAR gaps', group:'terrain', available:r=>r.deck==='hokkaido-batch',
      legend:[{swatch:{rgb:'255,171,32'},text:'Missing 1 m cells · pending assemblies'}],
      bind:(target,id,{failed})=>{
        let enabled=false, layer;
        return async on=>{
          enabled=on;
          if (!on) { if (layer) target.removeLayer(layer); return; }
          try {
            const data=await overlay('evidence/run70/gaps.geojson');
            if (!enabled || map!==target) return;
            layer ??= L.geoJSON(data,{style:{color:'#ffab20',weight:2,fillOpacity:.6},interactive:false});
            layer.addTo(target);
          } catch { failed(); }
        };
      }},
    {key:'forestCheck', label:'Forest check', group:'terrain',
      available:r=>r.deck==='honshu' && !!r.forestCheck?.features.length,
      legend:[{swatch:STYLE.parcel,text:'MOJ 2026 · tap for 地番'},
              {swatch:{color:'#ff875e'},text:'National forest · A13 08'},
              {swatch:{color:'#38dec6'},text:'Protected forest · A13 10'}],
      bind:(target,id,{options})=>{
        const group=L.featureGroup();
        for(const f of options.forestCheck.features){
          const lot=f.kind==='lot';
          const style=lot?{...STYLE.parcel,weight:2,fillOpacity:.04}:
            {color:f.kind==='08'?'#ff875e':'#38dec6',weight:1,fillOpacity:.32};
          const layer=L.geoJSON(f.geometry,{style,interactive:lot}).addTo(group);
          if(lot) layer.bindTooltip(document.createTextNode('地番 '+f['地番']));
        }
        return on=>on?group.addTo(target):target.removeLayer(group);
      }},
    {key:'a13', label:'Forest envelope', group:'terrain',
      available:r=>r.cf==='Japan' && ['unverified','outside-a13-forest'].includes(r.doyu_basis) && r.deck!=='hokkaido-batch',
      legend:[{swatch:{rgb:'154,163,69'}, text:'A13 forest area (07/08/09) · 2015 + 30 m · plot vicinity'}],
      bind:(target,id,{failed})=>{
        let layer, enabled=false;
        return async on=>{
          enabled=on;
          if (!on) { if (layer) target.removeLayer(layer); return; }
          try {
            const data=await overlay('evidence/run75/envelope.geojson');
            if (!enabled || map!==target) return;
            const feature=data.features.find(f=>f.properties.id===id);
            if (!feature) return failed();
            layer ??= L.geoJSON(feature,{interactive:false,style:{color:'#9aa345',weight:1,fillOpacity:.58}});
            layer.addTo(target);
            layer.eachLayer(part=>{
              const path=part.getElement(), svg=path.ownerSVGElement;
              if (!svg.querySelector('#snowForestHatch')) {
                const defs=document.createElementNS('http://www.w3.org/2000/svg','defs');
                defs.innerHTML='<pattern id="snowForestHatch" width="9" height="9" patternUnits="userSpaceOnUse"><rect width="9" height="9" fill="#9aa345" opacity=".2"/><path d="M0 9L9 0" stroke="#d2d878" stroke-width="2"/></pattern>';
                svg.prepend(defs);
              }
              path.setAttribute('fill','url(#snowForestHatch)');
            });
          } catch { if(layer) target.removeLayer(layer); failed(); }
        };
      }},
    {key:'snowDelta', label:'Snow Δ cm · G02-22 − G02-12 (z9+)', group:'terrain',
      available:r=>r.cf==='Japan' && r.deck!=='honshu' && !!r.hasDelta,
      legend:[{swatch:{rgb:'65,197,255'},text:'Deeper'},{swatch:{rgb:'255,137,82'},text:'Shallower'},
              {swatch:{rgb:'205,214,218'},text:'Same'}],
      bind:(target,id,ctx)=>bindOpportunity(target,id,ctx,true)},
    {key:'opportunity', label:'Opportunity grid', group:'terrain',
      available:r=>r.cf==='Japan' && r.deck!=='honshu' && !!r.hasGrid,
      legend:[{swatch:{rgb:'33,213,155'},text:'Open'},
              {swatch:{rgb:'243,181,70'},text:'Needs checks'},
              {swatch:{rgb:'135,147,162'},text:'Other'}], bind:bindOpportunity},
    {key:'lines', label:'Lines', group:'terrain', available:r => !!r.terrain?.has_lines,
      legend:[{swatch:STYLE.steep, text:'>35° for ≥100 m'}, {swatch:STYLE.returnLine, text:'15–25° return'}],
      bind:(target,id,ctx) => bindLines(target,id,ctx.button,ctx.rows,ctx.nextId,terrainState,ctx.failed)},
    {key:'return_track', label:'Graded return', group:'terrain', available:r=>!!r.terrain?.return_track_km,
      legend:[{swatch:STYLE.returnTrack, text:'Proposed 8–25° track'}],
      bind:(target,id,ctx)=>bindLines(target,id,ctx.button,ctx.rows,ctx.nextId,returnState,ctx.failed)},
    {key:'route', label:'Cat route', group:'access', vehicle:'cat',
      available:r => r.routes?.cat?.feasible && r.routes.cat.cat_route_km > 0,
      legend:[{swatch:STYLE.route, text:'Cat ≤25°'}], bind:bindRoute},
    {key:'tracked', label:'Tracked SxS', group:'access', vehicle:'tracked',
      available:r => r.routes?.tracked?.feasible && r.routes.tracked.tracked_route_km > 0,
      legend:[{swatch:STYLE.route, text:'Tracked ≤15°'}], bind:bindRoute},
    {key:'tbar', label:'T-bar', group:'lifts', available:r => !!r.terrain?.has_tbar,
      legend:[{swatch:STYLE.tbar, text:'Screened lift'}],
      bind:(target,id,ctx) => bindLines(target,id,ctx.button,ctx.rows,ctx.nextId,tbarState,ctx.failed)},
    {key:'lifts', label:'Lifts', group:'lifts', available:r => r.deck === 'honshu' && !!r.lift,
      legend:[{swatch:STYLE.lifts, text:'Existing lifts'}],
      bind:(target,id,ctx) => bindLifts(target,id,ctx.button,ctx.failed)}
  ];

  function validKeys(keys) {
    return LAYERS.filter(l => l.group !== 'base' && keys.includes(l.key) &&
      !(l.key === 'tracked' && keys.includes('route'))).map(l => l.key);
  }
  function withPreset(state, preset) {
    const custom = state.preset === 'custom' ? state.layers : state.custom;
    return {...state, preset, custom, layers:presets[preset] || custom};
  }
  const LAND_KEY = 'snowrecon.land.v1';
  let landState;
  function readLand() {
    if (!landState) {
      let saved;
      try { saved = JSON.parse(global.sessionStorage.getItem(LAND_KEY)); } catch {}
      landState = {parcels:saved?.parcels !== false, parks:saved?.parks === true,
        stateLand:saved?.stateLand === true};
    }
    return landState;
  }
  function saveLand(state) {
    const {parcels, parks, stateLand} = state;
    landState = {parcels, parks, stateLand};
    try { global.sessionStorage.setItem(LAND_KEY, JSON.stringify(landState)); } catch {}
  }
  function toggleLand(key) {
    const state = readLand();
    saveLand({...state, [key]:!state[key]});
    if (selection) selection = {...selection, ...landState};
  }
  function readLayers(hash = global.location?.hash || '') {
    const saved = unsavedLayers || readJSON(LAYER_KEY, {});
    const base = saved.base === 'topo' ? 'topo' : 'sat';
    const land = readLand();
    const evidence = saved.evidence || {};
    const layers = Array.isArray(saved.layers) ? validKeys(saved.layers) : ['slope'];
    const custom = Array.isArray(saved.custom) ? validKeys(saved.custom) : layers;
    const override = new URLSearchParams(hash.split('?')[1]).get('layers');
    if (override !== null) {
      const keys = validKeys(override.split(','));
      return {base, ...land, evidence, layers:keys, custom:keys, preset:'custom'};
    }
    const preset = Object.hasOwn(presets, saved.preset) ? saved.preset : 'custom';
    return {base, ...land, evidence, layers:presets[preset] || layers, custom, preset};
  }
  let selection, unsavedLayers;
  function saveLayers(state) {
    selection = state; // Keep swipes working even in storage-restricted windows.
    const {parcels, parks, stateLand, ...persistent} = state;
    saveLand({parcels, parks, stateLand});
    unsavedLayers = writeJSON(LAYER_KEY, persistent) ? null : persistent;
  }

  // Only static registry labels and style constants enter this markup.
  function symbol({swatch, text}) {
    if (swatch === STYLE.slope) return slopeLegend();
    const mark = swatch.rgb
      ? '<rect x="4" width="12" height="12" rx="2" fill="rgb('+swatch.rgb+')"/>'
      : (swatch===STYLE.steep?'<path d="M0 6H22" stroke="#fff" stroke-width="6"/>':'')+
        '<path d="M0 6H22'+(swatch === STYLE.tbar ? 'M2 1V11M20 1V11' : '')+
        '" stroke="'+swatch.color+'" stroke-width="3" stroke-dasharray="'+(swatch.dashArray || 'none')+'"/>';
    return '<span class="snow-symbol"><svg aria-hidden="true" width="22" height="12">'+mark+'</svg>'+text+'</span>';
  }

  async function bindPanel(target, id, options) {
    const panel = document.getElementById('snowLayerPanel');
    if (!panel) return;
    const [rows, routes] = await Promise.all([
      options.terrain, options.routes || overlay('snowrecon_routes.json').catch(()=>({}))
    ]);
    if (map !== target || !panel.isConnected) return;
    const row = {...target._snowRow, forestCheck:options.forestCheck, capacity:options.capacity, hasDelta:!!options.delta, hasGrid:!!options.grid?.cells, terrain:rows?.[id], routes:routes?.[id]};
    if(row.surveyArea){
      row.terrain=null;
      row.routes=row.surveyArea.routes;
    }
    const stage = panel.closest('.map-deck');
    const quick = stage.querySelector('.map-quick');
    const parcels = document.getElementById('snowParcels');
    parcels.onclick = () => change({...selection,parcels:!selection.parcels});
    const groups = document.getElementById('snowLayerGroups');
    parcels.textContent = 'Other plots';
    parcels.title = 'Other cadastral plots';
    parcels.setAttribute('aria-label', parcels.title);
    const legend = document.getElementById('snowLegend');
    const symbols = document.createElement('span');
    symbols.style.display = 'contents';
    legend.append(symbols);
    if (japan || row.cf === 'USA') {
      SnowControls.landControls(target, stage, legend, japan, row.deck === 'honshu' || row.lat < 41.5);
    }
    const choices = panel.querySelectorAll('[data-preset]');
    const controls = [];
    const outlines = [{swatch:STYLE.parcel, text:'Other cadastral plots'}];
    const unavailable = new Set();
    if (row.edge) outlines.splice(0,1,{swatch:STYLE.plot,text:'622-2 · base'},{swatch:STYLE.skithru,text:'622-1 · no clearing'});
    else if (row.handoff_lane === 'bst' || row.batch?.lane === 'trim-bst' || (row.batch?.lane === 'doyu-outside' && row.skithru_parcels?.length)) outlines.unshift({swatch:STYLE.plot, text:'Clearable base'},
      {swatch:STYLE.skithru, text:'Ski-through only · no clearing'});
    else if(row.searchOnly) outlines.unshift({swatch:{color:'#ffc857',dashArray:'7 6'},text:row.cardLots?.length?'Search area · partial lot coverage':'Search area, lot boundaries unknown'});
    else if(row.surveyArea) outlines.unshift({swatch:STYLE.plot,text:'Whole lots'},{swatch:{color:'#ffc857',dashArray:'7 6'},text:'Dashed search area, not a lot'});
    else if (findPlot(id)) outlines.unshift({swatch:STYLE.plot, text:'Plot'});
    if (row.batch?.lane === 'trim-bst') outlines.push({swatch:STYLE.forest, text:'Dropped public forest lots where present'});
    if (japan) outlines.push({swatch:STYLE.forest, text:'Possible national or protection forest (2015)'});

    function render(focusVehicle) {
      SnowControls.theme(stage, selection);
      if (selection.parcels) target.fire("showparcels");
      const visible = outlines.filter(item => selection.parcels || item.swatch !== STYLE.parcel);
      for (const c of controls) {
        const on = c.layer.group === 'base' ? selection.base === c.layer.key : selection.layers.includes(c.layer.key) && !unavailable.has(c.layer.key);
        if (c.layer.group === 'base') c.button.checked = on;
        else c.button.setAttribute('aria-pressed', String(on));
        c.routeButton?.setAttribute('aria-pressed', String(on));
        if (on) visible.push(...c.layer.legend);
        if (on !== c.on) {
          c.on = on;
          c.toggle(on, focusVehicle === c.layer.vehicle && !!focusVehicle);
        }
      }
      for (const b of choices) b.setAttribute('aria-pressed', String(selection.preset === b.dataset.preset));
      symbols.innerHTML = visible.map(symbol).join('');
    }
    function change(state, focusVehicle) {
      saveLayers(state);
      // An explicit edit ends a shared override. Merely viewing a link never saves it.
      const url = new URL(location.href);
      const [deck, query] = url.hash.split('?');
      const params = new URLSearchParams(query);
      if (params.has('layers')) {
        params.delete('layers');
        url.hash = deck+'?'+params;
        history.replaceState(history.state, '', url);
      }
      render(focusVehicle);
    }
    const routeButtons = showRoutes(row.routes);
    const sections = new Map();
    for (const layer of LAYERS.filter(l => l.available(row))) {
      const {key, label, group, vehicle} = layer;
      const primary = group === 'base' || key === 'slope';
      if (!primary && !sections.has(group)) {
        const section = document.createElement('fieldset');
        section.className = group;
        section.innerHTML = '<legend>'+group+'</legend>';
        sections.set(group, section);
        groups.append(section);
      }
      const section = sections.get(group);
      const isBase = group === 'base';
      const button = document.createElement(isBase ? 'input' : 'button');
      button.id = 'snow'+key[0].toUpperCase()+key.slice(1);
      button.type = isBase ? 'radio' : 'button';
      const routeButton = routeButtons[vehicle];
      if (isBase) {
        button.name = 'snowBase';
        const field = document.createElement('label');
        field.append(button, label);
        quick.querySelector('.map-bases').append(field);
        button.onchange = () => change({...selection, base:key});
      } else {
        button.className = 'btn snow-layer';
        button.innerHTML = '<b>'+label+'</b><span class="snow-key">'+layer.legend.map(symbol).join('')+'</span>';
        if (key === 'slope') {
          button.textContent=label;
          quick.insertBefore(button, parcels);
        } else section.append(button);
      }
      const failed = () => {
        if (map !== target) return;
        unavailable.add(key);
        render();
      };
      const toggle = layer.bind(target,id,{button, options, rows, nextId:options.nextId, vehicle, failed});
      // The base and slope are installed synchronously before the initial fit.
      const on = isBase ? selection.base === key : key === 'slope' && selection.layers.includes(key);
      controls.push({layer, button, routeButton, toggle, on});
      if (!isBase) {
        const flip = focus => {
          const layers = selection.layers.filter(k => k !== key && !(vehicle && (k === 'route' || k === 'tracked')));
          if (unavailable.delete(key) || !selection.layers.includes(key)) layers.push(key);
          change({...selection, layers, custom:layers, preset:'custom'}, focus);
        };
        button.onclick = () => flip();
        if (routeButton) routeButton.onclick = () => flip(vehicle);
      }
    }
    for (const b of choices) b.onclick = () => {
      unavailable.clear();
      change(withPreset(selection,b.dataset.preset));
    };
    // Discretion opens over a mounted swipe card and shares its preferences.
    stage.addEventListener('snow-layers-changed', () => {
      if (map !== target) return;
      selection = readLayers();
      render();
    });
    SnowControls.sheet(stage, target);
    render();
  }

  function bindToolbar(options) {
    bindPanel(map, currentId, options).catch(error => console.warn('SnowRecon', error));
    const fit = document.getElementById('snowFit');
    const region = document.getElementById('snowRegion');
    const pinBtn = document.getElementById('snowPinBtn');
    if (fit) fit.onclick = fitPlot;
    if (region) region.onclick = fitRegion;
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

  // Leaflet tracks window resizes, but dialogs and cards can resize independently.
  function observeMapSize(target) {
    if (!global.ResizeObserver) return;
    const observer = new ResizeObserver(() => target.invalidateSize({animate:false}));
    observer.observe(target.getContainer());
    target.once('unload', () => observer.disconnect());
  }

  function unmountMap() {
    clearTimeout(terrainState.timer);
    clearTimeout(tbarState.timer);
    clearTimeout(returnState.timer);
    setPinMode(false);
    if (map) {
      try { map.remove(); } catch (e) {}
    }
    map = null; plotLayer = null; neighborLayer = null; pinLayer = null;
    slopeLayer = null; baseLayer = null;
    const wrap = global.document && (document.getElementById('snowMapStage') || document.getElementById('snowMapWrap'));
    if (wrap) wrap.classList.remove('full');
  }

  function bindRoute(target, id, {vehicle, failed}) {
    let line, enabled = false;
    return async (on, focus) => {
      enabled = on;
      if (!on) {
        if (line) target.removeLayer(line);
        return;
      }
      try {
        if (!line) {
          const paths = target._snowRow?.surveyArea ? {[vehicle]:target._snowRow.surveyArea.routes?.[vehicle]?.path} : /^(RB|HB)-/.test(id) ? (await beltOverlay(id)).paths :
            await overlay('snowrecon_routes/' + encodeURIComponent(id) + '.json');
          if (map !== target || !enabled || line) return;
          if (!paths?.[vehicle] || paths[vehicle].length < 2) return failed();
          const pane = target.getPane('snowRoute') || target.createPane('snowRoute');
          pane.style.zIndex = 415;
          pane.style.pointerEvents = 'none';
          line = L.polyline(paths[vehicle].map(([lon, lat]) => [lat, lon]), {
            pane:'snowRoute', ...STYLE.route, weight:3, interactive:false, smoothFactor:0
          });
        }
        line.addTo(target);
        if (focus) target.fitBounds(line.getBounds(), {padding:[24,24], maxZoom:17});
      } catch (error) {
        if (enabled) failed();
        console.warn('SnowRecon', error);
      }
    };
  }

  function showRoutes(row) {
    const panel = document.getElementById('snowRoutes');
    const buttons = {};
    if (!panel || !row) return buttons;
    panel.replaceChildren();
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
      buttons[vehicle] = button;
      button.type = 'button';
      button.className = 'btn';
      button.textContent = label;
      button.setAttribute('aria-pressed', 'false');
      button.disabled = km === 0;
      const ratio = route.round_trip_m_per_km ?? '—';
      item.append(button, ' ' + km + ' km · max ' + route.max_grade + '° · ' + ratio + ' m/km round trip');
    }
    return buttons;
  }

  let releaseDecision;
  function unmount() {
    if(releaseDecision){ releaseDecision(); releaseDecision=null; }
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
    const [,topRecord,bitterroot] = await Promise.all([load(),topLead(plotId(row)), row.deck === 'bitterroot'
      ? fetch('bitterroot/' + encodeURIComponent(plotId(row)) + '.json')
        .then(r => r.ok ? r.json() : null).catch(() => null) : null]);
    if (document.getElementById('snowMap') !== el || map) return;
    map = L.map(el, {
      zoomControl: true,
      scrollWheelZoom: true,
      touchZoom: true,
      doubleClickZoom: true,
      boxZoom: true,
      attributionControl: true
    });
    // Leaflet focuses the whole map on mousedown. In a scrolling card this can
    // move a pin out from under the pointer before mouseup, losing the click.
    const focusMap = () => el.focus({preventScroll:true});
    el.addEventListener('mousedown', focusMap, true);
    map.once('unload', () => el.removeEventListener('mousedown', focusMap, true));
    observeMapSize(map);
    map._snowRow = row;
    const scaleParcels=()=>el.classList.toggle('wide-area',map.getZoom()<=14);
    map.on('zoomend',scaleParcels);
    map.on('load',scaleParcels);
    map._alternatives = options.alternatives;
    map._onPlotGeometry = options.onPlotGeometry;
    const inspect=document.getElementById('landLot');
    if(inspect && options.selectedLots){
      let highlight;
      inspect.onchange=()=>{
        if(highlight) map.removeLayer(highlight);
        if(inspect.value==='') return;
        highlight=L.geoJSON(options.selectedLots[+inspect.value],{interactive:false,smoothFactor:0,
          style:{className:'land-focus',color:'#ffdd56',weight:4,fillOpacity:0.32}}).addTo(map);
      };
    }
    selection = readLayers();
    global.SnowControls?.theme(el.closest('.map-deck'), selection);
    setBase(selection.base);
    slopeLayer = makeSlope({inlineLegend:true});
    if (selection.layers.includes('slope')) slopeLayer.addTo(map);
    const fallback = L.featureGroup().addTo(map);
    if (bitterroot) {
      map._snowBoundary = {type:'Feature', properties:{id:currentId}, geometry:bitterroot.plot};
      fallback.addLayer(L.geoJSON(bitterroot.lines, {
        interactive:false, style:{className:"map-neighbor",color:STYLE.parcel.color, opacity:0.9, weight:1.35}
      }));
    } else addNeighbors(row, inventory, fallback);
    addCurrentPlot(row);
    if (row.cardLots?.length) {
      const target=map, id=currentId;
      overlay('snowrecon_honshu_cardlots/'+encodeURIComponent(id)+'.geojson').then(data=>{
        if (!data || map!==target || currentId!==id) return;
        const renderer=L.svg({padding:0.5});
        renderer.once('add',()=>renderer.getPane().querySelector('svg:last-of-type').insertAdjacentHTML('afterbegin',
          '<defs><pattern id="honshuHatch" width="9" height="9" patternUnits="userSpaceOnUse"><path d="M0 9L9 0" stroke="#ffd172" stroke-width="2"/></pattern></defs>'));
        L.geoJSON(data,{renderer,smoothFactor:0,style:f=>{
          const p=row.cardLots[f.properties.index];
          const flagged=p.buildings || p.resort_m2 || Object.values(p.flags).some(v=>v[0]>0);
          return {className:p.outline?'honshu-lot selected-lot':'honshu-lot map-neighbor',color:p.outline?'#fff':'#bce4ec',weight:p.outline?2:1,
            fillColor:flagged?'url(#honshuHatch)':'#31b7b1',fillOpacity:flagged ? .42 : p.outline ? .15 : .02};
        },onEachFeature:(f,layer)=>{
          const p=row.cardLots[f.properties.index], label=document.createElement('span');
          label.textContent=(p.outline?'Outline':'Neighbour')+' · '+p.所在+' 地番 '+p.地番+' · '+p.area_m2+' m²';
          layer.bindPopup(label);
        }}).addTo(target);
      });
    }
    const overlap=topRecord?.overlap?.length ? topRecord.overlap : options.easementOverlap;
    if (overlap?.length) {
      // Above the parcel fill even when the two boundaries coincide. Keep routes and pins on top.
      const pane = map.createPane('snowEasements');
      pane.style.zIndex = 405;
      pane.style.pointerEvents = 'none';
      const renderer = L.svg({pane:'snowEasements'});
      renderer.once('add', () => pane.querySelector('svg').insertAdjacentHTML('afterbegin', `<defs>
        <pattern id="snowEasementHatch" width="12" height="12" patternUnits="userSpaceOnUse">
          <rect width="12" height="12" fill="#ffb52e" opacity=".22"/>
          <path d="M-1 1L1 -1M-1 13L13 -1M11 13L13 11" stroke="#492600" stroke-width="5"/>
          <path d="M-1 1L1 -1M-1 13L13 -1M11 13L13 11" stroke="#ffc345" stroke-width="3"/>
        </pattern>
      </defs>`));
      L.geoJSON(overlap, {renderer, pane:'snowEasements', interactive:false, style:{
        className:'dd-easement', color:'#ffb52e', weight:3, dashArray:'6 4',
        fillColor:'url(#snowEasementHatch)', fillOpacity:1
      }}).addTo(map);
    }
    stationMarker(row)?.addTo(map);
    drawPins(true);
    fitPlot();
    if (row.cf === 'USA' || japan) {
      const target = map, id = currentId, region = japan ? 'jp' : 'us';
      if (row.cf === 'USA' && (id === 'MT-510D28D0A6A517B8' || row.review?.sweetGrass)) {
        const slot = document.getElementById('mtwyAudit');
        import('./snowrecon_us/sweetgrass/sweetgrass.js').then(({attach}) => {
          if (slot && target === map) return attach(target, slot, row.review?.sweetGrass);
        }).catch(() => {
          if (slot && target === map) slot.insertAdjacentText('afterend','Sweet Grass comparison unavailable.');
        });
      }
      whenParcelsVisible(target, () => import('./parcel_context/layer.js').then(({attach}) => {
        if (target === map) return attach(target, region, id, fallback);
      }).catch(() => {
        if (target === map && typeof L.control === 'function' && typeof L.DomUtil?.create === 'function') {
          const note = L.control({position:'bottomleft'});
          note.onAdd = () => {
            const el = L.DomUtil.create('div','leaflet-control-attribution');
            el.textContent = 'Wider parcel map unavailable.';
            return el;
          };
          note.addTo(target);
        }
      }));
    }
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

  // Decision evidence shares layer preferences. Standalone lift previews remain independent.
  function mountDecision(panel, row, capacity) {
    unmount();
    releaseDecision=mountLiftPreview(panel,row,true,capacity);
  }

  function mountLiftPreview(dialog, row, decision=false, capacity) {
    const target = L.map(dialog.querySelector('.lift-map'), {touchZoom:true, scrollWheelZoom:true});
    observeMapSize(target);
    const photo=satelliteLayer(true).addTo(target);
    // Standalone evidence reports embed this renderer without the Swipe controls.
    const sharedControls=decision && global.SnowControls;
    const topo=decision ? topoLayer(true) : null;
    const base = L.geoJSON(row.map.base, {style:{className:'map-outline',color:STYLE.base.color,weight:3,fillOpacity:.03}}).addTo(target);
    const lots=L.featureGroup(row.map.parcels.map(p=>L.geoJSON(p.geometry,
      {style:{color:'#fff',weight:1.35,fillOpacity:.04}})
      .bindTooltip(document.createTextNode(p['所在']+' '+p['地番'])))).addTo(target);
    const parcels = sharedControls ? L.featureGroup().addTo(target) : lots;
    const line = (coords,style)=>L.polyline(coords.map(([x,y])=>[y,x]),style);
    const endpoints=decision?Object.values(row.map.rays):Object.values(row.targets).map(t=>[row.planner.observer,t]);
    const rays = L.featureGroup(endpoints.map(coords=>line(coords,
      {color:'#80cfff',weight:2,dashArray:'3 6'})));
    const layers = {
      slope:makeSlope(),
      route:line(row.map.cat,{...STYLE.route,weight:4}),
      return_track:row.map.natural ? L.geoJSON(row.map.natural,{style:{color:'#00f2d0',weight:1,fillOpacity:.4}})
        : line(row.map.track.coordinates,{...STYLE.returnTrack,color:'#00f2d0',weight:4}),
      tbar:decision && !row.map.tbar ? null : decision && !row.flag ? line(row.map.tbar,{color:'#fff',weight:4}).bindTooltip('T-bar fits')
        : line(decision?row.map.tbar:row.lift.line,{color:'#ff6580',weight:4,dashArray:'9 6'})
          .bindTooltip('Failed · '+(decision?row.reason:row.lift.reason)),
      rays
    };
    const bounds = base.getBounds().extend(layers.route.getBounds());
    target.fitBounds(bounds,{padding:[16,16]});
    const keys=[...LAYERS,{key:'rays',label:'View lines'}];
    if(decision){
      layers.base=base;
      const fallback = L.featureGroup().addTo(parcels);
      let disposed = false;
      target.once('unload', () => { disposed = true; });
      whenParcelsVisible(target, () => import('./parcel_context/layer.js').then(({attach}) => {
        if (!disposed) return attach(target, 'jp', row.id, fallback, parcels);
      }).catch(() => {
        if (!disposed) dialog.querySelector('.lift-keys').append(' Wider parcel map unavailable.');
      }));
      if(row.neighbors){
        const request=new AbortController();
        target.once('unload',()=>request.abort());
        whenParcelsVisible(target, () => fetch('snowrecon_neighbors/'+encodeURIComponent(row.id)+'.geojson',{signal:request.signal})
          .then(response=>{
            if(!response.ok) throw new Error('Parcel outlines unavailable');
            return response.json();
          }).then(data=>{
            if(request.signal.aborted) return;
            L.geoJSON(data,{interactive:false,style:{className:'decision-neighbors',
              color:'#ffffff',weight:.8,opacity:.85}}).addTo(fallback);
          }).catch(()=>{
            if(!request.signal.aborted) dialog.querySelector('.lift-keys').append(' Surrounding lots unavailable');
          }));
      }
      if(capacity) for(const spec of envelopes) layers[spec.key]=envelopeLayer(target,capacity,spec);
      keys.push({key:'base',label:sharedControls?'Plot':'Base'});
      if (!sharedControls) {
        Object.assign(layers,{parcels,photo});
        keys.push({key:'parcels',label:'Lots'},{key:'photo',label:'GSI photo'});
      }
    }
    for(const {key,label} of keys) {
      const layer=layers[key];
      if(!layer || (sharedControls && key==='slope')) continue;
      const button=document.createElement('button');
      button.type='button';
      button.dataset.layer=key;
      button.textContent=key==='return_track'&&row.map.natural?'Natural return':key==='tbar'&&(!decision||row.flag)?'Failed lift':label;
      button.style.setProperty('--ink',layer.options?.color || ({base:STYLE.base.color,parcels:'#fff',slope:'#c18aff'}[key]||'#80cfff'));
      const toggle=on=>{
        if(layer===photo) {
          if(on) target.removeLayer(topo); else topo.addTo(target);
        }
        if(on) layer.addTo(target); else target.removeLayer(layer);
        button.setAttribute('aria-pressed',String(on));
      };
      const spec=envelopes.find(e=>e.key===key);
      if(spec) button.style.setProperty('--ink',spec.color);
      const preference = sharedControls ? readLayers().evidence[key] : undefined;
      toggle(preference ?? (!spec && key!=='rays'));
      button.onclick=()=>{
        const on=!target.hasLayer(layer);
        toggle(on);
        if (sharedControls) {
          const state = readLayers('');
          saveLayers({...state,evidence:{...state.evidence,[key]:on}});
        }
        if(spec && on) fitEnvelope(target,layer);
      };
      dialog.querySelector('.lift-keys').append(button);
    }
    if (sharedControls) sharedControls.preview(target, photo, topo, layers.slope, parcels,
      () => target.fitBounds(bounds,{padding:[16,16]}), dialog.querySelector('.lift-keys'));
    return ()=>target.remove();
  }

  global.SnowReconMap = {
    westernDeck,
    mountLiftPreview, mountDecision, observeMapSize, makeSlope, slopeLegend, slopeColor, satelliteLayer, topoLayer,
    appendNorthwest, STYLE, LAYERS, stationMarker, meshBounds, readLayers, saveLayers, toggleLand, withPreset,
    bindLines, bindTbar, shadeSlope, unitBoundary, plotBoundary, landGeometry, load, mount, unmount, bindNotes, plotId, plotStats, badge, loadNotes, applyRemote,
    exportObject, NOTES_KEY, ROOMS_KEY, attachSync, disconnectSync, flushNotes,
    switchScope, roomScope, mergeRecords, reconcileRemote, resetForTests,
    getScope: () => activeScope, getSyncError: () => saveWarning() || syncError, isMapPin
  };
})(typeof window !== 'undefined' ? window : global);
