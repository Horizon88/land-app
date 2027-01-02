// Run with node --test tests/test_snow_sync.js. Drives Plot Swipe note reconcile and writes.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, '../docs/index.html'), 'utf8');
const pureStart = html.indexOf('// SNOW_NOTES_PURE_BEGIN');
const pureEnd = html.indexOf('// SNOW_NOTES_PURE_END');
const pushStart = html.indexOf('function snowQueueStore');
const pushEnd = html.indexOf('function snowRefreshPinList');
assert.ok(pureStart >= 0 && pureEnd > pureStart && pushStart > pureEnd && pushEnd > pushStart);

const PIN_A = {id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A', src: ''};
const PIN_B = {id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B', src: ''};
const PIN_C = {id: 'c', slideIndex: 0, x: 0.5, y: 0.5, text: 'C', src: ''};
const SCOPE = 'https://x.example\nA';

function harness(server){
  const commits = [];
  const context = {
    console,
    setTimeout,
    Promise,
    Date,
    JSON,
    Math,
    document: {getElementById(){ return null; }},
    localStorage: {
      data: {},
      getItem(k){ return Object.prototype.hasOwnProperty.call(this.data, k) ? this.data[k] : null; },
      setItem(k, v){ this.data[k] = String(v); },
      removeItem(k){ delete this.data[k]; }
    },
    syncApplying: false,
    snowNotesReady: true,
    snowNotesConnecting: false,
    snowNoteDb: 'https://x.example',
    snowNoteRoom: 'A',
    snowNoteGen: 1,
    snowNoteRef: null,
    snowNotes: {},
    snowNoteQueued: {},
    snowNotePending: {},
    snowNoteInflight: {},
    snowNoteAgain: {},
    snowNoteRev: {},
    snowNoteFreshRead: false,
    snowNoteQueueScope: SCOPE,
    snowNoteSyncErrorScope: '',
    snowNoteSyncErrorPlot: '',
    snowConnectSnap: null,
    snowLegacyRoomDb: '',
    snowBaseDb: 'https://x.example',
    snowBaseRoom: 'A',
    snowPendingDb: '',
    snowPendingRoom: '',
    snowNoteSyncError: '',
    snowNotesLoaded: true,
    snowConnectSnapScope: '',
    snowBaseCache: {},
    snowSaveOk: true,
    snowPinIdMaps: {},
    snowQueueCleared: {},
    snowQueueDirty: {},
    snowAdoptUnowned: false,
    snowConnectQueueRev: {},
    snowTabToken: 'test-tab',
    snowNoteEditBase: {},
    SNOW_NOTES_KEY: 'snowrecon_notes_v1',
    commits,
    server
  };
  context.snowNoteRef = {
    child(){
      return {
        transaction(fn){
          const next = fn(context.server);
          context.server = next;
          commits.push(JSON.parse(JSON.stringify(next)));
          return Promise.resolve({committed: true, snapshot: {val(){ return context.server; }}});
        }
      };
    }
  };
  vm.createContext(context);
  vm.runInContext(html.slice(pureStart, pureEnd) + '\n' + html.slice(pushStart, pushEnd) + `
    snowNoteSyncKey = function(rec){ return rec && rec.id; };
    snowRefreshNoteFields = function(){};
  `, context);
  return context;
}

function pins(rec){ return Array.from(rec.pins || [], p => p.id).sort().join(','); }

test('reconcileSnowNotes and snowNoteSyncPush adopt a peer pin removal', async () => {
  const ctx = harness({id: 'MP-01', u: 'u1', note: 'old', pins: [PIN_B], ts: 150});
  ctx.snowNotes['MP-01'] = {id: 'MP-01', u: 'u1', note: 'mine', pins: [PIN_A], ts: 200, rooms: {[SCOPE]: true}};
  ctx.snowNoteRev['MP-01'] = 1;
  ctx.snowNoteQueued['MP-01'] = {noteEdited: true, note: 'mine', pinsEdited: false, addedPins: [], removedIds: [], pinTexts: [], rev: 1};
  vm.runInContext('snowNoteSyncPush("MP-01")', ctx);
  await new Promise(r => setTimeout(r, 20));
  assert.equal(ctx.commits.length, 1);
  assert.equal(pins(ctx.snowNotes['MP-01']), 'b');
  assert.equal(ctx.snowNotes['MP-01'].note, 'mine');
  vm.runInContext('reconcileSnowNotes(' + JSON.stringify({k: ctx.server}) + ')', ctx);
  await new Promise(r => setTimeout(r, 20));
  assert.equal(ctx.commits.length, 1);
  assert.equal(pins(ctx.snowNotes['MP-01']), 'b');
});

test('reconcileSnowNotes keeps a pin added during a retry and stops writing', async () => {
  const ctx = harness({id: 'MP-01', u: 'u1', note: 'mine', pins: [PIN_A, PIN_B], ts: 40});
  ctx.snowNotes['MP-01'] = {id: 'MP-01', u: 'u1', note: 'mine', pins: [PIN_A, PIN_C], ts: 50, rooms: {[SCOPE]: true}};
  ctx.snowNoteRev['MP-01'] = 2;
  ctx.snowNoteQueued['MP-01'] = {noteEdited: true, note: 'mine', pinsEdited: true, addedPins: [PIN_C], removedIds: [], pinTexts: [], rev: 2};
  ctx.snowNotePending['MP-01'] = {room: SCOPE, rev: 1, tries: 0, payload: {id: 'MP-01', note: 'mine', pins: [PIN_A], ts: 30}, diff: {noteEdited: true, note: 'mine', pinsEdited: false}};
  vm.runInContext('reconcileSnowNotes(' + JSON.stringify({k: {id: 'MP-01', u: 'u1', note: 'mine', pins: [PIN_A, PIN_B], ts: 40}}) + ')', ctx);
  await new Promise(r => setTimeout(r, 30));
  assert.equal(pins(ctx.snowNotes['MP-01']), 'a,b,c');
  assert.ok(ctx.commits.length >= 1);
  assert.equal(pins(ctx.server), 'a,b,c');
  const writes = ctx.commits.length;
  vm.runInContext('reconcileSnowNotes(' + JSON.stringify({k: ctx.server}) + ')', ctx);
  await new Promise(r => setTimeout(r, 30));
  assert.equal(ctx.commits.length, writes);
});

test('snowNoteSyncPush rebases a later revert onto the committed note', async () => {
  const ctx = harness({id: 'MP-01', u: 'u1', note: 'old', pins: [PIN_A], ts: 10});
  ctx.snowNotes['MP-01'] = {id: 'MP-01', u: 'u1', note: 'mine', pins: [PIN_A], ts: 20, rooms: {[SCOPE]: true}};
  ctx.snowNoteRev['MP-01'] = 1;
  ctx.snowNoteQueued['MP-01'] = {noteEdited: true, note: 'mine', pinsEdited: false, addedPins: [], removedIds: [], pinTexts: [], rev: 1};
  vm.runInContext('snowNoteSyncPush("MP-01")', ctx);
  ctx.snowNotes['MP-01'] = {id: 'MP-01', u: 'u1', note: 'old', pins: [PIN_A, PIN_C], ts: 30, rooms: {[SCOPE]: true}};
  ctx.snowNoteRev['MP-01'] = 2;
  ctx.snowNoteQueued['MP-01'] = {noteEdited: true, note: 'old', pinsEdited: true, addedPins: [PIN_C], removedIds: [], pinTexts: [], rev: 2};
  await new Promise(r => setTimeout(r, 40));
  assert.equal(ctx.server.note, 'old');
  assert.equal(pins(ctx.server), 'a,c');
  assert.equal(ctx.snowNotes['MP-01'].note, 'old');
});

test('snowNoteSyncPush keeps a peer pin after the local text is cleared', async () => {
  const ctx = harness({id: 'MP-01', u: 'u1', note: 'old', pins: [], ts: 10});
  ctx.snowNotes['MP-01'] = {id: 'MP-01', u: 'u1', note: 'mine', pins: [], ts: 20, rooms: {[SCOPE]: true}};
  ctx.snowNoteRev['MP-01'] = 1;
  ctx.snowNoteQueued['MP-01'] = {noteEdited: true, note: 'mine', pinsEdited: false, addedPins: [], removedIds: [], pinTexts: [], rev: 1};
  vm.runInContext('snowNoteSyncPush("MP-01")', ctx);
  ctx.server = {id: 'MP-01', u: 'u1', note: 'mine', pins: [PIN_B], ts: 40};
  ctx.snowNotes['MP-01'] = {id: 'MP-01', u: 'u1', note: '', pins: [], ts: 30, deleted: true, rooms: {[SCOPE]: true}};
  ctx.snowNoteRev['MP-01'] = 2;
  ctx.snowNoteQueued['MP-01'] = {noteEdited: true, note: '', pinsEdited: false, addedPins: [], removedIds: [], pinTexts: [], rev: 2};
  await new Promise(r => setTimeout(r, 40));
  assert.equal(ctx.server.deleted, undefined);
  assert.equal(ctx.server.note, '');
  assert.equal(pins(ctx.server), 'b');
});

test('reconcileSnowNotes does not replay a queue whose revision was already acknowledged', async () => {
  const ctx = harness({id: 'MP-01', u: 'u1', note: 'peer', pins: [], ts: 200});
  ctx.snowNotes['MP-01'] = {id: 'MP-01', u: 'u1', note: 'mine', pins: [], ts: 150, rooms: {[SCOPE]: true}};
  ctx.snowNoteRev['MP-01'] = 1;
  ctx.snowNoteQueued['MP-01'] = {noteEdited: true, note: 'mine', pinsEdited: false, addedPins: [], removedIds: [], pinTexts: [], rev: 1};
  ctx.snowBaseCache = {[SCOPE]: {'MP-01': {id: 'MP-01', note: 'mine', pins: [], ts: 100, rev: 1}}};
  vm.runInContext('reconcileSnowNotes(' + JSON.stringify({k: {id: 'MP-01', u: 'u1', note: 'peer', pins: [], ts: 200}}) + ')', ctx);
  await new Promise(r => setTimeout(r, 30));
  assert.equal(ctx.commits.length, 0);
  assert.equal(ctx.snowNotes['MP-01'].note, 'peer');
});

test('reconcileSnowNotes keeps a later edit when the confirmed revision is the earlier acknowledgement', async () => {
  const ctx = harness({id: 'MP-01', u: 'u1', note: 'm', pins: [], ts: 20});
  ctx.snowNotes['MP-01'] = {id: 'MP-01', u: 'u1', note: 'mine', pins: [], ts: 30, rooms: {[SCOPE]: true}};
  ctx.snowNoteRev['MP-01'] = 2;
  ctx.snowNoteQueued['MP-01'] = {noteEdited: true, note: 'mine', pinsEdited: false, addedPins: [], removedIds: [], pinTexts: [], rev: 2};
  ctx.snowBaseCache = {[SCOPE]: {'MP-01': {id: 'MP-01', note: 'm', pins: [], ts: 20, rev: 1}}};
  vm.runInContext('reconcileSnowNotes(' + JSON.stringify({k: {id: 'MP-01', u: 'u1', note: 'm', pins: [], ts: 20}}) + ')', ctx);
  await new Promise(r => setTimeout(r, 30));
  assert.equal(ctx.server.note, 'mine');
});

test('reconcileSnowNotes retries a rejected edit after a fresh room read', async () => {
  const ctx = harness({id: 'MP-01', u: 'u1', note: 'old', pins: [], ts: 10});
  ctx.snowNotes['MP-01'] = {id: 'MP-01', u: 'u1', note: 'newer', pins: [], ts: 20, rooms: {[SCOPE]: true}};
  ctx.snowNoteRev['MP-01'] = 1;
  ctx.snowNoteQueued['MP-01'] = {noteEdited: true, note: 'newer', pinsEdited: false, addedPins: [], removedIds: [], pinTexts: [], rev: 1};
  ctx.snowNotePending['MP-01'] = {room: SCOPE, rev: 1, tries: 1, payload: {id: 'MP-01', note: 'newer', pins: [], ts: 20}, diff: {noteEdited: true, note: 'newer'}};
  ctx.snowNoteFreshRead = true;
  vm.runInContext('reconcileSnowNotes(' + JSON.stringify({k: {id: 'MP-01', u: 'u1', note: 'old', pins: [], ts: 10}}) + ')', ctx);
  await new Promise(r => setTimeout(r, 30));
  assert.equal(ctx.commits.length, 1);
  assert.equal(ctx.server.note, 'newer');
});
