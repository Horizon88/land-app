// Run with node --test tests/test_snowrecon_map.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function memoryStorage() {
  const data = {};
  return {
    get length() { return Object.keys(data).length; },
    key: i => Object.keys(data)[i],
    getItem: k => (k in data ? data[k] : null),
    setItem: (k, v) => { data[k] = String(v); },
    removeItem: k => { delete data[k]; },
  };
}

const tick = () => new Promise(resolve => setImmediate(resolve));
const db = 'https://example.invalid';
const plot = 'RN-17';
const pin = { id: 'p1', n: 1, lat: 42, lon: 141, text: 'original', ts: 1 };

function client(storage = memoryStorage()) {
  const field = {}, button = {}, warning = {}, copied = [];
  const sandbox = {
    localStorage: storage, URLSearchParams, setTimeout, clearTimeout, console,
    navigator: {clipboard: {writeText: async text => copied.push(text)}},
    document: {getElementById: id => ({snowNotes: field, snowExport: button, snowSaveWarning: warning})[id]}
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../docs/snowrecon_map.js'), 'utf8'), sandbox);
  const api = sandbox.SnowReconMap;
  api.bindNotes(plot);
  function edit(value) {
    field.value = value;
    field.oninput();
    api.flushNotes();
  }
  return { api, sandbox, edit, button, copied, field, warning };
}

test('Keeps uses plot metrics and omits missing measurements and placeholder ranks', () => {
  const {api} = client();
  const row = {metrics:{area_ha:13.24,vertical_m:420,score:78},rank_score:0};
  assert.deepEqual([...api.plotStats(row,{})],['13.2 ha','420 m vertical']);
  assert.deepEqual([...api.plotStats({rank_score:0},{})],[]);
  assert.deepEqual([...api.plotStats({m2:25000},{drop:340,score:0,scan:1})],
    ['2.5 ha','340 m vertical']);
});

function room(name, initial = {}) {
  const data = structuredClone(initial), writes = [], errors = [];
  return {
    db, room: name, data, writes, errors,
    read: async () => structuredClone(data),
    listen(onValue, onError) {
      this.goOffline = () => onError(Error('connection lost'));
      return () => { delete this.goOffline; };
    },
    onError: msg => errors.push(msg),
    async write(id, value) { writes.push(id); data[id] = value; },
    async transaction(id, update) {
      const value = update(structuredClone(data[id] || null));
      if (value !== undefined) await this.write(id, value);
      return {committed: value !== undefined, snapshot: {val: () => data[id]}};
    }
  };
}

test('local notes require consent and cannot be adopted by a second room after reload', async () => {
  const storage = memoryStorage();
  const a = room('A'), b = room('B', {[plot]: {note: 'newer B', ts: Date.now()+5000}});
  let c = client(storage);
  c.edit('local');
  await c.api.attachSync(a);
  await tick();
  assert.equal(a.writes.length, 0);
  await c.api.attachSync({...a, adoptLocal: true});
  await tick();
  assert.equal(a.data[plot].note, 'local');
  assert.equal(client(storage).api.loadNotes()[plot], undefined);
  c.api.disconnectSync();
  c = client(storage);
  await c.api.attachSync({...b, adoptLocal: true});
  await tick();
  assert.equal(b.writes.length, 0);
  assert.equal(c.api.loadNotes()[plot].note, 'newer B');
});

test('legacy room and note-only records stay isolated from map notes', () => {
  const storage = memoryStorage();
  storage.setItem('snowrecon_notes_v1', JSON.stringify({
    [plot]: {note: 'slide room', pins: [], scope: db+'\nA'},
    other: {note: 'ambiguous'}
  }));
  assert.deepEqual(Object.keys(client(storage).api.loadNotes()), []);
});

test('neither clipboard nor object export reveals Sync details', async () => {
  const {api, button, copied} = client();
  await api.attachSync(room('shared-room', {[plot]: {note: 'hello'}}));
  button.onclick();
  for (const text of [copied[0], JSON.stringify(api.exportObject())]) {
    assert.match(text, /hello/);
    assert.doesNotMatch(text, /example\.invalid|shared-room/);
  }
});

test('peer deletion is authoritative even with a cached pin', async () => {
  const {api} = client();
  const a = room('A', {[plot]: {pins:[pin], ts:10}});
  await api.attachSync(a);
  api.applyRemote({[plot]: {pins:[], ts:11}});
  await tick();
  assert.equal(a.writes.length, 0);
  assert.equal(api.badge(plot).pins, 0);
});

test('a note transaction retains a concurrent pin', async () => {
  const {api, edit} = client();
  const a = room('A');
  await api.attachSync(a);
  a.data[plot] = {pins: [pin]};
  edit('edited');
  await tick();
  assert.equal(a.data[plot].pins[0]?.text, pin.text);
});

test('a new note typed in flight survives the previous acknowledgement', async () => {
  const {api, edit} = client();
  const a = room('A');
  let finish;
  const write = a.write;
  a.write = async (id, value) => {
    if (!finish) await new Promise(resolve => {finish = resolve;});
    await write(id, value);
  };
  await api.attachSync(a);
  edit('first');
  edit('second');
  finish();
  await tick();
  assert.equal(a.data[plot].note, 'second');
  assert.equal(a.writes.length, 2);
});

test('per-pin edits preserve peer changes and respect deletions', () => {
  const {api} = client();
  const second = {...pin, id:'p2', n:2};
  const local = {pins:[{...pin, text:'mine'}, second]};
  const remote = {pins:[pin, {...second, text:'theirs'}]};
  const patch = {changed:{p1:{added:false}}};
  const merged = api.mergeRecords(local, remote, patch);
  assert.equal(merged.pins[0].text, 'mine');
  assert.equal(merged.pins[1].text, 'theirs');
  assert.equal(api.mergeRecords(local, {}, patch).pins.length, 0);
  assert.equal(api.mergeRecords(local, remote, {deleted:{p1:true}}).pins[0].id, 'p2');
  assert.equal(api.mergeRecords(local, {}, {changed:{p1:{added:true}}}).pins.length, 1);
});

function leaflet({sandbox}) {
  const events = {}, el = {style:{}, addEventListener(){}, removeEventListener(){}}, input = {focus() {}};
  const layers = new Set();
  let contents, popupOpen = false;
  const popup = {
    querySelector: () => input,
    replaceChildren() { contents = ''; },
    getElement() { return this; }
  };
  function group() {
    const children = [];
    return {
      addTo() { layers.add(this); return this; },
      addLayer(child) { children.push(child); },
      eachLayer(fn) { children.forEach(fn); },
      bindTooltip() { return this; }
    };
  }
  const pinBtn = {classList:{toggle(){}}, setAttribute(){}};
  sandbox.document.getElementById = id => ({snowMap:el, snowPinBtn:pinBtn})[id];
  sandbox.document.addEventListener = (name, fn) => { events[name] = fn; };
  sandbox.fetch = async () => ({ok:false});
  sandbox.L = {
    map: () => ({
      removeLayer: layer => layers.delete(layer),
      closePopup() { popupOpen = false; },
      getContainer: () => el, once(){}, on(evt, cb) { events[evt+'Map'] = cb; }, invalidateSize() {}
    }),
    featureGroup:group, tileLayer:group, gridLayer:group, divIcon() {},
    marker: () => ({
      on() {}, bindPopup() {}, getPopup: () => popup,
      setPopupContent(html) { contents = html; },
      openPopup() { popupOpen = true; }
    })
  };
  return {events, input, layers, get contents(){return contents;}, get popupOpen(){return popupOpen;},
    addPin() { pinBtn.onclick(); events.clickMap({latlng:{lat:42,lng:141}}); }};
}

test('pin editor sets literal values and clears the old popup before a failed read', async () => {
  const c = client(), {api} = c;
  const ui = leaflet(c), {events, input, layers} = ui;
  const text = 'A &amp; B';
  await api.attachSync(room('A', {[plot]: {pins:[{...pin, text}]}}));
  await api.mount({snowrecon_id:plot});
  const button = {
    closest: selector => selector === '.snow-pin-pop' ? {getAttribute:()=>pin.id} : button,
    classList: {contains: name => name === 'snow-pin-edit'}
  };
  events.click({target:button, preventDefault(){}, stopPropagation(){}});
  assert.equal(input.value, text);
  assert.ok(ui.popupOpen);
  assert.ok(!ui.contents.includes(text));
  const b = room('B');
  b.read = async () => { throw Error('denied'); };
  const pending = api.attachSync(b);
  assert.equal(ui.popupOpen, false);
  assert.equal(ui.contents, '');
  assert.ok(![...layers].some(layer => layer._snowSig));
  await assert.rejects(pending, /denied/);
  assert.equal(b.errors.length, 1);
  assert.equal(api.badge(plot).total, 0);
});

test('a write failure reaches the attached error callback', async () => {
  const {api, edit} = client();
  const a = room('A');
  const write = a.write;
  a.write = async () => { throw Error('denied'); };
  await api.attachSync(a);
  edit('failed');
  await tick();
  assert.equal(a.errors.length, 1);
  assert.equal(api.loadNotes()[plot].note, 'failed');
  await api.attachSync(room('B'));
  assert.equal(api.loadNotes()[plot], undefined);
  a.write = write;
  await api.attachSync(a);
  assert.equal(a.data[plot].note, 'failed');
});

function syncUI(storage) {
  const {sandbox, edit, api} = client(storage);
  const apps = [], writes = [], reads = new Map(), listeners = new Map();
  const server = new Map();
  const firebase = {
    apps,
    initializeApp(options, name) {
      const app = {options, name, database: () => ({
        ref(key) {
          const parent = key.slice(0,key.lastIndexOf('/'));
          const isRoom = /^rooms\/[^/]+$/.test(key);
          function roomValue() {
            const room = {};
            for (const [path,record] of server) {
              if (!path.startsWith(key+'/')) continue;
              const [, , kind, id] = path.split('/');
              (room[kind] ??= {})[id] = structuredClone(record);
            }
            return Object.keys(room).length ? room : null;
          }
          const ref = {
            once: () => reads.get(key) || Promise.resolve({val: () => null}),
            on(event, cb) {
              listeners.set(key, cb);
              if (isRoom) cb({val:roomValue});
              if (key.split('/').length === 4) cb({val:()=>server.get(key) ?? null});
            },
            off() { listeners.delete(key); },
            child: id => app.database().ref(key+'/'+id),
            get parent() { return app.database().ref(parent); },
            set: async value => {
              if (!sandbox.rejectWrites) server.set(key, structuredClone(value));
              writes.push([options.databaseURL, key]);
              if (sandbox.rejectWrites) throw Error('offline');
            },
            remove: async () => {
              if (!sandbox.rejectWrites) server.delete(key);
              writes.push([options.databaseURL, key, 'remove']);
              if (sandbox.rejectWrites) throw Error('offline');
            },
            transaction: async update => {
              // Neither child listeners nor completed once() reads warm
              // the SDK cache. Aborting on the initial null stops all retries.
              if (!listeners.has(key) && !listeners.has(parent) && update(null) === undefined)
                return {committed:false, snapshot:{val:()=>null}};
              if (isRoom) {
                const room = roomValue();
                const value = update(room);
                if (value === undefined) return {committed:false, snapshot:{val:()=>room}};
                if (sandbox.rejectWrites) throw Error('offline');
                for (const path of server.keys()) if (path.startsWith(key+'/')) server.delete(path);
                for (const [kind,records] of Object.entries(value))
                  for (const [id,record] of Object.entries(records))
                    server.set(key+'/'+kind+'/'+id, structuredClone(record));
                writes.push([options.databaseURL, key]);
                if (sandbox.afterCommit) await sandbox.afterCommit(key);
                return {committed:true, snapshot:{val:()=>value}};
              }
              const current = server.get(key) ?? null;
              const value = update(current);
              if (value === undefined) return {committed:false, snapshot:{val:()=>current}};
              if (value === null) await ref.remove();
              else await ref.set(value);
              const saved = server.get(key) ?? null;
              if (sandbox.afterCommit) await sandbox.afterCommit(key);
              return {committed:true, snapshot:{val:()=>saved}};
            }
          };
          return ref;
        }
      })};
      apps.push(app);
      return app;
    },
    database: (app=apps[0]) => app.database()
  };
  Object.assign(sandbox, {
    firebase, btoa, structuredClone, DECISIONS:{}, updateWatchChip(){}, refreshShortlistChip(){}, render(){},
    updateSyncChip(on, state){ sandbox.chip = on ? state : 'off'; }, setSyncStatus(msg){ sandbox.status = msg; }
  });
  const elements = {watchSaveWarning:{hidden:true}, importFile:{}, importBtn:{}, exportBtn:{}, detailBg:{classList:{contains:()=>false, remove(){}}}};
  sandbox.document.getElementById = id => elements[id] || null;
  sandbox.document.createElement = () => ({click(){}});
  sandbox.Blob = Blob;
  sandbox.URL = {createObjectURL(blob) { sandbox.download = blob; }};
  sandbox.FileReader = class { readAsText(text) { this.result = text; this.onload(); } };
  const html = fs.readFileSync(path.join(__dirname, '../docs/index.html'), 'utf8');
  const section = (start, end) => html.slice(html.indexOf(start), html.indexOf(end, html.indexOf(start)));
  vm.runInContext([
    section('  let bookScope =', '  // permanent, repo-committed archives'),
    section('  function archiveUrl(', '  // ---- watchlist'),
    section("  document.getElementById('exportBtn').onclick", '  // ---- photo lightbox'),
    'let snowTab="japan", snowIdx=0, snowHist=[], snowList, tphoto, tbad;',
    'const landOf=new WeakMap();',
    section('  function landMark(', '  function deckOptions('),
    section('  function snowMark(', '  function closeTriage()'),
    section('  function loadWatch()', '  // ---- deal tracking'),
    'function bindNote(r){'+section("    const dn=document.getElementById('dealNotes')", "    detailBg.classList.add('show')")+'}',
    section('  function ensureDeal(', '  // approver B name'),
    section('  let syncRef =', '  let watchRows='),
    section('  const SL_KEY =', '  // promote modal'),
    section('  function applyRemote(remote)', "  document.getElementById('syncChip').onclick"),
    'function books(){return [watchlist, archives, shortlist, triaged];}'
  ].join('\n'), sandbox);
  return {connect: (databaseURL, name) => sandbox.connectSync({databaseURL}, name),
    importFile: data => elements.importFile.onchange({target:{files:[JSON.stringify(data)]}}),
    exportFile: async () => { elements.exportBtn.onclick(); return JSON.parse(await sandbox.download.text()); },
    server,
    snapshot(key, value) {
      for (const k of server.keys()) if (k.startsWith(key+'/')) server.delete(k);
      for (const [id, v] of Object.entries(value)) server.set(key+'/'+id, structuredClone(v));
      listeners.get(key)({val:()=>value});
    },
    elements, sandbox, disconnect: sandbox.disconnectSync, books:sandbox.books, edit, api, reads, writes};
}

test('a different database gets its own Firebase refs', async () => {
  const c = syncUI();
  c.connect(db,'A');
  await tick();
  c.disconnect();
  c.connect('https://second.invalid','B');
  await tick();
  c.edit('B only');
  await tick();
  assert.deepEqual(c.writes, [['https://second.invalid','rooms/B/snowMapNotes/RN-17']]);
});

test('a late deals read cannot reattach the old room', async () => {
  const c = syncUI();
  let finish;
  c.reads.set('rooms/A/deals', new Promise(resolve => {finish=resolve;}));
  c.connect(db,'A');
  c.connect(db,'B');
  await tick();
  finish({val:()=>null});
  await tick();
  assert.equal(c.api.getScope(), db+'\nB');
  c.edit('still B');
  await tick();
  assert.deepEqual(c.writes, [[db,'rooms/B/snowMapNotes/RN-17']]);
});

test('switching rooms does not publish the previous room notes', async () => {
  const {api, edit} = client();
  const a = room('A', {[plot]: {pins:[pin]}});
  await api.attachSync(a);
  edit('room A note');
  api.disconnectSync();
  const b = room('B');
  await api.attachSync(b);
  assert.equal(a.data[plot].note, 'room A note');
  assert.equal(b.writes.length, 0);
  assert.equal(api.exportObject().plots[plot], undefined);
});

test('reconnect writes a newer local note even when the remote id already exists', async () => {
  const storage = memoryStorage();
  const {api, edit} = client(storage);
  const a = room('A', {[plot]: {note:'old', pins:[pin], ts:10}});
  await api.attachSync(a);
  a.goOffline();
  edit('newer local');
  a.data[plot].pins = [];
  await client(storage).api.attachSync(a);
  assert.equal(a.data[plot].note, 'newer local');
  assert.equal(a.data[plot].pins.length, 0);
  assert.equal(a.writes.length, 1);
});

test('merge keeps a peer pin when the local edit only changed the note', () => {
  const {api} = client();
  const merged = api.mergeRecords(
    { note: 'local note', pins: [{ id: 'p1', n: 1, lat: 1, lon: 2, text: 'mine', ts: 1 }], ts: 20 },
    { note: 'remote', pins: [
      { id: 'p1', n: 1, lat: 1, lon: 2, text: 'mine', ts: 1 },
      { id: 'p2', n: 2, lat: 3, lon: 4, text: 'peer', ts: 2 },
    ], ts: 15 },
    { note: true, pins: false, deleted: {} }
  );
  assert.equal(merged.note, 'local note');
  assert.equal(merged.pins.some(p => p.id === 'p2' && p.text === 'peer'), true);
});

test('slide pins from the other notes format are ignored', () => {
  const {api} = client();
  assert.equal(api.isMapPin({ slideIndex: 0, x: 0.2, y: 0.4, text: 'slide' }), false);
  assert.equal(api.isMapPin({ lat: 42.6, lon: 140.8 }), true);
  const merged = api.mergeRecords(
    { note: '', pins: [], ts: 0 },
    { note: 'keep', pins: [{ slideIndex: 1, x: 0.5, y: 0.5, text: 'slide' }], ts: 3 },
    null
  );
  assert.equal(merged.pins.length, 0);
  assert.equal(merged.note, 'keep');
});

test('flush writes the captured plot id rather than the next card', () => {
  const {api: mapApi, field: area} = client();
  area.value = 'typed on RN-17';
  area.oninput();
  mapApi.bindNotes('RN-18');
  assert.equal(mapApi.loadNotes()['RN-17'].note, 'typed on RN-17');
  assert.equal((mapApi.loadNotes()['RN-18'] && mapApi.loadNotes()['RN-18'].note) || '', '');
});

test('Terrarium slope colours include tile edges and correct for latitude', () => {
  const {shadeSlope} = client().api;
  function ramp(rise, y) {
    const pixels = new Uint8ClampedArray(256 * 256 * 4);
    for (let i = 0; i < 65536; i++) {
      const value = Math.round((32768 + (i % 256) * rise) * 256);
      pixels.set([value >> 16, (value >> 8) & 255, value & 255, 255], i * 4);
    }
    shadeSlope(pixels, {z: 15, y});
    return pixels;
  }
  // At the equator each pixel spans 4.78 m, near 45° it spans 3.38 m.
  assert.equal(ramp(1, 16384)[3], 0);
  const equator = ramp(2, 16384), north = ramp(2, 11787);
  for (const i of [0, 128, 65535]) {
    const k = i * 4;
    assert.ok(equator[k + 3] > 0 && equator[k + 3] < 112);
    assert.ok(north[k + 1] < 128 && north[k + 1] > 32);
    assert.ok(north[k + 3] > 144 && north[k + 3] < 168);
  }
  assert.ok(ramp(3, 11787)[2] > 32);
});

test('slope fades in, interpolates RGBA across 35° and saturates at 45°', () => {
  const {slopeColor, slopeLegend, STYLE} = client().api;
  function color(degrees) {
    const pixel = new Uint8ClampedArray(4);
    slopeColor(degrees, pixel, 0);
    return [...pixel];
  }
  assert.deepEqual(color(18), [255,220,0,0]);
  assert.deepEqual(color(20.5), [255,220,0,56]);
  assert.deepEqual(color(26), [255,174,0,128]);
  assert.deepEqual(color(35), [244,32,32,168]);
  assert.deepEqual(color(40), [197,32,126,182]);
  assert.deepEqual(color(80), [150,32,220,195]);
  const key = slopeLegend();
  assert.match(key, /linear-gradient/);
  for (const {degrees,rgba} of STYLE.slope) {
    assert.deepEqual(color(degrees), [...rgba]);
    assert.ok(key.includes(degrees+'°') && key.includes('rgba('+rgba.slice(0,3)+','+rgba[3]/255+')'));
    assert.deepEqual(color(degrees - 0.001), color(degrees + 0.001));
  }
});

const docs = path.join(__dirname, '../docs');
const assets = process.env.SNOWRECON_ASSET_DIR || docs;
const readJSON = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const hasBundle = !!process.env.SNOWRECON_ASSET_DIR ||
  ['snowrecon_plots.geojson','snowrecon_parcels.geojson','snowrecon_neighbors']
    .some(name => fs.existsSync(path.join(assets, name)));
function plotFeatures() {
  if (hasBundle) return readJSON(path.join(assets, 'snowrecon_plots.geojson')).features;
  const plots = readJSON(path.join(__dirname, '../data/snowrecon_outlines.geojson')).features;
  for (const {properties:p} of plots) p.deck = p.id.startsWith('MT-') ? 'montana' : 'japan';
  return plots;
}
function parcelFeatures(country) {
  if (hasBundle) return readJSON(path.join(assets, 'snowrecon_parcels.geojson')).features;
  const source = readJSON(path.join(docs, country+'_parcels.geojson')).features;
  for (const {properties:p} of source) {
    p.kind = country+'-parcel';
    if (country === 'jp') p.label = (p.place || p.area)+' '+p.chiban;
  }
  return source;
}

if (hasBundle) test('each plot has only public boundary coordinates and forest status', () => {
  const dir = path.join(assets, 'snowrecon_neighbors');
  const plots = JSON.parse(fs.readFileSync(path.join(dir, '../snowrecon_plots.geojson')));
  const expected = fs.readdirSync(dir);
  const ids = new Set(plots.features.map(f => f.properties.id + '.geojson'));
  const current = JSON.parse(fs.readFileSync(path.join(assets, 'snowrecon_current_cards.json')));
  for (const card of current.cards) {
    const file = card.id + '.geojson';
    const bytes = fs.readFileSync(path.join(dir, file));
    assert.equal(require('node:crypto').createHash('sha256').update(bytes).digest('hex'), card.neighbors.sha256);
    ids.add(file);
  }
  for (const file of ids) assert.ok(expected.includes(file), file);
  // Marker-only units and Japanese lots retain their nearby linework.
  const source = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/snowrecon_outlines.geojson')));
  const outlines = new Set(source.features.map(f => f.properties.id + '.geojson'));
  for (const file of expected) assert.ok(ids.has(file) || outlines.has(file), file);
  // The December 2026 AMX query returned no nearby edges for these footprints.
  const unmapped = new Set([4,6,7,8,12,13,17,21,23,25,28,30,35,36]
    .map(n=>'HON-'+String(n).padStart(3,'0')+'.geojson'));
  for (const file of expected) {
    const data = JSON.parse(fs.readFileSync(path.join(dir, file)));
    assert.deepEqual(Object.keys(data).sort(), ['features', 'type']);
    assert.equal(data.type, 'FeatureCollection');
    assert.equal(data.features.length === 0, unmapped.has(file), file);
    for (const f of data.features) {
      assert.deepEqual(Object.keys(f).sort(), ['geometry', 'properties', 'type']);
      assert.equal(f.type, 'Feature');
      assert.deepEqual(Object.keys(f.properties), ['forest']);
      assert.equal(typeof f.properties.forest, 'boolean');
      assert.deepEqual(Object.keys(f.geometry).sort(), ['coordinates', 'type']);
      assert.equal(f.geometry.type, 'MultiLineString');
      assert.ok(f.geometry.coordinates.length > 0);
      for (const line of f.geometry.coordinates) {
        assert.ok(Array.isArray(line) && line.length >= 2);
        assert.ok(line.every(pt => Array.isArray(pt) && pt.length === 2 &&
          pt.every(Number.isFinite) && Math.abs(pt[0]) <= 180 && Math.abs(pt[1]) <= 90), file);
      }
    }
  }
});

test('no deals, archives or picks follow a switch of database or room, even after reload', async () => {
  const storage = memoryStorage(), c = syncUI(storage);
  for (const kind of ['deals', 'archives', 'picks']) {
    c.reads.set('rooms/A/'+kind, Promise.resolve({val:()=>({key:{u:kind, notes:'private', reason:'private'}})}));
  }
  c.connect(db, 'A');
  await tick();
  assert.deepEqual(Array.from(c.books(), b=>Object.keys(b).length), [1,1,1,1]);
  c.disconnect();
  c.connect('https://second.invalid', 'B');
  await tick();
  assert.deepEqual(c.writes, []);
  assert.deepEqual(Array.from(c.books(), b=>Object.keys(b).length), [0,0,0,0]);
  const fresh = syncUI(storage);
  fresh.connect(db, 'B');
  await tick();
  fresh.connect('https://second.invalid', 'A');
  await tick();
  assert.deepEqual(fresh.writes, []);
  assert.deepEqual(Array.from(fresh.books(), b=>Object.keys(b).length), [0,0,0,0]);
});

for (const kind of ['pin', 'note']) {
  test('late '+kind+' success after disconnect cannot replay over a peer edit', async () => {
    const storage = memoryStorage(), c = client(storage), a = room('A');
    const transaction = a.transaction.bind(a);
    let finish;
    a.transaction = async (...args) => {
      const result = await transaction(...args);
      if (!finish) await new Promise(resolve => {finish = resolve;});
      return result;
    };
    await c.api.attachSync(a);
    if (kind === 'pin') {
      const ui = leaflet(c);
      await c.api.mount({snowrecon_id:plot});
      ui.addPin();
    } else c.edit('mine');
    await tick();
    assert.equal(a.writes.length, 1);
    c.api.disconnectSync();
    await c.api.attachSync(room('B', {[plot]:{note:'other room'}}));
    finish();
    await tick();
    assert.equal(c.api.loadNotes()[plot].note, 'other room');
    a.data[plot] = {note:'peer', pins:[]};
    await client(storage).api.attachSync(a);
    assert.equal(a.writes.length, 1);
    assert.equal(a.data[plot].note, 'peer');
    assert.equal(a.data[plot].pins.length, 0);
  });
}

test('late success cannot clear a later offline edit to the same note', async () => {
  const storage = memoryStorage(), c = client(storage), a = room('A');
  let finish;
  const transaction = a.transaction.bind(a);
  a.transaction = async (...args) => {
    const result = await transaction(...args);
    await new Promise(resolve => {finish = resolve;});
    return result;
  };
  await c.api.attachSync(a);
  c.edit('sent');
  await tick();
  a.goOffline();
  c.edit('later');
  finish();
  await tick();
  a.transaction = transaction;
  await client(storage).api.attachSync(a);
  assert.equal(a.data[plot].note, 'later');
});

test('two open tabs save different plots without clobbering each other', async () => {
  const storage = memoryStorage(), a = client(storage), b = client(storage);
  b.api.bindNotes('RN-18');
  a.edit('first');
  b.edit('second');
  const notes = client(storage).api.loadNotes();
  assert.deepEqual([notes[plot]?.note, notes['RN-18']?.note], ['first','second']);
});

test('offline pending edits survive other tabs saving in different rooms', async () => {
  const storage = memoryStorage(), a = room('A'), b = room('B');
  const first = client(storage), second = client(storage);
  await first.api.attachSync(a);
  await second.api.attachSync(b);
  a.goOffline();
  b.goOffline();
  first.edit('pending A');
  second.edit('pending B');
  await client(storage).api.attachSync(a);
  await client(storage).api.attachSync(b);
  assert.deepEqual([a.data[plot]?.note, b.data[plot]?.note], ['pending A', 'pending B']);
});

test('reload before debounce preserves both local and offline room input', async () => {
  const storage = memoryStorage(), c = client(storage), a = room('A');
  c.field.value = 'last keystroke';
  c.field.oninput();
  assert.equal(client(storage).field.value, 'last keystroke');
  await c.api.attachSync(a);
  a.goOffline();
  c.field.value = 'offline';
  c.field.oninput();
  await client(storage).api.attachSync(a);
  assert.equal(a.data[plot]?.note, 'offline');
});

test('legacy Montana unit lookups assemble both U11 lots or fall back to the marker', () => {
  const {unitBoundary} = client().api;
  const plots = plotFeatures(), parcels = parcelFeatures('mt');
  const boundary = (id, name, lat, m2, lots = parcels) => {
    const ft = plots.find(f => f.properties.id === 'MT-' + id);
    return ft && unitBoundary({name:'Montana '+name, lat, m2}, ft, lots);
  };
  const name = '13-1871-10-1-01-01 + 13-1871-11-1-01-02';
  const east = parcels.find(f => f.properties.parcel === '13187111101020000');
  const west = plots.find(f => f.properties.id === 'MT-O69');
  const unit = boundary('U11', name, 46.63471, 3842000);
  assert.ok(unit);
  const original = plots.find(f => f.properties.id === 'MT-U11');
  if (JSON.stringify(original.geometry) === JSON.stringify(west.geometry)) {
    assert.ok(JSON.stringify(unit.geometry).includes(JSON.stringify(east.geometry.coordinates[0])));
    assert.equal(boundary('U11', name, 46.63471, 3842000, []), null);
  }
  for (const [id, lots, lat, m2] of [
    ['U05','04-1977-34-1-01-01 + 04-1977-35-1-01-02',46.67147,3874000],
    ['U18','13-1177-05-1-01-01 + 13-1177-08-1-01-01',46.03522,4215000],
    ['U17','04-2198-13-2-01-01 + 04-2198-13-1-01-01',46.89085,2212000],
    ['U29','04-2198-13-3-01-01 + 04-2198-13-2-01-01',46.8849,2335000],
  ]) assert.ok(!boundary(id, lots, lat, m2), id);
  assert.ok(boundary('U10','56-3956-09-1-01-01 + 56-3956-10-1-01-01',48.20359,5157000));
});

test('upgrading the map retains local and pending room records without mixing them', async () => {
  const storage = memoryStorage(), scope = db+'\nA';
  storage.setItem('snowrecon_map_notes_v1', JSON.stringify({[plot]:{note:'local'}}));
  storage.setItem('snowrecon_map_notes_by_room_v1', JSON.stringify({[scope]:{[plot]:{note:'offline',pins:[pin]}}}));
  storage.setItem('snowrecon_map_notes_pending_v1', JSON.stringify({[scope]:{[plot]:{
    note:{}, changed:{p1:{added:true}}, deleted:{}
  }}}));
  const c = client(storage), a = room('A'), b = room('B');
  assert.equal(c.field.value, 'local');
  await c.api.attachSync(b);
  assert.deepEqual(b.writes, []);
  await c.api.attachSync(a);
  assert.equal(a.data[plot].pins[0].id, pin.id);
  assert.equal(a.data[plot].note, 'offline');
  await client(storage).api.attachSync(a);
  assert.deepEqual(a.writes, [plot]);
});

test('same-plot pin and note changes in stale tabs preserve both fields', async () => {
  const storage = memoryStorage(), first = client(storage), second = client(storage);
  const ui = leaflet(second);
  await second.api.mount({snowrecon_id:plot});
  first.edit('first note');
  ui.addPin();
  first.edit('next note');
  const saved = client(storage).api.loadNotes()[plot];
  assert.equal(saved.note, 'next note');
  assert.equal(saved.pins.length, 1);
});

test('a reconnect waits for an earlier commit before retrying the same edit', async () => {
  const c = client(), a = room('A');
  let finish;
  const transaction = a.transaction.bind(a);
  a.transaction = async (...args) => {
    const result = await transaction(...args);
    if (!finish) await new Promise(resolve => {finish = resolve;});
    return result;
  };
  await c.api.attachSync(a);
  c.edit('sent');
  await tick();
  c.api.disconnectSync();
  a.data[plot] = {note:'peer'};
  const reconnect = c.api.attachSync(a);
  await tick();
  finish();
  await reconnect;
  assert.deepEqual(a.writes, [plot]);
  assert.equal(a.data[plot].note, 'peer');
  assert.equal(c.api.loadNotes()[plot].note, 'peer');
});

test('explicit disconnect restores local notes and never queues them for the old room', async () => {
  const c = syncUI();
  c.edit('private');
  c.reads.set('rooms/A/snowMapNotes', Promise.resolve({val:()=>({[plot]:{note:'shared'}})}));
  c.connect(db, 'A');
  await tick();
  assert.equal(c.api.exportObject().plots[plot].note, 'shared');
  c.disconnect();
  assert.equal(c.api.exportObject().plots[plot].note, 'private');
  c.edit('still private');
  c.connect(db, 'A');
  await tick();
  assert.deepEqual(c.writes, []);
  c.disconnect();
  assert.equal(c.api.exportObject().plots[plot].note, 'still private');
});

for (const path of ['deals', 'snowMapNotes']) {
  test('edits during and after a failed '+path+' read stay local on retry', async () => {
    const c = syncUI();
    let fail;
    c.reads.set('rooms/C/'+path, new Promise((resolve, reject) => { fail = reject; }));
    c.connect(db, 'C');
    await tick();
    c.edit('while joining');
    fail(Error('denied'));
    await tick();
    assert.equal(c.api.getScope(), 'local');
    assert.equal(c.api.exportObject().plots[plot].note, 'while joining');
    c.api.bindNotes('RN-18');
    c.edit('after failure');
    c.reads.clear();
    c.connect(db, 'C');
    await tick();
    assert.deepEqual(c.writes, []);
    assert.deepEqual(Object.keys(c.api.exportObject().plots), []);
  });
}

test('rejoining a room respects peer deletions of deals, archives and picks', async () => {
  const storage = memoryStorage(), c = syncUI(storage);
  for (const u of ['deals', 'archives', 'picks']) {
    const key = c.sandbox.dealKey(u);
    c.reads.set('rooms/A/'+u, Promise.resolve({val:()=>({[key]:{u, notes:'private'}})}));
  }
  c.connect(db, 'A');
  await tick();
  assert.deepEqual(Array.from(c.books(), b => Object.keys(b).length), [1,1,1,1]);
  c.disconnect();
  const fresh = syncUI(storage);
  fresh.connect(db, 'A');
  await tick();
  assert.deepEqual(fresh.writes, []);
  assert.deepEqual(Array.from(fresh.books(), b => Object.keys(b).length), [0,0,0,0]);
});

test('only unacknowledged book edits retry in the same room, once', async () => {
  const storage = memoryStorage(), c = syncUI(storage);
  c.connect(db, 'A');
  await tick();
  c.sandbox.rejectWrites = true;
  const [deals, archives, picks] = c.books();
  deals.d = {notes:'edited'};
  archives.a = {reason:'edited'};
  picks.p = {reason:'edited'};
  c.sandbox.syncPush('d');
  c.sandbox.archSyncPush('a');
  c.sandbox.pickSyncPush('p');
  await tick();
  assert.equal(c.writes.length, 3);
  c.disconnect();
  const fresh = syncUI(storage);
  fresh.connect(db, 'B');
  await tick();
  assert.deepEqual(fresh.writes, []);
  fresh.connect(db, 'A');
  await tick();
  assert.deepEqual(fresh.writes, c.writes);
  assert.equal(fresh.books()[0].d.notes, 'edited');
  fresh.connect(db, 'A');
  await tick();
  assert.deepEqual(fresh.writes, c.writes);
  assert.deepEqual(Array.from(fresh.books(), b => Object.keys(b).length), [0,0,0,0]);
});

test('local quota failure keeps a visible, scoped warning and an exportable draft', async () => {
  const storage = memoryStorage(), c = client(storage);
  const save = storage.setItem;
  storage.setItem = (key, value) => {
    if (key.startsWith('snowrecon_map_plot_v2:')) throw new DOMException('Full', 'QuotaExceededError');
    save(key, value);
  };
  c.api.bindNotes('FN-02');
  c.edit('rescue');
  assert.equal(c.warning.hidden, false);
  assert.match(c.warning.textContent, /could not be saved.*export/i);
  c.button.onclick();
  assert.equal(JSON.parse(c.copied[0]).plots['FN-02'].note, 'rescue');
  storage.setItem = save;
  c.api.bindNotes('RN-18');
  c.edit('another plot');
  assert.equal(c.warning.hidden, false);
  await c.api.attachSync(room('A'));
  assert.equal(c.warning.hidden, true);
  c.api.disconnectSync();
  c.api.bindNotes('FN-02');
  assert.equal(c.warning.hidden, false);
  c.edit('saved');
  assert.equal(c.warning.hidden, true);
  assert.equal(client(storage).api.loadNotes()['FN-02'].note, 'saved');
});

test('Rankoshi highlights use the named cadastral parcel or fall back to a marker', () => {
  const {plotBoundary} = client().api;
  const plots = plotFeatures(), parcels = parcelFeatures('jp');
  for (const [id, label, lat, lon, m2] of [
    ['B03', '磯谷郡蘭越町 字立川 7', 42.77308, 140.57808, 1032000],
    ['PF-022', '磯谷郡蘭越町 字清水 136-1', 42.79457, 140.40406, 920000],
    ['E01-02', '磯谷郡蘭越町 字水上 250-1', 42.77728, 140.53683, 1035000]
  ]) {
    const ft = plots.find(f => f.properties.id === id);
    const parcel = parcels.find(f => f.properties.label === label);
    const row = {snowrecon_id:id, name:'Rankoshi '+parcel.properties.chiban, lat, lon, m2};
    assert.deepEqual(plotBoundary(row, ft, parcels).geometry, parcel.geometry);
    assert.equal(plotBoundary(row, ft, []), null);
    assert.equal(plotBoundary({...row, lon:lon+1}, ft, parcels), null);
    assert.equal(plotBoundary({...row, m2:m2/2}, ft, parcels), null);
    assert.equal(plotBoundary(row, ft, [parcel, parcel]), null);
  }
});

test('pending removals survive reload and do not repeat after acknowledgement', async () => {
  const storage = memoryStorage(), c = syncUI(storage);
  c.connect(db, 'A');
  await tick();
  c.snapshot('rooms/A/deals', {[c.sandbox.dealKey('deals')]:{u:'deals'}});
  c.sandbox.rejectWrites = true;
  c.sandbox.syncRemove('deals');
  c.sandbox.archSyncRemove('archives');
  c.sandbox.pickSyncRemove('picks');
  await tick();
  assert.equal(c.writes.length, 3);
  const fresh = syncUI(storage);
  for (const u of ['deals', 'archives', 'picks']) {
    const key = fresh.sandbox.dealKey(u);
    fresh.server.set('rooms/A/'+u+'/'+key, {u});
  }
  readServer(fresh);
  fresh.connect(db, 'A');
  await tick();
  assert.deepEqual(fresh.writes, c.writes);
  assert.equal(fresh.server.size,0);
  assert.deepEqual(Array.from(fresh.books(), b => Object.keys(b).length), [0,0,0,0]);
  fresh.reads.clear();
  fresh.connect(db, 'A');
  await tick();
  assert.deepEqual(fresh.writes, c.writes);
});

test('without a deployed map bundle the listing still has a marker', async () => {
  const c = client();
  leaflet(c);
  const markers = [], {L} = c.sandbox;
  c.sandbox.fetch = async () => ({ok:false, status:404});
  const map = L.map();
  map.setView = () => {};
  L.map = () => map;
  L.layerGroup = L.featureGroup;
  L.marker = coords => { markers.push(Array.from(coords)); return L.featureGroup(); };
  const row = {snowrecon_id:'RN-17', lat:42, lon:141};
  await c.api.mount(row, [row]);
  assert.deepEqual(markers, [[row.lat, row.lon]]);
});

test('PF-233 falls back to a marker without verified cadastral lines', async () => {
  const c = client(), {plotBoundary} = c.api;
  const ft = plotFeatures().find(f => f.properties.id === 'PF-233');
  const row = {snowrecon_id:'PF-233', lat:43.93228, lon:142.13493, m2:1817000};
  assert.ok(!plotBoundary(row, ft, []));
  assert.equal(plotBoundary({...row, m2:12584600}, ft, []), null);
  leaflet(c);
  const markers = [], {L} = c.sandbox;
  c.sandbox.fetch = async url => ({
    ok:true, json:async () => ({features:url === 'snowrecon_plots.geojson' ? [ft] : []})
  });
  const map = L.map();
  map.setView = () => {};
  L.map = () => map;
  L.layerGroup = L.featureGroup;
  L.geoJSON = () => L.featureGroup();
  L.marker = coords => { markers.push(Array.from(coords)); return L.featureGroup(); };
  await c.api.mount(row, [row]);
  assert.deepEqual(markers, [[row.lat, row.lon]]);
});

test('explicit archive imports survive unrelated snapshots and reload only in the importing room', async () => {
  const storage = memoryStorage(), c = syncUI(storage);
  const u = 'https://test.invalid/imported', other = 'https://test.invalid/peer';
  c.connect(db, 'A');
  await tick();
  c.importFile({archives:{[u]:{tags:['bad-access'], reason:'no road', ts:1}}});
  assert.equal(c.books()[1][u].reason, 'no road');
  c.snapshot('rooms/A/archives', {[c.sandbox.dealKey(other)]:{u:other, ts:2}});
  assert.equal(c.books()[1][u]?.reason, 'no road');
  assert.ok(c.books()[1][other]);
  assert.deepEqual(c.writes, []);
  c.disconnect();
  assert.equal(c.books()[1][u], undefined);
  const fresh = syncUI(storage);
  fresh.connect(db, 'A');
  await tick();
  assert.equal(fresh.books()[1][u]?.reason, 'no road');
  assert.equal(fresh.books()[1][other], undefined);
  assert.deepEqual((await fresh.exportFile()).archives[u], {tags:['bad-access'], reason:'no road', ts:1});
  fresh.sandbox.unarchiveUrl(u);
  fresh.snapshot('rooms/A/archives', {});
  assert.equal(fresh.books()[1][u], undefined);
  assert.deepEqual(fresh.writes, []);
});

test('a peer-deleted Pass clears the scoped skip and reopens the card without a write', async () => {
  const storage = memoryStorage(), c = syncUI(storage);
  const row = {u:'https://test.invalid/RN-17', snowrecon_id:plot};
  c.connect(db, 'A');
  await tick();
  c.sandbox.snowApplyPass(row);
  await tick();
  assert.equal(c.sandbox.snowMark(row), 'pass');
  assert.equal(c.writes.length, 1);
  c.disconnect();
  const fresh = syncUI(storage);
  fresh.sandbox.snowDeck = () => [row];
  fresh.connect(db, 'A');
  await tick();
  assert.deepEqual(fresh.writes, []);
  assert.equal(fresh.books()[1][row.u], undefined);
  assert.equal(fresh.sandbox.snowMark(row), '');
  assert.equal(fresh.sandbox.snowFirstOpen(0), 0);
  assert.equal(JSON.parse(storage.getItem('triaged_v1:'+JSON.stringify([db,'A'])))[row.u], undefined);
});

test('a focused clean note follows the peer while actual input survives incoming snapshots', async () => {
  const {api, sandbox, field, button, copied} = client(), a = room('A');
  await api.attachSync(a);
  sandbox.document.activeElement = field;
  a.data[plot] = {note:'from peer'};
  api.applyRemote(a.data);
  sandbox.document.activeElement = null;
  field.onblur();
  button.onclick();
  assert.equal(JSON.parse(copied[0]).plots[plot].note, 'from peer');
  assert.equal(field.value, 'from peer');
  sandbox.document.activeElement = field;
  field.value += ' local addition';
  field.oninput();
  api.applyRemote(a.data);
  assert.equal(field.value, 'from peer local addition');
  field.onblur();
  await tick();
  assert.equal(a.data[plot].note, 'from peer local addition');
});

test('failed clipboard and legacy copy offer the unsaved JSON without reporting success', async () => {
  const storage = memoryStorage(), c = client(storage);
  storage.setItem = () => { throw new DOMException('Full', 'QuotaExceededError'); };
  c.edit('only draft');
  assert.equal(c.warning.hidden, false);
  c.sandbox.navigator.clipboard.writeText = async () => { throw Error('denied'); };
  let offered;
  c.sandbox.prompt = (_, text) => { offered = text; };
  Object.assign(c.sandbox.document, {
    createElement: () => ({select(){}, remove(){}}),
    body:{appendChild(){}}, execCommand: () => false
  });
  c.button.textContent = 'Copy / Export';
  c.button.onclick();
  await tick();
  assert.equal(c.button.textContent, 'Copy / Export');
  assert.equal(JSON.parse(offered).plots[plot].note, 'only draft');
  assert.equal(c.warning.hidden, false);
});

for (const prior of [false, true]) {
  test('Back after Pass restores a private import and '+(prior?'the prior room archive':'an empty room'), async () => {
    const c = syncUI();
    const row = {u:'https://test.invalid/RN-17', snowrecon_id:plot};
    const key = c.sandbox.dealKey(row.u), path = 'rooms/A/archives';
    const shared = {u:row.u, tags:['other'], reason:'peer archive', ts:2};
    c.sandbox.snowDeck = () => [row];
    c.sandbox.drawTriage = () => {};
    c.connect(db, 'A');
    await tick();
    if (prior) c.snapshot(path, {[key]:shared});
    c.importFile({archives:{[row.u]:{tags:['bad-access'], reason:'no road', ts:1}}});
    c.sandbox.snowApplyPass(row);
    await tick();
    const pass = c.server.get(path+'/'+key);
    assert.deepEqual(pass.tags, ['triage-skip']);
    c.snapshot(path, {[key]:pass});
    c.sandbox.snowBack();
    await tick();
    assert.deepEqual(c.server.get(path+'/'+key), prior ? shared : undefined);
    c.snapshot(path, prior ? {[key]:shared} : {});
    assert.equal(c.books()[1][row.u].reason, 'no road');
    assert.equal(c.books()[3][row.u], undefined);
    const write = [db, path+'/'+key];
    assert.deepEqual(c.writes, [[db,'rooms/A'], prior ? write : [...write,'remove']]);
  });
}

test('a failed peer watchlist cache write warns without losing the next Pass', async () => {
  const storage = memoryStorage(), c = syncUI(storage);
  const row = {u:'https://test.invalid/RN-17', snowrecon_id:plot};
  c.connect(db, 'A');
  await tick();
  const save = storage.setItem;
  storage.setItem = (k, v) => {
    if (k === 'watchlist_v1:'+JSON.stringify([db,'A'])) throw Error('QuotaExceededError');
    save(k, v);
  };
  c.snapshot('rooms/A/deals', {peer:{u:'peer'}});
  storage.setItem = save;
  c.sandbox.snowApplyPass(row);
  await tick();
  const key = c.sandbox.dealKey(row.u);
  assert.deepEqual(c.writes, [[db,'rooms/A']]);
  assert.deepEqual(c.server.get('rooms/A/archives/'+key).tags, ['triage-skip']);
  assert.equal(c.elements.watchSaveWarning.hidden, false);
  c.snapshot('rooms/A/deals', {});
  assert.equal(c.elements.watchSaveWarning.hidden, true);
  c.disconnect();
  readServer(c);
  c.connect(db, 'A');
  await tick();
  assert.equal(c.sandbox.snowMark(row), 'pass');
  assert.equal(c.books()[3][row.u].k, 'skip');
});

test('an exception during snapshot rendering cannot suppress later room edits', async () => {
  const c = syncUI();
  c.connect(db, 'A');
  await tick();
  c.sandbox.updateWatchChip = () => { throw Error('render failed'); };
  assert.throws(()=>c.snapshot('rooms/A/deals', {}), /render failed/);
  c.sandbox.snowApplyPass({u:plot});
  await tick();
  assert.deepEqual(c.writes, [[db,'rooms/A']]);
  assert.deepEqual(c.server.get('rooms/A/archives/'+c.sandbox.dealKey(plot)).tags, ['triage-skip']);
});

test('Slides follows peer note deletion and new pins without mounting a map', async () => {
  const {api, sandbox, edit} = client(), a = room('A');
  await api.attachSync(a);
  edit('saved');
  await tick();
  api.unmount();
  const badge = {textContent:'Note', hidden:false};
  sandbox.document.getElementById = id => id === 'snowNoteBadge' ? badge : null;
  const html = fs.readFileSync(path.join(__dirname, '../docs/index.html'), 'utf8');
  const start = html.indexOf('    const viewMap=document.getElementById(');
  const end = html.indexOf('    const openFull=', start);
  assert.ok(start >= 0 && end > start);
  vm.runInContext("const r={snowrecon_id:'RN-17'}, snowView='slides';"+html.slice(start,end), sandbox);
  api.applyRemote({});
  assert.equal(api.exportObject().plots[plot], undefined);
  assert.equal(badge.hidden, true);
  assert.match(html, /\.snow-badge:not\(\[hidden\]\)\{display:inline-block/);
  api.applyRemote({[plot]:{pins:[pin]}});
  assert.equal(badge.hidden, false);
  assert.equal(badge.textContent, '1 pin');
});

test('legacy Japan highlights require the cadastral face at the listing point', () => {
  const {plotBoundary} = client().api;
  const read = file => readJSON(path.join(assets, file+'.geojson'));
  // Exercise the old geometry even after a local regeneration.
  const plots = readJSON(path.join(__dirname, '../data/snowrecon_outlines.geojson')).features;
  for (const ft of plots) ft.properties.deck = 'japan';
  for (const [id, lat, lon, m2] of [
    ['PF-021', 42.72884, 140.48694, 1038000],
    ['PF-002', 42.78167, 140.90207, 1659000],
    ['E18-10', 43.18205, 142.552, 815000],
    ['PF-003', 42.77274, 140.91985, 938000]
  ]) {
    const row = {snowrecon_id:id, lat, lon, m2};
    const ft = plots.find(f => f.properties.id === id);
    assert.equal(plotBoundary(row, ft, []), null, id);
    if (!hasBundle) continue;
    const lines = read('snowrecon_neighbors/'+id);
    assert.equal(plotBoundary(row, ft, [], lines), null, id);
  }
  const valid = plots.find(f => f.properties.id === 'HR1-08');
  const listing = {lat:43.77846, lon:141.49361, m2:1989000};
  if (hasBundle) assert.equal(plotBoundary(listing, valid, [], read('snowrecon_neighbors/HR1-08')), valid);

  const row = {lat:0, lon:0, m2:4*111320**2};
  const ring = [[-1,-1],[1,-1],[1,1],[-1,1],[-1,-1]];
  const ft = {properties:{id:'single', deck:'japan'}, geometry:{type:'Polygon', coordinates:[ring]}};
  const lines = {features:[{geometry:{type:'MultiLineString', coordinates:[ring]}}]};
  assert.equal(plotBoundary(row, ft, [], lines), ft);
  assert.equal(plotBoundary({...row, lon:2}, ft, [], lines), null);
  lines.features[0].geometry.coordinates.push([[0,-1],[0,1]]);
  assert.equal(plotBoundary(row, ft, [], lines), null);
});

function archiveRoom(storage) {
  const c = syncUI(storage), row = {u:'https://test.invalid/RN-17', snowrecon_id:plot};
  const key = c.sandbox.dealKey(row.u), path = 'rooms/A/archives';
  c.sandbox.snowDeck = () => [row];
  c.sandbox.drawTriage = () => {};
  return {c, row, key, path};
}

test('Pass and Back restore the corrected room archive without a private import', async () => {
  const {c, row, key, path} = archiveRoom();
  c.connect(db, 'A');
  await tick();
  const corrected = {u:row.u, reason:'corrected', ts:4};
  c.snapshot(path, {[key]:{u:row.u, reason:'old', ts:3}});
  c.snapshot(path, {[key]:corrected});
  assert.equal(c.books()[1][row.u].reason, 'corrected');
  c.sandbox.snowApplyPass(row);
  await tick();
  c.sandbox.snowBack();
  await tick();
  assert.deepEqual(c.server.get(path+'/'+key), corrected);
  assert.equal(c.books()[1][row.u].reason, 'corrected');
});

for (const delivered of [true, false]) {
  test('Back respects a peer edit after Pass, snapshot delivered = '+delivered, async () => {
    const {c, row, key, path} = archiveRoom();
    c.connect(db, 'A');
    await tick();
    c.sandbox.snowApplyPass(row);
    await tick();
    const peer = {...c.server.get(path+'/'+key), reason:'changed by peer'};
    if (delivered) c.snapshot(path, {[key]:peer});
    else c.server.set(path+'/'+key, peer);
    c.sandbox.snowBack();
    await tick();
    assert.deepEqual(c.server.get(path+'/'+key), peer);
    assert.equal(c.books()[1][row.u].reason, peer.reason);
  });
}

test('an offline Back cannot resurrect a peer-deleted archive on retry', async () => {
  const {c, row, key, path} = archiveRoom();
  c.connect(db, 'A');
  await tick();
  c.snapshot(path, {[key]:{u:row.u, reason:'prior', ts:2}});
  c.sandbox.snowApplyPass(row);
  await tick();
  c.sandbox.rejectWrites = true;
  c.sandbox.snowBack();
  await tick();
  c.disconnect();
  c.server.delete(path+'/'+key);
  c.sandbox.rejectWrites = false;
  c.connect(db, 'A');
  await tick();
  assert.equal(c.server.has(path+'/'+key), false);
  assert.equal(c.books()[1][row.u], undefined);
  assert.equal(c.books()[3][row.u], undefined);
});

test('pending and denied archive reads cannot authorize Pass or a destructive Back', async () => {
  const {c, row, key, path} = archiveRoom();
  let reject;
  c.reads.set(path, new Promise((_, fail) => { reject = fail; }));
  const shared = {u:row.u, reason:'shared', ts:2};
  c.server.set(path+'/'+key, shared);
  c.connect(db, 'A');
  await tick();
  c.importFile({archives:{[row.u]:{reason:'private', ts:1}}});
  for (const failed of [false, true]) {
    if (failed) {
      reject(Error('denied'));
      await tick();
      assert.match(c.sandbox.status, /archives.*paused/i);
      assert.equal(c.sandbox.chip, 'partial');
    }
    c.sandbox.snowApplyPass(row);
    c.sandbox.snowBack();
    await tick();
    assert.deepEqual(c.writes, []);
    assert.equal(c.books()[1][row.u].reason, 'private');
    assert.deepEqual(c.server.get(path+'/'+key), shared);
  }
  c.reads.set(path, Promise.resolve({val:()=>({[key]:shared})}));
  c.connect(db, 'A');
  await tick();
  assert.equal(c.sandbox.chip, 'on');
  assert.deepEqual(c.writes, []);
  assert.equal(c.books()[1][row.u].reason, 'private');
  assert.equal(c.sandbox.snowApplyPass(row), true);
  await tick();
  assert.deepEqual(c.server.get(path+'/'+key).tags, ['triage-skip']);
});

test('Back after Keep leaves a new peer archive untouched', async () => {
  const {c, row, key, path} = archiveRoom();
  c.connect(db, 'A');
  await tick();
  c.sandbox.snowApplyKeep(row);
  await tick();
  const peer = {u:row.u, tags:['bad-access'], reason:'new from peer', ts:7};
  c.snapshot(path, {[key]:peer});
  c.sandbox.snowBack();
  await tick();
  assert.deepEqual(c.server.get(path+'/'+key), peer);
  assert.equal(c.books()[1][row.u].reason, peer.reason);
  assert.equal(c.sandbox.snowMark(row), '');
  assert.deepEqual(c.writes.map(w=>w.slice(1)), [
    ['rooms/A'], ['rooms/A/picks/'+key,'remove']
  ]);
});

for (const timing of ['before Pass', 'after Pass', 'undelivered', 'offline Back']) {
  test('Back preserves a pick corrected '+timing, async () => {
    const {c, row, key, path} = archiveRoom();
    const picks = 'rooms/A/picks', old = {u:row.u,tags:['triage-keep'],reason:'old',ts:3};
    const corrected = {...old,reason:'corrected',ts:4};
    c.connect(db, 'A');
    await tick();
    c.snapshot(picks, {[key]:old});
    if (timing === 'before Pass') {
      c.snapshot(picks, {[key]:corrected});
      assert.equal(c.books()[2][row.u].reason, 'corrected');
    }
    c.sandbox.snowApplyPass(row);
    await tick();
    assert.equal(c.server.has(picks+'/'+key), false);
    if (timing === 'after Pass') c.snapshot(picks, {[key]:corrected});
    if (timing === 'undelivered') c.server.set(picks+'/'+key, corrected);
    c.sandbox.rejectWrites = timing === 'offline Back';
    c.sandbox.snowBack();
    await tick();
    if (c.sandbox.rejectWrites) {
      c.disconnect();
      c.server.set(picks+'/'+key, corrected);
      c.sandbox.rejectWrites = false;
      c.connect(db, 'A');
      await tick();
    }
    assert.deepEqual(c.server.get(picks+'/'+key), corrected);
    assert.equal(c.server.has(path+'/'+key), false);
    assert.equal(c.books()[2][row.u].reason, corrected.reason);
    assert.equal(c.books()[3][row.u].ts, corrected.ts);
  });
}

for (const conflict of ['archives','picks']) {
  test('a rejected Pass preserves the pick and unwinds prior steps on '+conflict+' conflict', async () => {
    const {c, row, key, path} = archiveRoom();
    const picks = 'rooms/A/picks', kept = {u:row.u,tags:['triage-keep'],reason:'old',ts:3};
    const peer = {u:row.u,tags:['bad-access'],reason:'corrected',ts:4};
    c.connect(db, 'A');
    await tick();
    c.snapshot(picks, {[key]:kept});
    c.server.set('rooms/A/'+conflict+'/'+key, peer);
    c.sandbox.snowApplyPass(row);
    await tick();
    assert.equal(c.sandbox.snowMark(row), 'keep');
    assert.equal(c.books()[3][row.u].k, 'keep');
    assert.deepEqual(c.server.get(picks+'/'+key), conflict === 'picks' ? peer : kept);
    assert.deepEqual(c.server.get(path+'/'+key), conflict === 'archives' ? peer : undefined);
    assert.equal(c.books()[2][row.u].reason, conflict === 'picks' ? peer.reason : kept.reason);
    if (conflict === 'archives') assert.deepEqual(c.writes, []);
    c.sandbox.snowBack();
    await tick();
    assert.equal(c.sandbox.snowMark(row), 'keep');
  });
}

test('a newer pick survives Back after Keep even before the listener fires', async () => {
  const {c, row, key} = archiveRoom();
  c.connect(db, 'A');
  await tick();
  c.sandbox.snowApplyKeep(row);
  await tick();
  const corrected = {u:row.u, tags:['other'], reason:'peer', ts:8};
  c.server.set('rooms/A/picks/'+key, corrected);
  c.sandbox.snowBack();
  await tick();
  assert.deepEqual(c.server.get('rooms/A/picks/'+key), corrected);
  assert.equal(c.books()[2][row.u].reason, 'peer');
  assert.equal(c.writes.length, 1);
});

test('immediate Back during an atomic Pass restores the prior pick', async () => {
  const {c, row, key, path} = archiveRoom();
  const pick = {u:row.u, tags:['triage-keep'], reason:'old', ts:3};
  c.connect(db, 'A');
  await tick();
  c.snapshot('rooms/A/picks', {[key]:pick});
  c.sandbox.snowApplyPass(row);
  c.sandbox.snowBack();
  await tick();
  assert.equal(c.server.has(path+'/'+key), false);
  assert.deepEqual(c.server.get('rooms/A/picks/'+key), pick);
  assert.equal(c.sandbox.snowMark(row), 'keep');
  assert.equal(c.writes[0][1], 'rooms/A'); // Both changes committed together.
});

test('a pick deleted by a peer during Pass cannot be resurrected by Back', async () => {
  const {c, row, key, path} = archiveRoom();
  c.connect(db, 'A');
  await tick();
  c.snapshot('rooms/A/picks', {[key]:{u:row.u, tags:['triage-keep'], ts:1}});
  c.server.delete('rooms/A/picks/'+key);
  c.sandbox.snowApplyPass(row);
  await tick();
  c.sandbox.snowBack();
  await tick();
  assert.equal(c.server.has('rooms/A/picks/'+key), false);
  assert.equal(c.server.has(path+'/'+key), false);
  assert.equal(c.sandbox.snowMark(row), '');
});

function readServer(c) {
  for (const kind of ['picks', 'archives', 'deals']) {
    const path = 'rooms/A/'+kind;
    c.reads.set(path, Promise.resolve({val: () => Object.fromEntries(
      [...c.server].filter(([k]) => k.startsWith(path+'/'))
        .map(([k,v]) => [k.slice(path.length+1), structuredClone(v)]))}));
  }
}

for (const back of [false, true]) {
  for (const lost of [false, true]) {
    test((lost ? 'lost' : 'late')+' receipt across disconnect during '+(back ? 'Pass and Back' : 'Keep to Pass'), async () => {
      const storage = memoryStorage(), {c,row,key,path} = archiveRoom(storage);
      const picks = 'rooms/A/picks';
      readServer(c);
      c.connect(db,'A');
      await tick();
      if (!back) c.snapshot(picks, {[key]:{u:row.u, tags:['triage-keep'], ts:1}});
      const release = holdReceipt(c, (back ? path : picks)+'/'+key);
      c.sandbox.snowApplyPass(row);
      await tick();
      assert.ok(c.server.has(path+'/'+key));
      assert.equal(c.server.has(picks+'/'+key), false);
      if (back) c.sandbox.snowBack();
      c.disconnect();
      if (!lost) {
        release();
        await tick();
      }
      // A reload can lose the response entirely, even after the server commit.
      const next = lost ? archiveRoom(storage).c : c;
      if (lost) for (const [k,v] of c.server) next.server.set(k,v);
      readServer(next);
      next.connect(db,'A');
      await tick();
      assert.equal(next.server.has(path+'/'+key), !back);
      assert.equal(next.server.has(picks+'/'+key), false);
      assert.equal(next.sandbox.snowMark(row), back ? '' : 'pass');
      if (!lost && !back) {
        next.sandbox.snowBack();
        await tick();
        assert.equal(next.server.get(picks+'/'+key)?.ts, 1);
        assert.equal(next.server.has(path+'/'+key), false);
      }
    });
  }
}

for (const delivered of [true,false]) {
  test('Back cannot mask a newer peer Pass with the prior pick, delivered = '+delivered, async () => {
    const {c,row,key,path} = archiveRoom();
    c.connect(db,'A');
    await tick();
    c.snapshot('rooms/A/picks', {[key]:{u:row.u, tags:['triage-keep'], ts:1}});
    c.sandbox.snowApplyPass(row);
    await tick();
    const peer = {...c.server.get(path+'/'+key), reason:'newer', ts:Date.now()+1};
    if (delivered) c.snapshot(path, {[key]:peer});
    else c.server.set(path+'/'+key, peer);
    c.sandbox.snowBack();
    await tick();
    assert.equal(c.server.has('rooms/A/picks/'+key), false);
    assert.deepEqual(c.server.get(path+'/'+key), peer);
    assert.equal(c.sandbox.snowMark(row), 'pass');
  });
}

function holdReceipt(c, path) {
  let release;
  const held = new Promise(resolve => {release = resolve;});
  // A transaction on a parent also commits its child records.
  c.sandbox.afterCommit = k => k === path || path.startsWith(k+'/') ? held : undefined;
  return release;
}

for (const timing of ['lost receipt', 'peer Pass delivered', 'peer Pass undelivered']) {
  test('Back after archive deletion with '+timing, async () => {
    const storage = memoryStorage(), {c,row,key,path} = archiveRoom(storage);
    const picks = 'rooms/A/picks', kept = {u:row.u, tags:['triage-keep'], ts:1};
    c.connect(db,'A');
    await tick();
    c.snapshot(picks, {[key]:kept});
    c.sandbox.snowApplyPass(row);
    await tick();
    const peer = {...c.server.get(path+'/'+key), reason:'newer', ts:Date.now()+1};
    const release = holdReceipt(c, path+'/'+key);
    c.sandbox.snowBack();
    await tick();
    assert.equal(c.server.has(path+'/'+key), false);
    assert.equal(c.server.has(picks+'/'+key), false);
    if (timing === 'lost receipt') {
      const unrelated = 'rooms/A/deals/'+key;
      c.server.set(unrelated, {u:row.u, notes:'untouched'});
      const next = archiveRoom(storage).c;
      for (const [k,v] of c.server) next.server.set(k,v);
      readServer(next);
      next.connect(db,'A');
      await tick();
      assert.equal(next.server.has(path+'/'+key), false);
      assert.deepEqual(next.server.get(picks+'/'+key), kept);
      assert.equal(next.sandbox.snowMark(row), 'keep');
      assert.deepEqual(next.server.get(unrelated), c.server.get(unrelated));
    } else {
      if (timing === 'peer Pass delivered') c.snapshot(path, {[key]:peer});
      else c.server.set(path+'/'+key, peer);
      release();
      await tick();
      assert.deepEqual(c.server.get(path+'/'+key), peer);
      assert.equal(c.server.has(picks+'/'+key), false);
      assert.equal(c.sandbox.snowMark(row), 'pass');
    }
  });
}

for (const keep of [false,true]) {
  test('Back recovers the original '+(keep ? 'Pass' : 'Keep')+' after losing the forward deletion receipt', async () => {
    const storage = memoryStorage(), {c,row,key,path} = archiveRoom(storage);
    const picks = 'rooms/A/picks', from = keep ? path : picks, to = keep ? picks : path;
    const prior = {u:row.u, tags:[keep ? 'triage-skip' : 'triage-keep'], ts:1};
    c.connect(db,'A');
    await tick();
    c.snapshot(from, {[key]:prior});
    holdReceipt(c, from+'/'+key);
    if (keep) c.sandbox.snowApplyKeep(row);
    else c.sandbox.snowApplyPass(row);
    await tick();
    assert.equal(c.server.has(from+'/'+key),false);
    assert.ok(c.server.has(to+'/'+key));
    c.sandbox.snowBack();
    const next = archiveRoom(storage).c;
    for (const [k,v] of c.server) next.server.set(k,v);
    readServer(next);
    next.connect(db,'A');
    await tick();
    assert.deepEqual(next.server.get(from+'/'+key),prior);
    assert.equal(next.server.has(to+'/'+key),false);
    assert.equal(next.sandbox.snowMark(row),keep ? 'pass' : 'keep');
  });
}

test('Back in the originating tab reverses a Pass completed by another tab', async () => {
  const storage = memoryStorage(), {c,row,key,path} = archiveRoom(storage);
  const picks = 'rooms/A/picks', prior = {u:row.u, tags:['triage-keep'], ts:1};
  c.connect(db,'A');
  await tick();
  c.snapshot(picks, {[key]:prior});
  const release = holdReceipt(c, path+'/'+key);
  c.sandbox.snowApplyPass(row);
  await tick();
  const next = archiveRoom(storage).c;
  for (const [k,v] of c.server) next.server.set(k,v);
  readServer(next);
  next.connect(db,'A');
  await tick();
  assert.equal(next.server.has(picks+'/'+key),false);
  c.snapshot(picks, {});
  c.snapshot(path, {[key]:next.server.get(path+'/'+key)});
  release();
  await tick();
  c.sandbox.snowBack();
  await tick();
  assert.deepEqual(c.server.get(picks+'/'+key),prior);
  assert.equal(c.server.has(path+'/'+key),false);
  assert.equal(c.sandbox.snowMark(row),'keep');
});

const priced = {usd:1000, cf:'Japan', rg:'Test', ac:1, name:'Test plot'};

test('focused first note survives a detail refresh before the watch receipt', async () => {
  const {c,row,key} = archiveRoom(), path = 'rooms/A/deals';
  Object.assign(row,priced);
  c.connect(db,'A');
  await tick();
  const release = holdReceipt(c, path+'/'+key);
  c.sandbox.toggleWatch(row);
  await tick();
  const field = c.elements.dealNotes = {id:'dealNotes', value:'', selectionStart:3, selectionEnd:5};
  c.sandbox.document.activeElement = field;
  c.sandbox.bindNote(row);
  Object.assign(c.sandbox, {openDetailUrl:row.u, DATA:[row], openDetail(){
    field.onblur?.();
    c.elements.dealNotes = {
      value:c.books()[0][row.u].notes,
      focus(){ c.sandbox.document.activeElement = this; },
      setSelectionRange(start,end){ this.range = [start,end]; }
    };
  }});
  c.elements.detailBg.classList.contains = () => true;
  field.value = 'follow up';
  field.oninput?.();
  c.snapshot(path, {[key]:c.server.get(path+'/'+key)});
  release();
  await tick();
  assert.equal(c.server.get(path+'/'+key).notes,'follow up');
  assert.equal(c.books()[0][row.u].notes,'follow up');
  assert.equal(c.elements.dealNotes.value,'follow up');
  assert.equal(c.sandbox.document.activeElement,c.elements.dealNotes);
  assert.deepEqual(c.elements.dealNotes.range,[3,5]);
});

for (const noteFirst of [false,true]) {
  test('an observed watch cannot be recreated after peer deletion and a lost create receipt, note first = '+noteFirst, async () => {
    const storage = memoryStorage(), {c,row,key} = archiveRoom(storage), path = 'rooms/A/deals';
    c.connect(db,'A');
    await tick();
    holdReceipt(c, path+'/'+key);
    c.sandbox.toggleWatch({...row,...priced});
    await tick();
    if (noteFirst) c.sandbox.setDealNotes(row.u,'follow up');
    c.snapshot(path, {[key]:c.server.get(path+'/'+key)});
    if (!noteFirst) c.sandbox.setDealNotes(row.u,'follow up');
    c.snapshot(path, {});
    const next = archiveRoom(storage).c;
    next.connect(db,'A');
    await tick();
    assert.equal(next.server.has(path+'/'+key),false);
    assert.equal(next.books()[0][row.u],undefined);
    assert.deepEqual(next.writes,[]);
  });
}

test('the first offer survives Firebase dropping the empty offers array', async () => {
  const {c,row,key} = archiveRoom(), path = 'rooms/A/deals/'+key;
  c.connect(db,'A');
  await tick();
  const release = holdReceipt(c,path);
  c.sandbox.toggleWatch({...row,...priced});
  await tick();
  delete c.server.get(path).offers;
  c.sandbox.addDealOffer(row.u,{amount:123});
  release();
  await tick();
  for (const deal of [c.server.get(path),c.books()[0][row.u]]) {
    assert.equal(deal.status,'bid');
    assert.deepEqual(structuredClone(deal.offers),[{amount:123}]);
  }
  assert.doesNotMatch(c.sandbox.status,/changed on another device/i);
});

test('the first unpriced SnowRecon watch transaction contains no undefined fields', async () => {
  const {c,row,key} = archiveRoom();
  c.connect(db,'A');
  await tick();
  c.sandbox.toggleWatch(row);
  await tick();
  const sent = c.server.get('rooms/A/deals/'+key);
  assert.equal(sent.u,row.u);
  assert.deepEqual(sent, JSON.parse(JSON.stringify(sent)));
});

test('the first note survives a delayed watch creation receipt', async () => {
  const {c,row,key} = archiveRoom(), path = 'rooms/A/deals/'+key;
  c.connect(db,'A');
  await tick();
  const release = holdReceipt(c, path);
  c.sandbox.toggleWatch(row);
  await tick();
  assert.equal(c.server.get(path).notes, '');
  c.sandbox.setDealNotes(row.u,'follow up');
  release();
  await tick();
  assert.equal(c.server.get(path).notes, 'follow up');
  assert.equal(c.books()[0][row.u].notes, 'follow up');
  assert.doesNotMatch(c.sandbox.status, /changed on another device/i);
});

test('typing across the create receipt preserves peer offers and the latest note', async () => {
  const {c,row,key} = archiveRoom(), path = 'rooms/A/deals/'+key;
  c.connect(db,'A');
  await tick();
  const release = holdReceipt(c, path);
  c.sandbox.toggleWatch(row);
  await tick();
  c.sandbox.setDealNotes(row.u,'f');
  c.sandbox.setDealNotes(row.u,'follow');
  const peer = {...c.server.get(path), offers:[{amount:42}]};
  c.server.set(path, peer);
  const finish = holdReceipt(c, path);
  release();
  await tick();
  c.sandbox.setDealNotes(row.u,'follow up');
  finish();
  await tick();
  assert.deepEqual(c.server.get(path), {...peer, notes:'follow up'});
  assert.equal(c.books()[0][row.u].notes, 'follow up');
});

test('a queued first note respects a peer deletion before the create receipt', async () => {
  const {c,row,key} = archiveRoom(), path = 'rooms/A/deals/'+key;
  c.connect(db,'A');
  await tick();
  const release = holdReceipt(c, path);
  c.sandbox.toggleWatch(row);
  await tick();
  c.sandbox.setDealNotes(row.u,'follow up');
  c.server.delete(path);
  release();
  await tick();
  assert.equal(c.server.has(path), false);
  assert.equal(c.books()[0][row.u], undefined);
});

test('an offline watch and its first note retry together after reload', async () => {
  const storage = memoryStorage(), {c,row,key} = archiveRoom(storage);
  c.connect(db,'A');
  await tick();
  c.sandbox.rejectWrites = true;
  c.sandbox.toggleWatch(row);
  c.sandbox.setDealNotes(row.u,'follow up');
  await tick();
  const next = archiveRoom(storage).c;
  next.connect(db,'A');
  await tick();
  const deal = next.server.get('rooms/A/deals/'+key);
  assert.equal(deal.status, 'watching');
  assert.equal(deal.notes, 'follow up');
  assert.equal(next.books()[0][row.u].notes, 'follow up');
});

test('the last pick removal reveals an already received Pass', async () => {
  const {c,row,key,path} = archiveRoom();
  c.connect(db,'A');
  await tick();
  c.snapshot('rooms/A/picks', {[key]:{u:row.u, tags:['triage-keep'], ts:1}});
  c.snapshot(path, {[key]:{u:row.u, tags:['triage-skip'], ts:2}});
  assert.equal(c.sandbox.snowMark(row), 'keep');
  c.snapshot('rooms/A/picks', {});
  assert.equal(c.sandbox.snowMark(row), 'pass');
  assert.equal(c.sandbox.snowFirstOpen(0), 1);
  assert.deepEqual(c.writes, []);
});

test('two offline tabs retain and retire independent swipes in the same room', async () => {
  const storage = memoryStorage(), {c,row,key,path} = archiveRoom(storage);
  const second = syncUI(storage), other = {u:'https://test.invalid/RN-18'};
  for (const tab of [c,second]) {
    tab.connect(db,'A');
    tab.sandbox.rejectWrites = true;
  }
  await tick();
  c.sandbox.snowApplyPass(row);
  await tick();
  second.sandbox.snowApplyKeep(other);
  await tick();
  const fresh = syncUI(storage);
  fresh.connect(db,'A');
  await tick();
  assert.ok(fresh.server.has(path+'/'+key));
  assert.ok(fresh.server.has('rooms/A/picks/'+c.sandbox.dealKey(other.u)));
  fresh.connect(db,'A');
  await tick();
  assert.equal(fresh.writes.length, 2);
});

for (const overlap of [false,true]) {
  test('retrying a deal note preserves peer offers, overlapping note = '+overlap, async () => {
    const {c,row,key} = archiveRoom(), path = 'rooms/A/deals';
    const deal = {u:row.u, notes:'initial', status:'watching', offers:[]};
    readServer(c);
    c.connect(db,'A');
    await tick();
    c.snapshot(path, {[key]:deal});
    c.sandbox.rejectWrites = true;
    c.sandbox.setDealNotes(row.u,'edited');
    await tick();
    c.disconnect();
    const peer = {u:row.u, notes:overlap ? 'peer' : 'initial', status:'bid', offers:[{amount:42}]};
    c.server.set(path+'/'+key,peer);
    c.sandbox.rejectWrites = false;
    c.connect(db,'A');
    await tick();
    const expected = {...peer, notes:overlap ? 'peer' : 'edited'};
    assert.deepEqual(c.server.get(path+'/'+key),expected);
    assert.deepEqual(structuredClone(c.books()[0][row.u]),expected);
    if (overlap) assert.match(c.sandbox.status, /changed/i);
  });
}

test('a legacy full-deal retry cannot replace an existing offer', async () => {
  const storage = memoryStorage(), {c,row,key} = archiveRoom(storage);
  const pending = 'sync_pending_v1:deals:'+JSON.stringify([db,'A']);
  storage.setItem(pending, JSON.stringify({[key]:{token:'old', value:{u:row.u,notes:'draft',offers:[]}}}));
  const peer = {u:row.u,notes:'peer',offers:[{amount:42}]};
  c.server.set('rooms/A/deals/'+key,peer);
  readServer(c);
  c.connect(db,'A');
  await tick();
  assert.deepEqual(c.writes, []);
  assert.deepEqual(structuredClone(c.books()[0][row.u]),peer);
  assert.match(c.sandbox.status, /changed/i);
  assert.equal(storage.getItem(pending), null);
});

test('queued deal fields merge independently and cannot recreate a deleted deal', async () => {
  const {c,row,key} = archiveRoom(), path = 'rooms/A/deals';
  readServer(c);
  c.connect(db,'A');
  await tick();
  const initial = {u:row.u, notes:'initial', status:'watching'};
  c.snapshot(path, {[key]:initial});
  c.sandbox.rejectWrites = true;
  c.sandbox.setDealNotes(row.u,'draft');
  c.sandbox.setDealNotes(row.u,'final');
  c.sandbox.addDealOffer(row.u,{amount:17});
  await tick();
  c.disconnect();
  const peer = {...initial, offers:[{amount:42}], status:'countered'};
  c.server.set(path+'/'+key,peer);
  c.sandbox.rejectWrites = false;
  c.connect(db,'A');
  await tick();
  assert.deepEqual(c.server.get(path+'/'+key),{...peer,notes:'final'});
  assert.match(c.sandbox.status, /changed/i);
  c.sandbox.rejectWrites = true;
  c.sandbox.setDealNotes(row.u,'another change');
  await tick();
  c.disconnect();
  c.server.delete(path+'/'+key);
  c.sandbox.rejectWrites = false;
  c.connect(db,'A');
  await tick();
  assert.equal(c.server.has(path+'/'+key),false);
  assert.equal(c.books()[0][row.u],undefined);
});

test('a receipt for room A cannot retire a pending swipe on the same plot in B', async () => {
  const storage = memoryStorage(), {c,row,key,path} = archiveRoom(storage);
  readServer(c);
  c.connect(db,'A');
  await tick();
  let release;
  c.sandbox.afterCommit = () => new Promise(resolve => {release = resolve;});
  c.sandbox.snowApplyPass(row);
  await tick();
  c.connect(db,'B');
  await tick();
  c.sandbox.rejectWrites = true;
  c.sandbox.snowApplyKeep(row);
  await tick();
  release();
  await tick();
  assert.equal(c.sandbox.snowMark(row),'keep');
  c.sandbox.rejectWrites = false;
  delete c.sandbox.afterCommit;
  c.connect(db,'A');
  await tick();
  assert.equal(c.sandbox.snowMark(row),'pass');
  assert.ok(c.server.has(path+'/'+key));
  c.connect(db,'B');
  await tick();
  assert.ok(c.server.has('rooms/B/picks/'+key));
});

for (const keep of [true, false]) {
  const previous = keep ? 'archives' : 'picks', next = keep ? 'picks' : 'archives';
  const action = keep ? 'snowApplyKeep' : 'snowApplyPass';
  const tag = keep ? 'triage-skip' : 'triage-keep';

  test('cold Firebase room cache allows changing '+previous+' to '+next, async () => {
    const {c,row,key} = archiveRoom();
    readServer(c);
    c.server.set('rooms/A/'+previous+'/'+key, {u:row.u,tags:[tag],ts:1});
    c.connect(db,'A');
    await tick();
    assert.equal(c.sandbox.chip,'on');
    c.sandbox[action](row);
    await tick();
    assert.deepEqual(c.writes, [[db,'rooms/A']]);
    assert.equal(c.server.has('rooms/A/'+previous+'/'+key),false);
    assert.equal(c.server.get('rooms/A/'+next+'/'+key).u,row.u);
    assert.equal(c.sandbox.snowMark(row),keep ? 'keep' : 'pass');
    assert.doesNotMatch(c.sandbox.status,/changed on another device/i);
  });

  test('a delayed peer '+previous+' snapshot prevents an opposite swipe from an empty card', async () => {
    const {c,row,key} = archiveRoom(), path = 'rooms/A/'+previous;
    c.connect(db,'A');
    await tick();
    const peer = {u:row.u,tags:[tag],ts:1};
    c.server.set(path+'/'+key,peer);
    c.sandbox[action](row);
    await tick();
    assert.deepEqual(c.server.get(path+'/'+key),peer);
    c.snapshot(path,{[key]:peer});
    assert.equal(c.server.has('rooms/A/'+next+'/'+key),false);
    assert.equal(c.sandbox.snowMark(row),keep ? 'pass' : 'keep');
    assert.match(c.sandbox.status,/changed on another device/i);
  });
}

test('Keep preserves an unrelated archive arriving before its snapshot', async () => {
  const {c,row,key,path} = archiveRoom();
  c.connect(db,'A');
  await tick();
  const other = {u:row.u,tags:['bad-access'],ts:1};
  c.server.set(path+'/'+key,other);
  c.sandbox.snowApplyKeep(row);
  await tick();
  assert.deepEqual(c.server.get(path+'/'+key),other);
  assert.equal(c.server.get('rooms/A/picks/'+key).u,row.u);
});

for (const approve of [false,true]) {
  test('Firebase key order preserves a logged offer, early approval = '+approve, async () => {
    const {c,row,key} = archiveRoom(), path = 'rooms/A/deals/'+key;
    c.connect(db,'A');
    await tick();
    c.sandbox.toggleWatch(row);
    await tick();
    const release = holdReceipt(c,path);
    const offer = {date:'2026-01-01',amount:123,response:'',approve_you:false,approve_siri:false,sent:false};
    c.sandbox.addDealOffer(row.u,offer);
    await tick();
    const stored = c.server.get(path);
    stored.offers[0] = Object.fromEntries(Object.entries(stored.offers[0]).sort());
    if (approve) c.sandbox.toggleOfferField(row.u,0,'approve_you');
    release();
    await tick();
    for (const deal of [c.server.get(path), c.books()[0][row.u]])
      assert.equal(deal.offers[0].approve_you,approve);
    assert.doesNotMatch(c.sandbox.status,/changed on another device/i);
  });
}

for (const kind of ['note','pin']) {
  test('a committed '+kind+' snapshot survives a lost receipt and reload without replay', async () => {
    const storage = memoryStorage(), c = client(storage), a = room('A');
    const transaction = a.transaction.bind(a);
    a.transaction = async (...args) => {
      await transaction(...args);
      return new Promise(()=>{});
    };
    await c.api.attachSync(a);
    if (kind === 'pin') {
      const ui = leaflet(c);
      await c.api.mount({snowrecon_id:plot});
      ui.addPin();
    } else c.edit('mine');
    await tick();
    assert.equal(a.writes.length,1);
    c.api.applyRemote(await a.read());
    const peer = {note:'newer',pins:[],ts:Date.now()+1000};
    a.data[plot] = structuredClone(peer);
    a.transaction = transaction;
    const fresh = client(storage);
    await fresh.api.attachSync(a);
    assert.equal(a.writes.length,1);
    assert.deepEqual(a.data[plot],peer);
    assert.deepEqual(structuredClone(fresh.api.loadNotes()[plot]),peer);
  });
}

test('a failed unwatch cannot delete a newer bid on reconnect', async () => {
  const {c,row,key} = archiveRoom(), path = 'rooms/A/deals';
  readServer(c);
  c.connect(db,'A');
  await tick();
  const deal = {u:row.u,notes:'initial',status:'watching'};
  c.snapshot(path,{[key]:deal});
  c.sandbox.rejectWrites = true;
  c.sandbox.toggleWatch(row);
  await tick();
  c.disconnect();
  const peer = {...deal,notes:'newer',status:'bid',offers:[{amount:42}]};
  c.server.set(path+'/'+key,peer);
  c.sandbox.rejectWrites = false;
  c.connect(db,'A');
  await tick();
  assert.deepEqual(c.server.get(path+'/'+key),peer);
  assert.deepEqual(structuredClone(c.books()[0][row.u]),peer);
  assert.match(c.sandbox.status,/changed on another device/i);
});

test('reordering offers is a change even when the individual objects match', () => {
  const {c} = archiveRoom();
  const first = {amount:123,sent:true}, second = {amount:456,sent:false};
  assert.equal(c.sandbox.matchesDeal({offers:[first,second]}, {offers:[second,first]}),false);
});

test('a legacy unwatch without a prior deal cannot remove a bid', async () => {
  const storage = memoryStorage(), {c,row,key} = archiveRoom(storage);
  const pending = 'sync_pending_v1:deals:'+JSON.stringify([db,'A']);
  storage.setItem(pending, JSON.stringify({[key]:{token:'old',value:null}}));
  const peer = {u:row.u,status:'bid',offers:[{amount:42}]};
  c.server.set('rooms/A/deals/'+key,peer);
  readServer(c);
  c.connect(db,'A');
  await tick();
  assert.deepEqual(c.writes,[]);
  assert.deepEqual(structuredClone(c.books()[0][row.u]),peer);
  assert.match(c.sandbox.status,/changed on another device/i);
  assert.equal(storage.getItem(pending),null);
});

test('a pin snapshot retires only the pin while a new note is pending', async () => {
  const storage = memoryStorage(), c = client(storage), a = room('A');
  const transaction = a.transaction.bind(a);
  a.transaction = async (...args) => {
    await transaction(...args);
    return new Promise(()=>{});
  };
  await c.api.attachSync(a);
  const ui = leaflet(c);
  await c.api.mount({snowrecon_id:plot});
  ui.addPin();
  await tick();
  c.edit('later');
  c.api.applyRemote(await a.read());
  a.data[plot] = {note:'',pins:[]};
  a.transaction = transaction;
  await client(storage).api.attachSync(a);
  assert.equal(a.data[plot].note,'later');
  assert.equal(a.data[plot].pins.length,0);
});

test('western maps discard collapsed lines from previously published bundles', async () => {
  const c = client();
  leaflet(c);
  const {L} = c.sandbox, id = 'ORID-013';
  const ft = {properties:{id, deck:'orid'}, geometry:{type:'Polygon',
    coordinates:[[[0,0],[1,0],[1,1],[0,0]]]}};
  const ring = [[0,0],[0,1],[1,1],[0,0]];
  const lines = {geometry:{type:'MultiLineString',coordinates:[[[1,1],[1,1]],ring]}};
  c.sandbox.fetch = async url => ({ok:true, json:async () => ({
    features:url.startsWith('snowrecon_neighbors/') ? [lines] : url==='snowrecon_plots.geojson' ? [ft] : []
  })});
  let drawn;
  L.geoJSON = data => {
    if(data.features) drawn = data.features[0].geometry.coordinates;
    return L.featureGroup();
  };
  await c.api.mount({snowrecon_id:id});
  await tick();
  assert.deepEqual(drawn, [ring]);
});

test('verified legacy highlights use the full parcel and still check the pin and area', {skip: !hasBundle}, () => {
  const {plotBoundary} = client().api;
  const plots = readJSON(path.join(assets, 'snowrecon_plots.geojson')).features;
  const shards = path.join(__dirname, '../docs/shards');
  const rows = fs.readdirSync(shards).filter(name => name.startsWith('japan.'))
    .flatMap(name => readJSON(path.join(shards, name)));
  for (const id of ['NT1-12','PF-012','PF-221','W1-03','W5-07','W7-02']) {
    const row = rows.find(r => r.snowrecon_id === id);
    const ft = plots.find(f => f.properties.id === id);
    assert.ok(ft && row, id);
    assert.equal(plotBoundary(row, ft, []), ft);
    assert.equal(plotBoundary({...row, m2:row.m2 / 2}, ft, []), null);
    assert.equal(plotBoundary({...row, lon:row.lon + 1}, ft, []), null);
  }
});

test('Lines loads once, shows only the active plot and ignores a late response after switch-off', async () => {
  const {api, sandbox} = client();
  const {layers} = leaflet({sandbox});
  const map = sandbox.L.map();
  map.createPane = () => ({style:{}});
  const button = {isConnected:true, classList:{toggle(){}}, setAttribute(k,v){ this[k]=v; }};
  let requests = 0, resolve, drawn;
  sandbox.fetch = url => {
    assert.equal(url, 'snowrecon_terrain/'+plot+'.geojson');
    requests++;
    return new Promise(done => { resolve=done; });
  };
  sandbox.L.geoJSON = (features, opts) => {
    (drawn ||= []).push(...features.map(f => opts.style(f).color));
    assert.equal(opts.interactive, false);
    return sandbox.L.featureGroup();
  };
  api.bindLines(map, plot, button);
  assert.equal(requests, 0);
  const pending = button.onclick();
  await button.onclick();
  resolve({ok:true, json:async () => ({features:[
    {properties:{id:plot,class:'steep'}}, {properties:{id:'other',class:'return'}},
    {properties:{id:plot,class:'return'}}
  ]})});
  await pending;
  assert.equal(layers.size, 0);
  await button.onclick();
  assert.deepEqual(drawn, ['#fff','#000000','#16d766']);
  assert.equal(layers.size, 1);
  await button.onclick();
  assert.equal(button['aria-pressed'], 'false');
  assert.equal(layers.size, 0);
  assert.equal(requests, 1);
});

test('Lines retries a failed fetch and skips a detached card', async () => {
  const {api, sandbox} = client();
  sandbox.console = {warn(){}};
  const button = {isConnected:true, classList:{toggle(){}}, setAttribute(k,v){ this[k]=v; }};
  let requests = 0, panes = 0;
  sandbox.fetch = async () => ({ok:++requests > 1, json:async () => ({features:[]})});
  api.bindLines({createPane(){ panes++; }}, plot, button);
  await button.onclick();
  assert.equal(button['aria-pressed'], 'false');
  const pending = button.onclick();
  button.isConnected = false;
  await pending;
  assert.equal(requests, 2);
  assert.equal(panes, 0);
});

test('Lines persists on swipe, skips empty plots and prefetches only while enabled', async () => {
  const {api, sandbox} = client();
  const requests = [];
  let idle;
  sandbox.setTimeout = fn => { idle = fn; return 1; };
  sandbox.clearTimeout = () => { idle = null; };
  sandbox.fetch = async url => { requests.push(url); return {status:404}; };
  const button = () => ({isConnected:true, classList:{toggle(){}}, setAttribute(k,v){this[k]=v;}});
  const rows = {a:{has_lines:false}, b:{has_lines:true}, c:{has_lines:false}};
  const first = button();
  api.bindLines({}, 'a', first, rows, 'b');
  assert.equal(idle, undefined);
  await first.onclick();
  assert.deepEqual(requests, []);
  await first.onclick();
  assert.equal(idle, null);
  await first.onclick();
  idle();
  await tick();
  assert.deepEqual(requests, ['snowrecon_terrain/b.geojson']);
  first.isConnected = false;
  const second = button();
  api.bindLines({}, 'b', second, rows, 'c');
  await tick();
  assert.equal(second['aria-pressed'], 'true');
  assert.equal(idle, null);
  await second.onclick();
  await second.onclick();
  assert.equal(requests.length, 1, 'missing shard cached as empty');
});

test('T-bar uses its own on-state, skips failures and cancels next-card prefetch', async () => {
  const {api, sandbox} = client();
  let idle;
  const requests = [];
  sandbox.setTimeout = fn => { idle = fn; return 1; };
  sandbox.clearTimeout = () => { idle = null; };
  sandbox.fetch = async url => { requests.push(url); return {status:404}; };
  const button = () => ({isConnected:true, classList:{toggle(){}}, setAttribute(k,v){this[k]=v;}});
  const rows = {a:{has_tbar:false,has_lines:true}, b:{has_tbar:true,has_lines:false}};
  const first = button();
  api.bindTbar({}, 'a', first, rows, 'b');
  assert.equal(idle, undefined);
  await first.onclick();
  assert.deepEqual(requests, []);
  await first.onclick();
  assert.equal(idle, null);
  await first.onclick();
  idle();
  await tick();
  first.isConnected = false;
  const second = button();
  api.bindTbar({}, 'b', second, rows, 'a');
  api.bindLines({}, 'a', button(), rows, 'b');
  await tick();
  assert.equal(second['aria-pressed'], 'true');
  await second.onclick();
  assert.equal(second['aria-pressed'], 'false');
  assert.deepEqual(requests, ['snowrecon_tbar/b.geojson']);
});

test('map layers follow plot summaries and Honshu lift availability', () => {
  const {LAYERS} = client().api;
  const keys = row => Array.from(LAYERS.filter(l => l.available(row)), l => l.key);
  const row = {deck:'ruby', lift:true, terrain:{has_lines:true,has_tbar:false},
    routes:{cat:{feasible:true,cat_route_km:0}, tracked:{feasible:false}}};
  assert.deepEqual(keys(row), ['sat','topo','slope','lines']);
  assert.deepEqual(keys({...row, deck:'honshu'}), ['sat','topo','slope','lines','lifts']);
  assert.deepEqual(keys({deck:'honshu'}), ['sat','topo','slope']);
  assert.deepEqual(keys({terrain:{return_track_km:1}}), ['sat','topo','slope','return_track']);
  row.terrain.has_tbar = true;
  row.routes.cat.cat_route_km = 1;
  assert.deepEqual(keys(row), ['sat','topo','slope','lines','route','tbar']);
});

test('Planner, Clean and Custom preserve base and round-trip on this device', () => {
  const storage = memoryStorage();
  const {readLayers, saveLayers, withPreset} = client(storage).api;
  const initial = readLayers();
  assert.equal(initial.base, 'sat');
  assert.deepEqual([...initial.layers], ['slope']);
  const planner = withPreset({...initial,base:'topo',layers:['lines','lifts']},'planner');
  assert.deepEqual([...planner.layers], ['slope','lines','route','tbar']);
  saveLayers(planner);
  const restored = client(storage).api.readLayers();
  assert.equal(restored.base, 'topo');
  assert.equal(restored.preset, 'planner');
  assert.deepEqual([...restored.layers], [...planner.layers]);
  const clean = withPreset(restored,'clean');
  assert.deepEqual([...clean.layers], []);
  assert.deepEqual([...withPreset(clean,'custom').layers], ['lines','lifts']);
  assert.equal(storage.length, 1);
  assert.equal(storage.key(0), 'snowrecon_layers_v1');
});

test('layer links override only overlays without changing storage, including empty lists', () => {
  const {readLayers, saveLayers} = client().api;
  saveLayers({...readLayers(), base:'topo'});
  const link = readLayers('#snowrecon?sort=rank&layers=lines%2Croute,tbar,unknown');
  assert.equal(link.base,'topo');
  assert.deepEqual([...link.layers], ['lines','route','tbar']);
  assert.deepEqual([...readLayers('#snowrecon?layers=').layers], []);
  assert.deepEqual([...readLayers().layers], ['slope']);
});

test('blocked and corrupt layer storage use safe defaults', () => {
  const blocked = () => { throw Error('storage unavailable'); };
  const {readLayers,saveLayers} = client({getItem:blocked,setItem:blocked}).api;
  assert.deepEqual([...readLayers().layers], ['slope']);
  saveLayers({...readLayers(),base:'topo',layers:['route']});
  assert.equal(readLayers().base,'topo');
  assert.deepEqual([...readLayers().layers], ['route']);
  const storage = memoryStorage();
  storage.setItem('snowrecon_layers_v1', '{broken');
  assert.deepEqual([...client(storage).api.readLayers().layers], ['slope']);
});

test('legend uses the exact map style objects including dashes and slope thresholds', () => {
  const {STYLE,LAYERS} = client().api;
  const expected = {slope:['slope'], lines:['steep','returnLine'], route:['route'],
    tracked:['route'], tbar:['tbar'], lifts:['lifts']};
  for (const [key,names] of Object.entries(expected)) {
    const {legend} = LAYERS.find(l=>l.key===key);
    assert.equal(legend.length, names.length);
    names.forEach((name,i)=>assert.equal(legend[i].swatch, STYLE[name]));
  }
  assert.equal(STYLE.route.dashArray,'7 5');
  assert.equal(STYLE.lifts.dashArray,'6 5');
});

test('opportunity grid is opt-in and decodes third-order JIS bounds',()=>{
  const {LAYERS,meshBounds,readLayers}=client().api;
  const layer=LAYERS.find(l=>l.key==='opportunity');
  assert.ok(layer.available({cf:'Japan',hasGrid:true}));
  assert.ok(!layer.available({cf:'Japan',deck:'honshu',hasGrid:true}));
  assert.ok(!readLayers().layers.includes('opportunity'));
  assert.ok(readLayers('#snowrecon?layers=opportunity').layers.includes('opportunity'));
  const [[s,w],[n,e]]=meshBounds('64403545');
  assert.equal(s,(64*80+34)/120);
  assert.equal(w,140+55/80);
  assert.ok(Math.abs(n-s-1/120)<1e-12 && Math.abs(e-w-1/80)<1e-12);
});

test('LiDAR gaps are opt-in on HB maps', () => {
  const {LAYERS,readLayers} = client().api;
  const layer = LAYERS.find(l=>l.key==='gaps');
  assert.equal(layer.available({deck:'hokkaido-batch'}),true);
  assert.equal(layer.available({deck:'honshu'}),false);
  assert.equal(readLayers().layers.includes('gaps'),false);
});

test('station markers only use a published restation card', () => {
  const {api, sandbox}=client();
  const report=require('../docs/snowrecon_restation.json');
  const a=report.rows.find(r=>r.attempts[0].trial).attempts[0];
  const [lon,lat]=a.trial;
  sandbox.L={marker:coords=>({bindTooltip:label=>({coords,label})})};
  assert.equal(api.stationMarker({lat,lon}),null);
  const marker=api.stationMarker({lat,lon,osm_road_m:a.trial_m,batch:{lane:'restation'}});
  assert.deepEqual([...marker.coords],[lat,lon]);
  assert.match(marker.label,/DEM1A station/);
});

test('Bitterroot swipe loads its own cadastral lines and fits the highlighted plot', async () => {
  const c = client();
  leaflet(c);
  const {L} = c.sandbox, map = L.map(), layers = [];
  L.map = () => map;
  let fits = 0;
  map.getZoom = () => 15;
  map.fitBounds = () => { fits++; };
  L.geoJSON = (data, options) => {
    layers.push([data.geometry?.type || data.type, options.style.weight]);
    return {...L.featureGroup(), getBounds:()=>({pad:()=>({})})};
  };
  const load = url => JSON.parse(fs.readFileSync(path.join(__dirname, '../docs', url)));
  c.sandbox.fetch = async url => ({ok:url.startsWith('bitterroot/'), json:async()=>load(url)});
  const v = load('bitterroot/index.json').rows[0];
  const row = {...v, snowrecon_id:'BR-'+v.ids.join('-'), deck:'bitterroot'};
  await c.api.mount(row, [row]);
  assert.deepEqual(layers,[['MultiLineString',1.35],['Polygon',3]]);
  assert.equal(fits,1);
});

test('land overlays default to context only and stay in this tab across presets and links', () => {
  const local = memoryStorage(), session = memoryStorage();
  function open(tab) {
    const {api, sandbox} = client(local);
    sandbox.sessionStorage = tab;
    return api;
  }
  const api = open(session);
  const flags = ({parcels,parks,stateLand}) => [parcels,parks,stateLand];
  assert.deepEqual(flags(api.readLayers()), [true,false,false]);
  api.saveLayers({...api.readLayers(), parcels:false, parks:true});
  assert.deepEqual(flags(open(session).readLayers('#snowrecon?layers=route')), [false,true,false]);
  api.saveLayers({...api.withPreset(api.readLayers(),'clean'),stateLand:true});
  assert.deepEqual(flags(open(session).readLayers()), [false,true,true]);
  assert.deepEqual(flags(open(memoryStorage()).readLayers()), [true,false,false]);
});
