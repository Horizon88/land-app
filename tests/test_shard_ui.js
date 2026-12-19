// Run with node --test tests/test_shard_ui.js. Exercise the actual inline loaders offline.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, '../docs/index.html'), 'utf8');
const section = (start, end) => {
  const a = html.indexOf(start), b = html.indexOf(end, a);
  assert.ok(a >= 0 && b > a);
  return html.slice(a, b);
};
const AsyncFunction = Object.getPrototypeOf(async function(){}).constructor;
const build = new AsyncFunction('readJSON', 'userListings', 'savedPlots', 'DATA', 'updateWatchChip', 'applyXref',
  section('  let MANIFEST;', '  // A code, import or Swipe') +
  section('  let watchRows=', '  function updateWatchChip()') +
  'return {loadCountries, loadedCountries, resolveWatchlist};');

async function fixture() {
  const calls = [];
  const shards = ['Thailand','Canada'].map(cf => ({cf, path:cf+'.json', rows:1}));
  const countries = Object.fromEntries(shards.map(e=>[e.cf,{shards:[e.path],rows:1}]));
  const files = {
    'shards/manifest.json': {shards,countries,total:2},
    'Thailand.json': [{u:'th',cf:'Thailand'}],
    'Canada.json': [{u:'ca',cf:'Canada',usd:500}],
  };
  const api = await build(async p=>{calls.push(p); return files[p];}, [], [], [], ()=>{}, ()=>{});
  calls.length = 0;
  return {calls,files,...api};
}

test('watchlist searches outside the view and handles moved and missing URLs', async ()=>{
  const {calls,loadCountries,loadedCountries,resolveWatchlist} = await fixture();
  await loadCountries(['Thailand']);
  const found = await resolveWatchlist([['ca',{cf:'Canada'}]]);
  assert.equal(found.get('ca').usd,500);
  assert.deepEqual([...loadedCountries],['Thailand']);
  assert.equal((await resolveWatchlist([['ca',{cf:'Thailand'}]])).get('ca').usd,500);
  assert.equal((await resolveWatchlist([['ca',{}],['gone',{}]])).has('gone'),false);
  assert.deepEqual(calls,['Thailand.json','Canada.json']);
});

test('empty and wrong-country responses are retried and cannot imply delisting', async ()=>{
  const {files,calls,loadCountries,loadedCountries,resolveWatchlist} = await fixture();
  const valid = files['Canada.json'];
  files['Canada.json'] = [];
  await assert.rejects(loadCountries(['Canada']),/Incomplete/);
  assert.equal(loadedCountries.size,0);
  files['Canada.json'] = files['Thailand.json'];
  await assert.rejects(resolveWatchlist([['ca',{cf:'Canada'}]]),/incorrect/);
  files['Canada.json'] = valid;
  await loadCountries(['Canada']);
  assert.deepEqual([...loadedCountries],['Canada']);
  assert.deepEqual(calls,Array(3).fill('Canada.json'));
});
