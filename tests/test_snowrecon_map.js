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

function loadApi(storage) {
  const sandbox = {
    window: {},
    global: {},
    localStorage: storage,
    document: {
      getElementById: () => null,
      addEventListener: () => {},
      activeElement: null,
    },
    navigator: {},
    setTimeout,
    clearTimeout,
    console,
  };
  sandbox.window = sandbox;
  sandbox.global = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../docs/snowrecon_map.js'), 'utf8'), sandbox);
  sandbox.SnowReconMap.resetForTests();
  return sandbox.SnowReconMap;
}

test('switching rooms does not publish the previous room notes', async () => {
  const api = loadApi(memoryStorage());
  const writes = [];
  const fake = (room, remote) => ({
    db: 'https://example.firebaseio.com',
    room,
    read: async () => remote,
    write: async (id, rec) => { writes.push({ room, id, rec }); },
    listen: () => () => {},
  });

  await api.attachSync(fake('room-a', {}));
  api.bindNotes('RN-17');
  const rec = api.loadNotes()['RN-17'] || { note: '', pins: [], ts: 0 };
  rec.note = 'room A note';
  rec.pins = [{ id: 'p1', n: 1, lat: 42.6, lon: 140.8, text: 'pin A', ts: 1 }];
  rec.ts = Date.now();
  api.loadNotes()['RN-17'] = rec;
  // persist through a public edit path
  api.flushNotes();
  api.loadNotes()['RN-17'].note = 'room A note';
  api.loadNotes()['RN-17'].pins = [{ id: 'p1', n: 1, lat: 42.6, lon: 140.8, text: 'pin A', ts: 1 }];
  // use attach after local write via reconcile by switching
  api.disconnectSync();

  writes.length = 0;
  await api.attachSync(fake('room-b', {}));
  assert.equal(api.getScope().includes('room-b'), true);
  assert.equal(writes.some(w => w.room === 'room-b' && w.rec && w.rec.note === 'room A note'), false);
  assert.equal(api.loadNotes()['RN-17'], undefined);
  const exported = api.exportObject();
  assert.equal(exported.plots['RN-17'], undefined);
});

test('reconnect writes a newer local note even when the remote id already exists', async () => {
  const api = loadApi(memoryStorage());
  const writes = [];
  let remote = {};
  const session = room => ({
    db: 'https://example.firebaseio.com',
    room,
    read: async () => remote,
    write: async (id, rec) => { writes.push({ id, rec }); remote[id] = rec; },
    listen: () => () => {},
  });
  await api.attachSync(session('room-a'));
  api.bindNotes('RN-17');
  api.loadNotes()['RN-17'] = { note: 'old', pins: [{ id: 'p1', n: 1, lat: 1, lon: 2, text: 'a', ts: 1 }], ts: 10 };
  remote['RN-17'] = { note: 'old', pins: [{ id: 'p1', n: 1, lat: 1, lon: 2, text: 'a', ts: 1 }], ts: 10 };
  api.disconnectSync();
  api.loadNotes()['RN-17'] = { note: 'newer local', pins: [{ id: 'p1', n: 1, lat: 1, lon: 2, text: 'a', ts: 1 }], ts: 20 };
  // mark pending the same way an offline edit would
  api.reconcileRemote(remote);
  writes.length = 0;
  await api.attachSync(session('room-a'));
  assert.equal(writes.some(w => w.id === 'RN-17' && w.rec.note === 'newer local'), true);
});

test('merge keeps a peer pin when the local edit only changed the note', () => {
  const api = loadApi(memoryStorage());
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
  const api = loadApi(memoryStorage());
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
  const storage = memoryStorage();
  const api = loadApi(storage);
  const notes = { value: '', oninput: null, onblur: null };
  // bindNotes needs a textarea; emulate the draft flush path directly
  api.bindNotes('RN-17');
  api.loadNotes();
  // simulate a draft captured for RN-17, then navigation to RN-18
  api.bindNotes('RN-17');
  // write through flush by using export after setting cache
  api.loadNotes()['RN-17'] = { note: '', pins: [], ts: 0 };
  // Use the public flush contract: bindNotes flushes the previous plot first.
  const area = {
    value: 'typed on RN-17',
    oninput: null,
    onblur: null,
  };
  // Re-load with a document that has the notes field
  const sandboxStorage = memoryStorage();
  const elements = { snowNotes: area, snowExport: null, snowNoteBadge: null };
  const sandbox = {
    window: {},
    localStorage: sandboxStorage,
    document: {
      getElementById: id => elements[id] || null,
      addEventListener: () => {},
      activeElement: null,
    },
    navigator: {},
    setTimeout,
    clearTimeout,
    console,
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../docs/snowrecon_map.js'), 'utf8'), sandbox);
  const mapApi = sandbox.SnowReconMap;
  mapApi.resetForTests();
  mapApi.bindNotes('RN-17');
  area.value = 'typed on RN-17';
  area.oninput();
  mapApi.bindNotes('RN-18');
  assert.equal(mapApi.loadNotes()['RN-17'].note, 'typed on RN-17');
  assert.equal((mapApi.loadNotes()['RN-18'] && mapApi.loadNotes()['RN-18'].note) || '', '');
});

test('Terrarium slope colours include tile edges and correct for latitude', () => {
  const {shadeSlope} = loadApi(memoryStorage());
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
