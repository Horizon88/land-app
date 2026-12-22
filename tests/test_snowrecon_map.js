// Run with node --test tests/test_snowrecon_map.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function memoryStorage() {
  const data = {};
  return {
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
  const field = {}, button = {}, copied = [];
  const sandbox = {
    localStorage: storage, setTimeout, clearTimeout, console,
    navigator: {clipboard: {writeText: async text => copied.push(text)}},
    document: {getElementById: id => ({snowNotes: field, snowExport: button})[id]}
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
  return { api, sandbox, edit, button, copied, field };
}

function room(name, initial = {}) {
  const data = structuredClone(initial), writes = [], errors = [];
  return {
    db, room: name, data, writes, errors,
    read: async () => structuredClone(data),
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
  assert.equal(JSON.parse(storage.getItem(c.api.NOTES_KEY))[plot], undefined);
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

test('pin editor sets literal values and clears the old popup before a failed read', async () => {
  const {api, sandbox} = client();
  const events = {}, el = {style:{}}, input = {focus() {}};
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
  sandbox.document.getElementById = id => id === 'snowMap' ? el : null;
  sandbox.document.addEventListener = (name, fn) => { events[name] = fn; };
  sandbox.fetch = async () => ({ok:false});
  sandbox.L = {
    map: () => ({
      removeLayer: layer => layers.delete(layer),
      closePopup() { popupOpen = false; },
      getContainer: () => el, on() {}, invalidateSize() {}
    }),
    featureGroup:group, tileLayer:group, gridLayer:group, divIcon() {},
    marker: () => ({
      on() {}, bindPopup() {}, getPopup: () => popup,
      setPopupContent(html) { contents = html; },
      openPopup() { popupOpen = true; }
    })
  };
  const text = 'A &amp; B';
  await api.attachSync(room('A', {[plot]: {pins:[{...pin, text}]}}));
  await api.mount({snowrecon_id:plot});
  const button = {
    closest: selector => selector === '.snow-pin-pop' ? {getAttribute:()=>pin.id} : button,
    classList: {contains: name => name === 'snow-pin-edit'}
  };
  events.click({target:button, preventDefault(){}, stopPropagation(){}});
  assert.equal(input.value, text);
  assert.ok(popupOpen);
  assert.ok(!contents.includes(text));
  const b = room('B');
  b.read = async () => { throw Error('denied'); };
  const pending = api.attachSync(b);
  assert.equal(popupOpen, false);
  assert.equal(contents, '');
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

function syncUI() {
  const {sandbox, edit, api} = client();
  const apps = [], writes = [], reads = new Map();
  const firebase = {
    apps,
    initializeApp(options, name) {
      const app = {options, name, database: () => ({
        ref(key) {
          const ref = {
            once: () => reads.get(key) || Promise.resolve({val: () => null}),
            on() {}, off() {},
            child: id => app.database().ref(key+'/'+id),
            set: async () => writes.push([options.databaseURL, key]),
            transaction: async update => {
              const value = update(null);
              await ref.set(value);
              return {committed:true, snapshot:{val:()=>value}};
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
    firebase, syncRef:null, archRef:null, pickRef:null, syncGeneration:0,
    lastRemoteKeys:new Set(), lastRemoteArch:new Set(), lastRemotePicks:new Set(),
    watchlist:{}, archives:{}, shortlist:{},
    syncPush(){}, archSyncPush(){}, pickSyncPush(){},
    applyRemote(){}, applyRemoteArch(){}, applyRemotePicks(){}, updateSyncChip(){}, setSyncStatus(){}
  });
  const html = fs.readFileSync(path.join(__dirname, '../docs/index.html'), 'utf8');
  vm.runInContext(html.slice(html.indexOf('  function stopSync('), html.indexOf("  document.getElementById('syncChip').onclick")), sandbox);
  return {connect: (databaseURL, name) => sandbox.connectSync({databaseURL}, name),
    disconnect: sandbox.disconnectSync, edit, api, reads, writes};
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
  api.disconnectSync();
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
  assert.equal(ramp(2, 16384)[3], 0);
  const violet = ramp(2, 11787);
  for (const i of [0, 128, 65535]) {
    assert.deepEqual([...violet.slice(i * 4, i * 4 + 3)], [158, 51, 255]);
    assert.ok(violet[i * 4 + 3] > 0 && violet[i * 4 + 3] < 255);
  }
  assert.deepEqual([...ramp(3, 11787).slice(0, 3)], [255, 36, 187]);
});

test('each plot has only public boundary coordinates and forest status', () => {
  const dir = path.join(__dirname, '../docs/snowrecon_neighbors');
  const plots = JSON.parse(fs.readFileSync(path.join(dir, '../snowrecon_plots.geojson')));
  const expected = plots.features.map(f => f.properties.id + '.geojson').sort();
  assert.deepEqual(fs.readdirSync(dir).sort(), expected);
  for (const file of expected) {
    const data = JSON.parse(fs.readFileSync(path.join(dir, file)));
    assert.deepEqual(Object.keys(data).sort(), ['features', 'type']);
    assert.equal(data.type, 'FeatureCollection');
    assert.ok(data.features.length > 0);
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
