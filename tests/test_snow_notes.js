// Run with node --test tests/test_snow_notes.js. Checks Plot Swipe note and pin rules.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, '../docs/index.html'), 'utf8');
const start = html.indexOf('// SNOW_NOTES_PURE_BEGIN');
const end = html.indexOf('// SNOW_NOTES_PURE_END');
assert.ok(start >= 0 && end > start);
const api = new Function(html.slice(start, end) + '\nreturn {snowCleanPin, snowCleanRecord, snowReconcileNotes, snowPhotoGesture, snowPinMatchesSlide};')();

test('pin slide index and coordinates must be safe numbers', () => {
  assert.equal(api.snowCleanPin({slideIndex: '&lt;i&gt;index&lt;/i&gt;', x: 0.2, y: 0.3, text: 'x'}), null);
  assert.equal(api.snowCleanPin({slideIndex: '<i>index</i>', x: 0.2, y: 0.3}), null);
  assert.equal(api.snowCleanPin({slideIndex: 1, x: 1.2, y: 0.3}), null);
  assert.equal(api.snowCleanPin({slideIndex: 1, x: 'nope', y: 0.3}), null);
  const pin = api.snowCleanPin({slideIndex: 1, x: 0.25, y: 0.5, text: '<b>edge</b>', src: 'img/snowrecon/MP-01-region.jpg'});
  assert.deepEqual(pin, {slideIndex: 1, x: 0.25, y: 0.5, text: '<b>edge</b>', src: 'img/snowrecon/MP-01-region.jpg'});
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

test('an empty snapshot clears a note that came from the room', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'keep', pins: [], ts: 10, room: true}};
  const out = api.snowReconcileNotes(local, {});
  assert.equal(out.notes['MP-01'].deleted, true);
  assert.equal(out.writes[0].deleted, true);
  assert.equal(out.writes[0].u, 'u1');
});

test('an unsynced local note is pushed when the room is empty', () => {
  const local = {'MP-01': {id: 'MP-01', u: 'u1', note: 'draft', pins: [], ts: 10, room: false}};
  const out = api.snowReconcileNotes(local, {});
  assert.equal(out.notes['MP-01'].note, 'draft');
  assert.equal(out.writes[0].note, 'draft');
});

test('a pin stays on its image when an earlier photo fails', () => {
  const pin = {slideIndex: 1, src: 'img/snowrecon/MP-01-region.jpg', x: 0.2, y: 0.3};
  assert.equal(api.snowPinMatchesSlide(pin, 'img/snowrecon/MP-01-region.jpg', 0), true);
  assert.equal(api.snowPinMatchesSlide(pin, 'img/snowrecon/MP-01-terrain.jpg', 1), false);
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
  assert.match(html, /snowIgnoreDblclick=now\+700/);
  assert.match(html, /touchControl=true/);
});

test('a failed save is reported and the draft stays in memory', () => {
  assert.match(html, /Not saved — storage is full/);
  assert.match(html, /function persistSnowNotes/);
});
