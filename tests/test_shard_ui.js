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
  'return {loadCountries, loadedCountries, loadedRows, resolveWatchlist, resolveSaved};');

async function fixture() {
  const calls = [];
  const shards = ['Thailand','Canada'].map(cf => ({cf, path:cf+'.json', rows:1}));
  const countries = Object.fromEntries(shards.map(e=>[e.cf,{shards:[e.path],rows:1}]));
  const files = {
    'shards/manifest.json': {shards,countries,total:2},
    'Thailand.json': [{u:'th',cf:'Thailand'}],
    'Canada.json': [{u:'ca',cf:'Canada',usd:500}],
  };
  const api = await build(async p=>{calls.push(p); if(files[p] instanceof Error) throw files[p]; return files[p];}, [], [], [], ()=>{}, ()=>{});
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

test('an open tab refreshes a retired path and replaces previously loaded rows', async ()=>{
  const {files,calls,loadCountries,loadedRows,resolveWatchlist} = await fixture();
  await loadCountries(['Thailand']);
  const shards = ['Thailand','Canada'].map(cf=>({cf,path:cf+'.new.json',rows:1}));
  const countries = Object.fromEntries(shards.map(e=>[e.cf,{shards:[e.path],rows:1}]));
  files['shards/manifest.json'] = {shards,countries,total:2};
  files['Canada.json'] = Object.assign(new Error('retired'),{status:404});
  files['Thailand.new.json'] = [{u:'th',cf:'Thailand',usd:101}];
  files['Canada.new.json'] = [{u:'ca',cf:'Canada',usd:301}];
  const [,found] = await Promise.all([loadCountries(['Canada']),resolveWatchlist([['ca',{cf:'Canada'}]])]);
  assert.deepEqual((await loadedRows()).map(r=>r.usd),[101,301]);
  assert.equal(found.get('ca').usd,301);
  assert.equal(calls.filter(p=>p==='shards/manifest.json').length,1);
  assert.equal(calls.filter(p=>p==='Canada.json').length,1);
});

test('a persistent shard 404 is bounded and does not mark the country loaded', async ()=>{
  const {files,calls,loadCountries,loadedCountries} = await fixture();
  files['Canada.json'] = Object.assign(new Error('retired'),{status:404});
  await assert.rejects(loadCountries(['Canada']),/retired/);
  assert.deepEqual(calls,['Canada.json','shards/manifest.json','Canada.json']);
  assert.equal(loadedCountries.size,0);
});

// Execute the inline views and draft handler with only the active tier in DATA.
const buildViews = new Function('resolveSaved','DATA','document','window','pkg','shortlist', `
  const fmtUsd=n=>'$'+n, _usd=fmtUsd, _thb=fmtUsd, offerMessage=r=>({target:r.usd*0.8});
  const findSimilar=()=>[], slCard=r=>r.cf, escHtml=String;
  ${section('  let pickedRows=', '  // ---- cross-reference a plot with')}
  ${section('  async function openShortlistView()', "  document.getElementById('shortlistClose')")}
  return {renderWinners,renderPackage,openShortlistView,draft:window.__draftPackageOffer};
`);

async function savedViews(){
  const api=await fixture();
  api.files['Thailand.json'][0].usd=100;
  api.files['Canada.json'][0].usd=300;
  await api.loadCountries(['Thailand']);
  const elements={};
  const document={getElementById:id=>elements[id]??={
    style:{}, classList:{add(){},toggle(){}}, querySelectorAll:()=>[]
  }};
  const pkg={th:true,ca:true}, shortlist={th:{tags:['land']},ca:{tags:['land']}};
  const views=buildViews(api.resolveSaved,await api.loadedRows(),document,{},pkg,shortlist);
  return {...api,...views,elements,pkg};
}

test('legacy stars and package URLs resolve across tiers and draft the full total', async ()=>{
  const {renderWinners,renderPackage,openShortlistView,draft,elements,loadedCountries}=await savedViews();
  await Promise.all([renderWinners(),renderPackage(),openShortlistView()]);
  assert.match(elements.shortlistBody.innerHTML,/2 picked/);
  assert.match(elements.shortlistBody.innerHTML,/Canada/);
  assert.match(elements.winnersStrip.innerHTML,/Winners · 2/);
  assert.match(elements.packageBar.innerHTML,/\$400/);
  draft();
  assert.match(elements.offerDraftNums.innerHTML,/Package of 2 .*\$400.*\$320/);
  assert.deepEqual([...loadedCountries],['Thailand']);
});

test('pending, failed and unavailable package rows block totals and offer drafts', async ()=>{
  const {renderPackage,draft,elements,files,pkg}=await savedViews();
  const valid=files['Canada.json'];
  files['Canada.json']=[];
  const pending=renderPackage();
  draft();
  assert.equal(elements.offerDraftNums,undefined);
  await pending;
  assert.match(elements.packageBar.innerHTML,/Could not verify/);
  assert.doesNotMatch(elements.packageBar.innerHTML,/\$100|Combined offer/);
  draft();
  assert.equal(elements.offerDraftNums,undefined);
  files['Canada.json']=valid;
  await renderPackage();
  assert.match(elements.packageBar.innerHTML,/\$400/);
  pkg.gone=true;
  await renderPackage();
  draft();
  assert.equal(elements.offerDraftNums,undefined);
  assert.match(elements.packageBar.innerHTML,/Package incomplete/);
});

test('saved views share the legacy download and preserve local plots and price overrides', async ()=>{
  const calls=[];
  const read=async path=>{
    calls.push(path);
    if(path==='shards/manifest.json') throw Object.assign(new Error('legacy'),{status:404});
    return [{u:'ca',cf:'Canada',usd:100}];
  };
  const {resolveSaved,resolveWatchlist}=await build(read,[{u:'local',usd:40}],[],[],()=>{},r=>{r.usd=300;});
  const [saved,watched]=await Promise.all([
    resolveSaved([['ca',true],['local',true]]),resolveWatchlist([['ca',{}]])
  ]);
  assert.equal(saved.get('ca').usd,300);
  assert.equal(watched.get('ca').usd,300);
  assert.equal(saved.get('local').usd,40);
  assert.deepEqual(calls,['shards/manifest.json','listings.json']);
});
