// Run with node --test tests/test_snow_notes.js. Checks Plot Swipe note and pin rules.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, '../docs/index.html'), 'utf8');
const start = html.indexOf('// SNOW_NOTES_PURE_BEGIN');
const end = html.indexOf('// SNOW_NOTES_PURE_END');
assert.ok(start >= 0 && end > start);
const api = new Function(html.slice(start, end) + '\nreturn {snowCleanPin, snowCleanRecord, snowReconcileNotes, snowPhotoGesture, snowPinMatchesSlide, snowApplyPinText, snowLoadNotes, snowKeepRemotePins, snowPinIndex, snowApplyConnectPatch, snowRoomScope, snowNoteWriteAllowed, snowAdoptLegacyRoom, snowQueuePinEdit, snowDiffFromBase, snowMergeUnsynced, snowDiffForSync, snowSeenElsewhere, snowApplyEcho, snowApplyPinDiff, snowFoldIntent, snowAssignPinIds, snowPinsKey, snowPinIdMap, snowRewritePinRefs, snowPinList, snowCarryPinIds, snowFinishTransfer};')();

test('pin slide index and coordinates must be safe numbers', () => {
  assert.equal(api.snowCleanPin({slideIndex: '&lt;i&gt;index&lt;/i&gt;', x: 0.2, y: 0.3, text: 'x'}), null);
  assert.equal(api.snowCleanPin({slideIndex: '<i>index</i>', x: 0.2, y: 0.3}), null);
  assert.equal(api.snowCleanPin({slideIndex: 1, x: 1.2, y: 0.3}), null);
  assert.equal(api.snowCleanPin({slideIndex: 1, x: 'nope', y: 0.3}), null);
  const pin = api.snowCleanPin({slideIndex: 1, x: 0.25, y: 0.5, text: '<b>edge</b>', src: 'img/snowrecon/MP-01-region.jpg'});
  assert.deepEqual(pin, {id: '', slideIndex: 1, x: 0.25, y: 0.5, text: '<b>edge</b>', src: 'img/snowrecon/MP-01-region.jpg'});
  const rec = api.snowCleanRecord({id: 'MP-01', u: 'https://example.test/mp-01', note: 'keep', pins: [
    {slideIndex: '<i>index</i>', x: 0.2, y: 0.2},
    {slideIndex: 1, x: 0.4, y: 0.6, text: 'ok', src: 'img/snowrecon/MP-01-region.jpg'}
  ], ts: 4});
  assert.equal(rec.pins.length, 1);
  assert.equal(rec.pins[0].slideIndex, 1);
});

test('pin labels are assigned as text, not markup', () => {
  assert.match(html, /jump\.textContent=snowPinLabel\(pin, i\+1\)/);
  assert.doesNotMatch(html, /photo \$\{\(p\.slideIndex/);
});

test('a newer local edit replaces an older room note', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'new', pins: [], ts: 20, room: true}};
  const remote = {k: {id: 'MP-01', u: 'u1', note: 'old', pins: [], ts: 10}};
  const out = api.snowReconcileNotes(local, remote);
  assert.equal(out.notes['MP-01'].note, 'new');
  assert.equal(out.writes.length, 1);
  assert.equal(out.writes[0].note, 'new');
});

test('a newer room tombstone beats an older local note', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'old', pins: [], ts: 10, room: true}};
  const remote = {k: {id: 'MP-01', u: 'u1', deleted: true, ts: 20}};
  const out = api.snowReconcileNotes(local, remote);
  assert.equal(out.notes['MP-01'].deleted, true);
  assert.equal(out.writes.length, 0);
});

test('an empty snapshot clears a note that came from the same room', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'keep', pins: [], ts: 10, rooms: {A: true}}};
  const out = api.snowReconcileNotes(local, {}, 'A');
  assert.equal(out.notes['MP-01'].deleted, true);
  assert.equal(out.writes[0].deleted, true);
  assert.equal(out.writes[0].u, 'u1');
});

test('an empty snapshot in another room does not delete a note', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'from A', pins: [], ts: 10, rooms: {A: true}}};
  const out = api.snowReconcileNotes(local, {}, 'B');
  assert.equal(out.notes['MP-01'], undefined);
  assert.equal(out.writes.length, 0);
});

test('an unsynced local note is pushed when the room is empty', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'draft', pins: [], ts: 10, rooms: {}}};
  const out = api.snowReconcileNotes(local, {}, 'B');
  assert.equal(out.notes['MP-01'].note, 'draft');
  assert.equal(out.writes[0].note, 'draft');
});

test('a deletion survives reload and stays out of the export shape', () => {
  const loaded = api.snowLoadNotes({'MP-01': {id: 'MP-01', u: 'u1', note: '', pins: [], ts: 30, deleted: true, rooms: {A: true}}});
  assert.equal(loaded['MP-01'].deleted, true);
  assert.equal(loaded['MP-01'].ts, 30);
  const remote = {k: {id: 'MP-01', u: 'u1', note: 'old', pins: [], ts: 10}};
  const out = api.snowReconcileNotes(loaded, remote, 'A');
  assert.equal(out.notes['MP-01'].deleted, true);
  assert.equal(out.writes[0].deleted, true);
});

test('a malformed pin does not throw and a long label is kept', () => {
  assert.doesNotThrow(() => api.snowCleanPin({slideIndex: {toString: 0}, x: 0.1, y: 0.2}));
  assert.equal(api.snowCleanPin({slideIndex: {toString: 0}, x: 0.1, y: 0.2}), null);
  const long = 'a'.repeat(503);
  const pin = api.snowCleanPin({slideIndex: 0, x: 0.2, y: 0.2, text: long});
  assert.equal(pin.text, long);
  const note = 'a'.repeat(4000) + 'END';
  const rec = api.snowCleanRecord({id: 'MP-01', u: 'u1', note, pins: [], ts: 1});
  assert.equal(rec.note, note);
});

test('a room name of constructor does not count as a previous room', () => {
  const rooms = api.snowCleanRecord({id: 'MP-01', u: 'u1', note: 'draft', pins: [], ts: 4, rooms: {}}).rooms;
  assert.equal(Object.prototype.hasOwnProperty.call(rooms, 'constructor'), false);
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'draft', pins: [], ts: 4, rooms: {}}};
  const out = api.snowReconcileNotes(local, {}, 'constructor');
  assert.equal(out.notes['MP-01'].note, 'draft');
  assert.equal(out.notes['MP-01'].deleted, undefined);
});

test('an unacknowledged note survives a rollback snapshot', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'first note', pins: [], ts: 8, rooms: {}}};
  const out = api.snowReconcileNotes(local, {}, 'A', {'MP-01': {ts: 8}});
  assert.equal(out.notes['MP-01'].note, 'first note');
  assert.equal(out.notes['MP-01'].deleted, undefined);
  assert.equal(out.writes.length, 0);
});

test('a repeated deletion is not a new change', () => {
  const remote = {id: 'MP-01', u: 'u1', deleted: true, ts: 8};
  const local = {id: 'MP-01', u: 'u1', deleted: true, ts: 9};
  const merged = api.snowMergeUnsynced(remote, local, {noteEdited: true, note: '', pinsEdited: true, removedIds: ['a']}, true);
  assert.equal(merged.deleted, true);
  assert.equal(merged.unsynced, false);
});

test('an optimistic echo does not queue another write', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'first note', pins: [], ts: 8, rooms: {}}};
  const remote = {k: {id: 'MP-01', u: 'u1', note: 'first note', pins: [], ts: 8}};
  const out = api.snowReconcileNotes(local, remote, 'A', {'MP-01': {ts: 8}});
  assert.equal(out.writes.length, 0);
  assert.equal(out.notes['MP-01'].note, 'first note');
});

test('missing pin ids are derived from the pin itself, not its position', () => {
  const loaded = api.snowLoadNotes({'MP-01': {id: 'MP-01', u: 'u1', note: '', pins: [
    {slideIndex: 0, x: 0.2, y: 0.2, text: 'A'},
    {slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}
  ], ts: 1}});
  const ids = loaded['MP-01'].pins.map(p => p.id);
  assert.notEqual(ids[0], ids[1]);
  const again = api.snowLoadNotes({'MP-01': {id: 'MP-01', u: 'u1', note: '', pins: [
    {slideIndex: 0, x: 0.2, y: 0.2, text: 'A'},
    {slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}
  ], ts: 1}})['MP-01'].pins.map(p => p.id);
  assert.deepEqual(ids, again);
  const migrated = api.snowCleanRecord({id: 'MP-01', note: 'keep', pins: [
    {id: 'pin-MP-01-0-0.2-0.5-private info-img/snowrecon/MP-01-near.jpg', slideIndex: 0, x: 0.2, y: 0.5, text: 'redacted', src: 'img/snowrecon/MP-01-near.jpg'}
  ], ts: 1});
  assert.equal(migrated.pins[0].id.includes('private'), false);
  assert.match(html, /beforePins\[id\]/);
  const oldId = 'pin-MP-01-0-0.2-0.5-private info-img/snowrecon/MP-01-near.jpg';
  const map = api.snowPinIdMap('MP-01', [{id: oldId, slideIndex: 0, x: 0.2, y: 0.5, text: 'redacted', src: 'img/snowrecon/MP-01-near.jpg'}]);
  const queued = api.snowRewritePinRefs({pinTexts: [{id: oldId, text: 'redacted'}], removedIds: [oldId], addedPins: []}, map);
  assert.equal(queued.pinTexts[0].id.includes('private'), false);
  assert.equal(queued.removedIds[0], queued.pinTexts[0].id);
  const listed = api.snowCleanRecord({id: 'MP-01', note: 'keep', pins: {'3': {slideIndex: 0, x: 0.2, y: 0.5, text: 'A', src: 'img/snowrecon/MP-01-near.jpg'}}, ts: 1});
  assert.equal(listed.pins.length, 1);
  const kept = api.snowCarryPinIds('MP-01', [{id: 'a', slideIndex: 0, x: 0.2, y: 0.5, text: 'A', src: ''}], [{id: 'a', slideIndex: 0, x: 0.2, y: 0.5, text: 'new A', src: ''}]);
  assert.equal(kept[0].id, 'a');
  const ui = api.snowCarryPinIds('MP-01', [{id: 'pin-200', slideIndex: 0, x: 0.2, y: 0.5, text: 'replacement', src: ''}], [{id: 'pin-100', slideIndex: 0, x: 0.2, y: 0.5, text: 'first', src: ''}]);
  assert.equal(ui[0].id, 'pin-200');
  const once = api.snowAssignPinIds('MP-01', [{id: 'pin-MP-01-0-0.2-0.5-private info-img/snowrecon/MP-01-near.jpg', slideIndex: 0, x: 0.2, y: 0.5, text: 'redacted', src: 'img/snowrecon/MP-01-near.jpg'}]);
  const carried = api.snowCarryPinIds('MP-01', once, once.concat(once));
  assert.equal(carried[0].id, once[0].id);
});

test('reconnect flushes note writes after the applying flag is cleared', () => {
  const fn = html.slice(html.indexOf('function reconcileSnowNotes'), html.indexOf('function snowRefreshNoteFields'));
  assert.match(fn, /finally\{ syncApplying=false; \}/);
  assert.ok(fn.indexOf('finally{ syncApplying=false; }') < fn.indexOf('snowNoteSyncPush'));
  assert.match(html, /next\.pins\.findIndex\(p=>p\.id===pinId\)/);
  assert.match(html, /if\(snowPhotoFull\)\{ snowPhotoFull=false; applySnowZoom\(\); const fullBtn=document\.getElementById\('snowFull'\)/);
});

test('a note typed before the room read keeps the room pins', () => {
  const remote = {id: 'MP-01', u: 'u1', note: '', pins: [
    {id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'},
    {id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}
  ], ts: 3};
  const typed = api.snowApplyConnectPatch(remote, {id: 'MP-01', u: 'u1', noteEdited: true, note: 'typed early', pinsEdited: false, ts: 9});
  assert.equal(typed.note, 'typed early');
  assert.deepEqual(typed.pins.map(p => p.id), ['a', 'b']);
  const cached = api.snowApplyConnectPatch(remote, {id: 'MP-01', noteEdited: true, note: 'typed early', pinsEdited: false, ts: 9});
  assert.equal(cached.pins.length, 2);
  const cleared = api.snowApplyConnectPatch(remote, {id: 'MP-01', noteEdited: true, note: '', pinsEdited: false, ts: 10});
  assert.equal(cleared.deleted, undefined);
  assert.equal(cleared.pins.length, 2);
  const merged = api.snowReconcileNotes({'MP-01': typed}, {k: remote}, api.snowRoomScope('https://x.example', 'A'));
  assert.equal(merged.writes[0].pins.length, 2);
  assert.match(html, /snowNotesConnecting=true/);
  assert.match(html, /if\(queueDb && queueRoom\)\{/);
});

test('the same room name in another database does not delete notes', () => {
  const roomX = api.snowRoomScope('https://x.example', 'A');
  const roomY = api.snowRoomScope('https://y.example', 'A');
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'from X', pins: [], ts: 10, rooms: {[roomX]: true}}};
  const out = api.snowReconcileNotes(local, {}, roomY);
  assert.equal(out.notes['MP-01'], undefined);
  assert.equal(out.writes.length, 0);
  const legacy = api.snowAdoptLegacyRoom({id: 'MP-01', rooms: {A: true}}, 'https://x.example', 'A');
  assert.equal(legacy.rooms[roomX], true);
  assert.match(html, /snowReconcileNotes\(snowNotes, remote, snowActiveRoom\(\)/);
});

test('typing stops when the stored note no longer matches the last saved text', () => {
  assert.equal(api.snowNoteWriteAllowed('peer', 'mine'), false);
  assert.equal(api.snowNoteWriteAllowed('mine', 'mine'), true);
  assert.match(html, /area\.dataset\.saved=snowNoteOf\(r\)\.note/);
  assert.match(html, /snowRefreshPinList\(r\)/);
  assert.match(html, /\.snow-badge:not\(\[hidden\]\)\{display:inline-block\}/);
  assert.doesNotMatch(html, /\.snow-badge\{display:inline-block/);
});

test('a photo marker resolves the pin id after an earlier pin is deleted', () => {
  const pins = [{id: 'b', text: 'B'}];
  assert.equal(api.snowPinIndex(pins, 'a'), -1);
  assert.equal(api.snowPinIndex(pins, 'b'), 0);
});

test('a pin edit is rejected when that pin id is gone', () => {
  const pins = [
    {id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'},
    {id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}
  ];
  assert.equal(api.snowApplyPinText(pins.slice(1), 'a', 'A changed'), null);
  const next = api.snowApplyPinText(pins, 'a', 'A changed');
  assert.equal(next[0].text, 'A changed');
  assert.equal(next[1].text, 'B');
});

test('a pin stays on its image when an earlier photo fails', () => {
  const pin = {slideIndex: 1, src: 'img/snowrecon/MP-01-region.jpg', x: 0.2, y: 0.3};
  assert.equal(api.snowPinMatchesSlide(pin, 'img/snowrecon/MP-01-region.jpg', 0), true);
  assert.equal(api.snowPinMatchesSlide(pin, 'img/snowrecon/MP-01-terrain.jpg', 1), false);
  const indexed = {slideIndex: 1, x: 0.2, y: 0.3};
  assert.equal(api.snowPinMatchesSlide(indexed, 'img/snowrecon/MP-01-region.jpg', 1), true);
  assert.equal(api.snowPinMatchesSlide(indexed, 'img/snowrecon/MP-01-terrain.jpg', 2), false);
  assert.match(html, /photosOf\(r\)\.indexOf\(src\)/);
});

test('photo gestures ignore controls and zoom only once', () => {
  assert.equal(api.snowPhotoGesture({control: true, scale: 1, dx: 0, dy: 0, doubleTap: true}), 'ignore');
  assert.equal(api.snowPhotoGesture({control: false, scale: 1, dx: 0, dy: 0, doubleTap: true}), 'zoom');
  assert.equal(api.snowPhotoGesture({control: false, scale: 1, dx: -60, dy: 4}), 'next');
  assert.equal(api.snowPhotoGesture({control: false, scale: 2, dx: -60, dy: 4, pan: true, moved: true}), 'pan');
});

test('slide changes keep full screen, and Escape checks the photo first', () => {
  const gestures = html.split("if(action==='next' || action==='prev')").slice(1);
  assert.equal(gestures.length, 2);
  gestures.forEach(block => assert.doesNotMatch(block.slice(0, 280), /snowPhotoFull=false/));
  assert.match(html, /if\(snowMode && snowPhotoFull\) return;/);
  assert.match(html, /if\(snowMode && k==='escape' && snowPhotoFull\)/);
  assert.match(html, /if\(snowPhotoFull\)\{ snowPhotoFull=false; applySnowZoom\(\);/);
  assert.match(html, /area\.onblur=/);
  assert.match(html, /snowIgnoreDblclick=now\+700/);
  assert.match(html, /touchControl=true/);
});

test('a failed save is reported and the draft stays in memory', () => {
  assert.match(html, /Not saved — storage is full/);
  assert.match(html, /function persistSnowNotes/);
});

test('an empty room keeps an unsynced local pin when only the note changes', () => {
  const local = {id: 'MP-01', u: 'u1', note: 'offline', pins: [{id: 'c', slideIndex: 0, x: 0.4, y: 0.4, text: 'C'}], ts: 4};
  const patched = api.snowApplyConnectPatch(null, {id: 'MP-01', noteEdited: true, note: 'offline edited', pinsEdited: false, ts: 8}, local);
  assert.equal(patched.note, 'offline edited');
  assert.equal(patched.pins.length, 1);
  assert.equal(patched.pins[0].id, 'c');
});

test('adding then deleting a pin before the room read cancels that addition', () => {
  const remote = {id: 'MP-01', note: '', pins: [
    {id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'},
    {id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}
  ], ts: 3};
  let queue = api.snowQueuePinEdit({addedPins: [], removedIds: [], pinTexts: []}, [], [{id: 'c', slideIndex: 0, x: 0.5, y: 0.5, text: 'C'}]);
  queue = api.snowQueuePinEdit(queue, [{id: 'c', slideIndex: 0, x: 0.5, y: 0.5, text: 'C'}], []);
  assert.equal(queue.addedPins.length, 0);
  assert.equal(queue.removedIds.length, 0);
  const patched = api.snowApplyConnectPatch(remote, Object.assign({id: 'MP-01', noteEdited: false, ts: 9}, queue), null);
  assert.deepEqual(patched.pins.map(p => p.id), ['a', 'b']);
});

test('a newer pin snapshot keeps an unsynced note edit', () => {
  const remote = {id: 'MP-01', u: 'u1', note: '', pins: [
    {id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'},
    {id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}
  ], ts: 20};
  const local = {id: 'MP-01', u: 'u1', note: 'mine', pins: [], ts: 19};
  const merged = api.snowMergeUnsynced(remote, local, api.snowDiffFromBase(null, local), false);
  assert.equal(merged.note, 'mine');
  assert.deepEqual(merged.pins.map(p => p.id), ['a', 'b']);
  assert.ok(merged.ts > remote.ts);
});

test('an offline note edit keeps a pin the peer added', () => {
  const base = {id: 'MP-01', note: '', pins: [{id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'}], ts: 4};
  const local = {id: 'MP-01', u: 'u1', note: 'mine', pins: base.pins, ts: 8};
  const remote = {id: 'MP-01', u: 'u1', note: '', pins: [
    base.pins[0],
    {id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}
  ], ts: 6};
  const merged = api.snowMergeUnsynced(remote, local, api.snowDiffFromBase(base, local), true);
  assert.equal(merged.note, 'mine');
  assert.deepEqual(merged.pins.map(p => p.id), ['a', 'b']);
});

test('an offline pin survives a later note-only edit', () => {
  const base = {id: 'MP-01', note: '', pins: [{id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'}], ts: 4};
  const local = {id: 'MP-01', u: 'u1', note: 'mine', pins: [
    base.pins[0],
    {id: 'c', slideIndex: 0, x: 0.5, y: 0.5, text: 'C'}
  ], ts: 9};
  const remote = {id: 'MP-01', u: 'u1', note: '', pins: base.pins, ts: 4};
  const merged = api.snowMergeUnsynced(remote, local, api.snowDiffFromBase(base, local), true);
  assert.deepEqual(merged.pins.map(p => p.id), ['a', 'c']);
  const removed = api.snowMergeUnsynced(remote, {id: 'MP-01', note: 'mine', pins: [], ts: 9}, api.snowDiffFromBase(base, {id: 'MP-01', note: 'mine', pins: [], ts: 9}), true);
  assert.equal(removed.pins.length, 0);
  assert.equal(removed.note, 'mine');
});

test('a room deletion keeps new text and does not restore the old pin', () => {
  const base = {id: 'MP-01', note: 'old', pins: [{id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'}], ts: 4};
  const local = {id: 'MP-01', u: 'u1', note: 'new', pins: base.pins, ts: 9};
  const deleted = {id: 'MP-01', u: 'u1', deleted: true, ts: 6};
  const merged = api.snowMergeUnsynced(deleted, local, api.snowDiffFromBase(base, local), true);
  assert.equal(merged.note, 'new');
  assert.equal(merged.pins.length, 0);
  const empty = api.snowMergeUnsynced(null, local, api.snowDiffFromBase(base, local), true);
  assert.equal(empty.note, 'new');
  assert.equal(empty.deleted, undefined);
  const kept = api.snowReconcileNotes({'MP-01': empty}, {}, 'scope', {}, {'MP-01': true});
  assert.equal(kept.notes['MP-01'].note, 'new');
  assert.equal(kept.writes[0].note, 'new');
});

test('a never-synced pin stays in the first patch for a populated room', () => {
  const snap = {id: 'MP-01', note: '', pins: [{id: 'c', slideIndex: 0, x: 0.5, y: 0.5, text: 'C'}]};
  const local = {id: 'MP-01', note: 'mine', pins: snap.pins, ts: 4};
  const diff = api.snowDiffForSync(null, snap, local);
  assert.equal(diff.noteEdited, true);
  assert.deepEqual(diff.addedPins.map(p => p.id), ['c']);
  const remote = {id: 'MP-01', note: '', pins: [{id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'}], ts: 3};
  const merged = api.snowMergeUnsynced(remote, local, diff, false);
  assert.equal(merged.note, 'mine');
  assert.deepEqual(merged.pins.map(p => p.id), ['a', 'c']);
});

test('a record confirmed in another room is not treated as this room', () => {
  const rec = {id: 'MP-01', rooms: {'https://x.example\nA': true}};
  assert.equal(api.snowSeenElsewhere(rec, 'https://x.example\nB'), true);
  assert.equal(api.snowSeenElsewhere(rec, 'https://x.example\nA'), false);
});

test('an unconfirmed draft keeps the room it was typed in', () => {
  const rec = api.snowCleanRecord({id: 'MP-01', u: 'u1', note: 'private A', pins: [], ts: 4, draftScope: 'https://x.example\nA'});
  assert.equal(rec.draftScope, 'https://x.example\nA');
  const merged = api.snowMergeUnsynced({id: 'MP-01', note: 'other', pins: [], ts: 3}, rec, {noteEdited: true, note: 'private A', pinsEdited: false}, false);
  assert.equal(merged.draftScope, 'https://x.example\nA');
});

test('a kept local note survives a newer remote echo', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'newer', pins: [], ts: 10, rooms: {'https://x.example\nA': true}}};
  const remote = {k: {id: 'MP-01', u: 'u1', note: 'mine', pins: [], ts: 20}};
  const out = api.snowReconcileNotes(local, remote, 'https://x.example\nA', {}, {'MP-01': true});
  assert.equal(out.notes['MP-01'].note, 'newer');
});

test('an echo drops a pin the other device removed', () => {
  const local = {id: 'MP-01', note: 'mine', pins: [{id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'}], ts: 20};
  const remote = {id: 'MP-01', note: 'mine', pins: [{id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}], ts: 30};
  const pending = {payload: {note: 'mine', pins: local.pins, ts: 20}};
  const echoed = api.snowApplyEcho(local, remote, null, pending);
  assert.deepEqual(echoed.pins.map(p => p.id), ['b']);
});

test('an echo keeps a pin added after the write and accepts the peer pin', () => {
  const pinA = {id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'};
  const pinB = {id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'};
  const pinC = {id: 'c', slideIndex: 0, x: 0.5, y: 0.5, text: 'C'};
  const local = {id: 'MP-01', note: 'mine', pins: [pinA, pinC], ts: 40};
  const remote = {id: 'MP-01', note: 'mine', pins: [pinA, pinB], ts: 50};
  const queued = {pinsEdited: true, addedPins: [pinC], removedIds: [], pinTexts: []};
  const echoed = api.snowApplyEcho(local, remote, queued, {sent: {note: 'mine', pins: [pinA], ts: 20}, payload: {note: 'mine', pins: [pinA, pinB], ts: 50}});
  assert.deepEqual(echoed.pins.map(p => p.id), ['a', 'b', 'c']);
});

test('a retry echo still accepts a peer pin when the merged payload already has it', () => {
  const pinA = {id: 'a', slideIndex: 0, x: 0.2, y: 0.2, text: 'A'};
  const pinB = {id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'};
  const local = {id: 'MP-01', note: 'newer', pins: [pinA], ts: 40};
  const remote = {id: 'MP-01', note: 'mine', pins: [pinA, pinB], ts: 50};
  const echoed = api.snowApplyEcho(local, remote, {noteEdited: true, note: 'newer', pinsEdited: false}, {sent: {note: 'mine', pins: [pinA], ts: 20}, payload: {note: 'mine', pins: [pinA, pinB], ts: 50}});
  assert.equal(echoed.note, 'newer');
  assert.deepEqual(echoed.pins.map(p => p.id), ['a', 'b']);
});

test('a queued pin addition updates that pin when it already exists', () => {
  const pins = api.snowApplyPinDiff(
    [{id: 'c', slideIndex: 0, x: 0.5, y: 0.5, text: 'C'}],
    {pinsEdited: true, addedPins: [{id: 'c', slideIndex: 0, x: 0.5, y: 0.5, text: 'revised'}], removedIds: [], pinTexts: []}
  );
  assert.equal(pins[0].text, 'revised');
});

test('a delete echo keeps a pin the commit left in the room', () => {
  const local = {id: 'MP-01', note: '', pins: [], ts: 20, deleted: true};
  const remote = {id: 'MP-01', note: '', pins: [{id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}], ts: 30};
  const echoed = api.snowApplyEcho(local, remote, null, {sent: {deleted: true, note: '', pins: []}});
  assert.equal(echoed.deleted, undefined);
  assert.deepEqual(echoed.pins.map(p => p.id), ['b']);
});

test('clearing text after a send keeps a pin the user never removed', () => {
  const intent = api.snowFoldIntent(
    {noteEdited: true, note: 'mine', pinsEdited: false, addedPins: [], removedIds: [], pinTexts: []},
    api.snowDiffFromBase({note: 'mine', pins: []}, {note: '', pins: [], deleted: true})
  );
  assert.equal(intent.note, '');
  assert.equal(intent.pinsEdited, false);
  const applied = api.snowMergeUnsynced({id: 'MP-01', note: 'mine', pins: [{id: 'b', slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}], ts: 4}, {id: 'MP-01', deleted: true, note: '', pins: []}, intent, true);
  assert.equal(applied.note, '');
  assert.deepEqual(applied.pins.map(p => p.id), ['b']);
});

test('an unsent edit that returns to the baseline is not kept as a deletion', () => {
  const base = {id: 'MP-01', note: 'valuable', pins: []};
  const cleared = api.snowDiffForSync(base, null, {id: 'MP-01', note: '', pins: [], deleted: true});
  assert.equal(cleared.noteEdited, true);
  const undone = api.snowDiffForSync(base, null, {id: 'MP-01', note: 'valuable', pins: []});
  assert.equal(undone.noteEdited, false);
  assert.equal(undone.pinsEdited, false);
});

test('a generated pin id stays short and does not contain the label', () => {
  const label = 'private info ' + 'x'.repeat(40);
  const pin = api.snowAssignPinIds('MP-01', [{slideIndex: 1, x: 0.2, y: 0.5, text: label, src: 'img/snowrecon/MP-01-slope.jpg'}])[0];
  assert.ok(pin.id.length < 80);
  assert.equal(pin.id.includes('private'), false);
  assert.equal(api.snowCleanPin(pin).id, pin.id);
});

test('two pins at the same spot keep different identities', () => {
  const pins = [
    {slideIndex: 0, x: 0.2, y: 0.2, text: 'A'},
    {slideIndex: 0, x: 0.2, y: 0.2, text: 'B'}
  ];
  const ids = api.snowAssignPinIds('MP-01', pins).map(p => p.id);
  assert.equal(new Set(ids).size, 2);
  assert.notEqual(ids[0], ids[1]);
});

test('a pin that already has an id still has to be a real pin', () => {
  assert.equal(api.snowAssignPinIds('MP-01', [{id: 'bad', slideIndex: {toString(){ return 0; }}, x: 0.2, y: 0.5, text: 'bad'}]).length, 0);
  assert.equal(api.snowCleanRecord({id: 'MP-01', note: 'keep', pins: [{id: 'wide', slideIndex: 0, x: 2, y: 0.5}], ts: 1}).pins.length, 0);
});

test('pins without ids get the same identity on every copy', () => {
  const pins = [{slideIndex: 0, x: 0.2, y: 0.2, text: 'A'}, {slideIndex: 0, x: 0.8, y: 0.8, text: 'B'}];
  const first = api.snowAssignPinIds('MP-01', pins).map(p => p.id);
  const second = api.snowCleanRecord({id: 'MP-01', note: 'keep', pins, ts: 1}).pins.map(p => p.id);
  assert.deepEqual(first, second);
  assert.equal(new Set(first).size, 2);
});

test('note helpers copy pins and keep a pending connect queue', () => {
  assert.match(html, /pins:\(rec\.pins\|\|\[\]\)\.map\(p=>Object\.assign\(\{\}, p\)\)/);
  assert.match(html, /snowrecon_note_queue_v1/);
  assert.match(html, /snowLoadQueue\(snowNoteDb, snowNoteRoom\)/);
  assert.match(html, /area\.dataset\.saved=snowNoteOf\(r\)\.note/);
  assert.match(html, /if\(list\.dataset\.sig===sig\) return;/);
  assert.match(html, /focusId && p\.id===focusId/);
  assert.match(html, /all\[scope\+'\\n'\+k\]/);
  assert.match(html, /if\(pending && \(pending\.tries\|\|0\)>0\) return;/);
  assert.match(html, /snowPinDraft=null; snowPinFocus=null; snowPinEdit=null;/);
});

test('a transfer only retires its own fields once its room revision is covered', () => {
  const mine={tab:'one', scope:'A', rev:4, note:true, pins:['p']};
  const peer={tab:'two', scope:'B', rev:1, note:true, pins:['other']};
  const drafts={plot:{note:'shared', pins:[{id:'p'}, {id:'other'}],
    owners:{note:'two', p:'one', other:'two'}, staged:{one:mine, two:peer}}};
  const original=structuredClone(drafts);
  assert.equal(api.snowFinishTransfer(drafts, 'plot', 'one', 'A', 3), false);
  assert.equal(api.snowFinishTransfer(drafts, 'plot', 'one', 'B', 4), false);
  assert.equal(api.snowFinishTransfer(drafts, 'plot', 'two', 'A', 4), false);
  assert.deepEqual(drafts, original);
  assert.equal(api.snowFinishTransfer(drafts, 'plot', 'one', 'A', 5), true);
  assert.deepEqual(drafts.plot, {note:'shared', pins:[{id:'other'}],
    owners:{note:'two', other:'two'}, staged:{two:peer}, sent:{p:'A'}});
});
