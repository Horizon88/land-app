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
const reviews = require('../docs/snowrecon_decks.js');
const AsyncFunction = Object.getPrototypeOf(async function(){}).constructor;
const build = new AsyncFunction('reviews', 'readJSON', 'userListings', 'savedPlots', 'DATA', 'updateWatchChip', 'applyXref',
  section('  let MANIFEST;', '  const snowHashes =') +
  section('  const snowValues=', '  function mergeListings(') +
  section('  let watchRows=', '  function updateWatchChip()') +
  'return {westRows, loadCountries, loadedCountries, loadedRows, loadComps, compsReady, compsFor, resolveWatchlist, resolveSaved};');

const manifestFor = files => {
  const shards = Object.entries(files).filter(([p])=>p!=='shards/manifest.json')
    .map(([path,rows])=>({cf:rows[0].cf, path, rows:rows.length}));
  const countries = Object.fromEntries(shards.map(e=>[e.cf,{shards:[e.path],rows:e.rows}]));
  return {shards, countries, total:shards.reduce((a,e)=>a+e.rows,0)};
};

const v2 = JSON.parse(fs.readFileSync(path.join(__dirname, '../docs/snowrecon_v2.json')));
async function fixture(rows, {snow=v2, user=[], saved=[], xref=()=>{}}={}) {
  const calls = [];
  const files = rows || {
    'Thailand.json': [{u:'th',cf:'Thailand'}],
    'Canada.json': [{u:'ca',cf:'Canada',usd:500}],
  };
  files['shards/manifest.json'] = manifestFor(files);
  files['snowrecon_v2.json'] = snow;
  files['snowrecon_inholdings.json'] = JSON.parse(fs.readFileSync(path.join(__dirname, '../docs/snowrecon_inholdings.json')));
  const api = await build(reviews,async p=>{calls.push(p); if(files[p] instanceof Error) throw files[p]; return files[p];}, user, saved, [], ()=>{}, xref);
  calls.length = 0;
  return {calls,files,...api};
}

test('a price on request is not a watchlist price cut', ()=>{
  const chip={style:{}};
  const update=new Function('document','watchlist','watchedRow',
    section('  function updateWatchChip()', '  const state = {')+'updateWatchChip();');
  update({getElementById:()=>chip},{poa:{seed_usd:100000},cut:{seed_usd:100000}},
    u=>({usd:u==='poa'?null:90000}));
  assert.match(chip.innerHTML,/↓1</);
});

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

// Execute the inline views, pricing and draft handlers with only the active tier in DATA.
const buildViews = new Function('resolveSaved','loadComps','compsFor','DATA','document','window','pkg','shortlist', `
  const fmtUsd=n=>'$'+n, haversine=()=>0, alert=()=>{};
  const findSimilar=()=>[], slCard=r=>r.snowrecon_id||r.cf, escHtml=String;
  ${section('  function requiresRadius(r)', '  function hasView(r)')}
  ${section('  // ---- fair value + opening-bid model ----', '  window.__draftOffer')}
  ${section('  let pickedRows=', '  // ---- cross-reference a plot with')}
  ${section('  async function openShortlistView()', "  document.getElementById('shortlistClose')")}
  return {renderWinners,renderPackage,openShortlistView,fairValue,offerMessage,draft:window.__draftPackageOffer};
`);

async function savedViews(rows, visible=['Thailand']){
  const api=await fixture(rows);
  if(!rows){
    api.files['Thailand.json'][0].usd=100;
    api.files['Canada.json'][0].usd=300;
  }
  await api.loadCountries(visible);
  const elements={};
  const document={getElementById:id=>elements[id]??={
    style:{}, classList:{add(){},toggle(){}}, querySelectorAll:()=>[]
  }};
  const pkg={th:true,ca:true}, shortlist={th:{tags:['land']},ca:{tags:['land']}};
  const views=buildViews(api.resolveSaved,api.loadComps,api.compsFor,await api.loadedRows(),document,{},pkg,shortlist);
  return {...api,...views,elements,pkg};
}

test('saved offer guidance never widens across land class or possession rights', async ()=>{
  const plot={cf:'Panama',rg:'Colon',tp:'land',m2:1000,usd:20000,lat:9,lon:-79};
  const farm={...plot,land_class:'agricultural'}, rop={...farm,tenure_class:'rop'};
  const rows=[{...rop,u:'subject'}, ...[20,25,30,35,40].map((upm,i)=>({...rop,upm,u:'r'+i})),
    ...[50,55,60,65,70].map((upm,i)=>({...farm,upm,u:'f'+i})),
    ...[200,300,400].map((upm,i)=>({...plot,land_class:'building',upm,u:'b'+i}))];
  const {loadComps,fairValue}=await savedViews({'Panama.json':rows},['Panama']);
  await loadComps(['Panama']);
  assert.equal(fairValue({...plot,u:'subject'}).medUpm,30);
  assert.equal(fairValue({...farm,usd:45000,u:'other'}).medUpm,60);
  assert.equal(fairValue({...farm,u:'other'}),null); // deep discount needs ten asks
  assert.equal(fairValue({...plot,u:'other'}).medUpm,300);
  assert.equal(fairValue({...plot,u:'other',land_class:'forest'}),null);
  assert.equal(fairValue({...plot,u:'other',tenure_class:'rop'}),null);
});

test('national ROP peers cannot price a remote island listing', async ()=>{
  const plot={cf:'Panama',rg:'',tp:'land',m2:5961,usd:80000,tenure_class:'rop'};
  const rows=[70,80,90,100,110].map((upm,i)=>({...plot,u:String(i),upm}));
  const {loadComps,fairValue}=await savedViews({'Panama.json':rows},['Panama']);
  await loadComps(['Panama']);
  assert.equal(fairValue({...plot,u:'island',usd:400000}),null);
  assert.equal(fairValue({...plot,u:'island'}),null);
});

test('Croatian town pins are regional evidence only, for both subjects and peers', async ()=>{
  const plot = {cf:'Croatia',rg:'Istra',tp:'land',m2:1000,usd:150000,lat:45,lon:14};
  const rows = [100,150,200].map((upm,i)=>({...plot,u:String(i),upm,lat:45+i/100}));
  const town = {...plot,lat:45.01,loc_approx:true,upm:1};
  rows.push({...town,u:'a'}, {...town,u:'b'}, {...town,u:'c',lat:45.03,loc_src:'town'},
            {...town,u:'d',lat:45.04,upm:250}, {...plot,u:'poa',poa:true,usd:null,upm:1});
  const {loadComps,fairValue}=await savedViews({'Croatia.json':rows},['Croatia']);
  await loadComps(['Croatia']);
  const fv=fairValue({...plot,u:'subject'});
  assert.match(fv.basis,/≤15 km/);
  assert.deepEqual([fv.n,fv.medUpm],[4,175]); // precise at a shared pin and unique approximate still count
  for(const r of [rows[3],rows[5]]) assert.match(fairValue({...r}).basis,/in Istra/);
  assert.equal(fairValue(rows.at(-1)),null);
});

test('legacy stars and package URLs resolve across tiers and draft the full total', async ()=>{
  const {renderWinners,renderPackage,openShortlistView,draft,elements,loadedCountries}=await savedViews();
  await Promise.all([renderWinners(),renderPackage(),openShortlistView()]);
  assert.match(elements.shortlistBody.innerHTML,/2 picked/);
  assert.match(elements.shortlistBody.innerHTML,/Canada/);
  assert.match(elements.winnersStrip.innerHTML,/Winners · 2/);
  assert.match(elements.packageBar.innerHTML,/\$400/);
  await draft();
  assert.match(elements.offerDraftNums.innerHTML,/Package of 2 .*\$400.*\$340/);
  assert.deepEqual([...loadedCountries],['Thailand']);
});

// A $100k Thai plot with no comps, a $300k Canadian plot and three same-size Canadian comps.
const valuationRows = () => ({
  'Thailand.json': [{u:'th',cf:'Thailand',usd:100000,m2:1000}],
  'Canada.json': [{u:'ca',cf:'Canada',usd:300000,m2:1000,upm:300},
    ...[80,90,100].map((upm,i)=>({u:'comp'+i,cf:'Canada',usd:upm*1000,m2:1000,upm}))],
});

test('offers use the whole country as comps, whatever the map shows, and exclude the subject by URL', async ()=>{
  const offers=[];
  for(const visible of [['Thailand'],['Thailand','Canada'],[]]){
    const {renderPackage,draft,elements,offerMessage,loadedCountries,resolveSaved}=await savedViews(valuationRows(),visible);
    await renderPackage();
    await draft();
    assert.match(elements.offerDraftNums.innerHTML,/ask total <b>\$400,000<\/b> · combined offer <b[^>]*>\$175,000</);
    assert.deepEqual([...loadedCountries],visible);
    const ca=(await resolveSaved([['ca',true]])).get('ca');
    const om=offerMessage(ca);
    assert.equal(om.fv.n,3);
    assert.equal(om.fv.medUpm,90);
    assert.equal(om.target,90000);
    offers.push(elements.offerDraftText.value);
  }
  assert.equal(new Set(offers).size,1);
});

test('pricing refuses to run before the country comps load', async ()=>{
  const {offerMessage,resolveSaved,compsReady}=await savedViews(valuationRows(),['Canada']);
  const ca=(await resolveSaved([['ca',true]])).get('ca');
  assert.equal(compsReady('Canada'),false);
  assert.throws(()=>offerMessage(ca),/not loaded/);
  assert.equal(offerMessage({u:'pasted',usd:1000,m2:100}).target,850);
});

test('an unpriced package row is flagged and blocks the combined offer', async ()=>{
  const rows=valuationRows();
  delete rows['Thailand.json'][0].usd;
  const {renderPackage,draft,elements}=await savedViews(rows);
  await renderPackage();
  assert.match(elements.packageBar.innerHTML,/1 plot has no asking price/);
  assert.doesNotMatch(elements.packageBar.innerHTML,/Combined offer/);
  await draft();
  assert.equal(elements.offerDraftNums,undefined);
});

test('a full load retried after a 404 also loads countries the new manifest added', async ()=>{
  const {files,loadCountries,loadedRows}=await fixture();
  files['Canada.json']=Object.assign(new Error('retired'),{status:404});
  const next={
    'Thailand.v2.json':[{u:'th',cf:'Thailand'}],
    'Canada.v2.json':[{u:'ca',cf:'Canada'}],
    'USA.v2.json':[{u:'us',cf:'USA'}],
  };
  Object.assign(files,next,{'shards/manifest.json':manifestFor(next)});
  await loadCountries(null);
  assert.deepEqual((await loadedRows()).map(r=>r.u).sort(),['ca','th','us']);
});

test('pending, failed and unavailable package rows block totals and offer drafts', async ()=>{
  const {renderPackage,draft,elements,files,pkg}=await savedViews();
  const valid=files['Canada.json'];
  files['Canada.json']=[];
  const pending=renderPackage();
  await draft();
  assert.equal(elements.offerDraftNums,undefined);
  await pending;
  assert.match(elements.packageBar.innerHTML,/Could not verify/);
  assert.doesNotMatch(elements.packageBar.innerHTML,/\$100|Combined offer/);
  await draft();
  assert.equal(elements.offerDraftNums,undefined);
  files['Canada.json']=valid;
  await renderPackage();
  assert.match(elements.packageBar.innerHTML,/\$400/);
  pkg.gone=true;
  await renderPackage();
  await draft();
  assert.equal(elements.offerDraftNums,undefined);
  assert.match(elements.packageBar.innerHTML,/Package incomplete/);
});

test('saved views share the legacy download and preserve local plots and price overrides', async ()=>{
  const calls=[];
  const read=async path=>{
    calls.push(path);
    if(path==='snowrecon_v2.json') return v2;
    if(path==='shards/manifest.json') throw Object.assign(new Error('legacy'),{status:404});
    return [{u:'ca',cf:'Canada',usd:100}];
  };
  const {resolveSaved,resolveWatchlist}=await build(reviews,read,[{u:'local',usd:40}],[],[],()=>{},r=>{r.usd=300;});
  const [saved,watched]=await Promise.all([
    resolveSaved([['ca',true],['local',true]]),resolveWatchlist([['ca',{}]])
  ]);
  assert.equal(saved.get('ca').usd,300);
  assert.equal(watched.get('ca').usd,300);
  assert.equal(saved.get('local').usd,40);
  assert.deepEqual(calls,['shards/manifest.json','snowrecon_v2.json','snowrecon_inholdings.json','listings.json']);
});

const swipe = new Function('localStorage', `
  const bookKey=k=>k, loadOverrides=()=>new Set(), canEditBook=()=>true, dealKey=u=>u;
  const isSwipeSkip=()=>false, archives={}, swipes={}, unarchOverrides=new Set(), bookScope='', roomPicks={};
  const saveArchives=()=>{}, saveUnarch=()=>{}, snowHist=[], snowIdx=0;
  let snowTab='japan';
  const snowHashes={'#snowrecon-west-us':'west-us'};
  ${section('  const SL_KEY =', '  function markPick(')}
  ${section('  const SNOW_TAB_KEY=', '  const CLEARABLE =')}
  ${section('  function saveSnowTab(', '  function isExtraSnowDeck(')}
  ${section('  function saveDecision()', '  function restoreDecision(')}
  ${section('  function queueSwipe(', '  function snowBack(')}
  return {shortlist,saveSnowTab,loadSnowTab,snowApplyKeep};
`);

async function shortlistView(api, shortlist) {
  const elements={};
  const document={getElementById:id=>elements[id]??={classList:{add(){}},querySelectorAll:()=>[]}};
  const views=buildViews(api.resolveSaved,api.loadComps,api.compsFor,[],document,{},{},shortlist);
  await views.openShortlistView();
  return elements.shortlistBody;
}

test('Keep in all western decks survives a reload and the last tab reopens without shard scans', async ()=>{
  const values=new Map(), storage={getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)};
  for(const reload of [false,true]){
    const ui=swipe(storage), api=await fixture();
    if(!reload){
      for(const deck of ['orid','ruby','west-us']){
        ui.saveSnowTab(deck);
        assert.ok(ui.snowApplyKeep(api.westRows.find(r=>r.deck===deck)));
      }
    }
    assert.equal(ui.loadSnowTab(),'west-us');
    assert.ok(api.westRows.find(r=>r.deck==='west-us').westGeometry.coordinates.length);
    const body=await shortlistView(api,ui.shortlist);
    assert.match(body.innerHTML,/3 picked/);
    assert.match(body.innerHTML,/ORID-001.*RUBY-001.*WEST-/);
    assert.doesNotMatch(body.innerHTML,/Unavailable/);
    assert.deepEqual(api.calls,[]);
  }
});

test('western saved rows respect manual listings, saved plots and ask overrides', async ()=>{
  const [a,b,c]=(await fixture()).westRows;
  const api=await fixture(undefined,{user:[{u:a.u,usd:10}],saved:[{u:b.u,usd:20}],xref:r=>{r.usd=30;}});
  const found=await api.resolveWatchlist([a,b,c].map(r=>[r.u,{}]));
  assert.deepEqual([a,b,c].map(r=>found.get(r.u)?.usd),[10,20,30]);
  assert.deepEqual(api.calls,[]);
});

test('a v2 outage prevents false delisting, permits regular lookups and retries on reopen', async ()=>{
  const {u}=(await fixture()).westRows.find(r=>r.deck==='ruby');
  const api=await fixture(undefined,{snow:new Error('offline')});
  assert.equal((await api.resolveSaved([['ca',{}]])).get('ca').usd,500);
  const body=await shortlistView(api,{[u]:{}});
  assert.match(body.textContent,/Could not verify/);
  await assert.rejects(api.resolveWatchlist([[u,{}]]));
  api.files['snowrecon_v2.json']=v2;
  assert.match((await shortlistView(api,{[u]:{}})).innerHTML,/1 picked/);
});

function plannerFixture(query='',storage,wide=false,data=[...v2.rows].reverse()){
  const values=new Map(v2.rows.map(v=>[v.snowrecon_id,v]));
  const location=new URL('https://land.test/?plot=ORID-043#snowrecon-or-id?'+query);
  return new Function('reviews','DATA','snowValues','location','localStorage','matchMedia','history','landRank','SnowReconMap',
    section('  function westEdge(', '  const snowFlag=')+
    section('  const compareMetrics=', '  function rowNotes(')+
    'const snowDirect=true,reviewDecks={handles:()=>false};'+section('  const snowFlag=value=>', '  const compareMetrics=')+
    section('  function snowBaseDeck(', '  function snowMark(')+
    section('  function snowWantedPlot(', '  function loadSnowTab(')+
    // These fixtures exercise the original survey and preview gates in isolation.
    `liveReturns=null; const snowHashes={'#snowrecon-or-id':'orid'}, snowTab='orid', escHtml=String, rowNotes=()=>'<p>Row notes</p>'; let snowIdx=0;
     return {snowBaseDeck,returnScalePanel,stationPanel,previewSwitch,location,floorRegions,floorPolicy,opportunityTable,SNOWRECON_FLOOR_POLICY,setFloorPreview,snowFloorCheck,snowFloorRefs,snowPermitChip,snowVerdict,SNOW_SECTIONS,snowSections,sectionOpen,saveSection,snowValues,snowFilterBar,snowLanduse,snowDeck,belowMcCallFloor,snowChecks,snowChecklist,snowMatches,snowFacts,snowRoutes,snowRoadLine,verifiedPlot,rankedOption,
       jump(id){ return snowJumpToPlot(id) && snowDeck(snowTab)[snowIdx]; }};`
  )(reviews,data,values,location,storage,()=>({matches:wide}),
    {replaceState:(_,title,url)=>{location.href=url.href;}},require('../docs/snowrecon_lands.js'),{landGeometry:()=>null});
}

test('Western parcels stay separate and show the local gate evidence', async ()=>{
  const {westRows}=await fixture();
  const api=plannerFixture('',undefined,false,westRows);
  const cards=require('../docs/snowrecon_inholdings.json').rows;
  for(const v of cards) api.snowValues.set(v.snowrecon_id,v);
  const rows=api.snowBaseDeck('west-us');
  assert.deepEqual(new Set(api.snowDeck('west-us').map(r=>r.snowrecon_id)),
    new Set(cards.filter(v=>v.calibration.tier!=='fail').map(v=>v.snowrecon_id)));
  assert.deepEqual(rows.map(r=>r.snowrecon_id),cards.map(v=>v.snowrecon_id));
  for(const row of rows){
    const facts=api.snowFacts(row);
    assert.equal(facts.osm_road_m,facts.road_m);
    assert.doesNotMatch(api.snowVerdict(row),/Western screen/);
    const snow=api.SNOW_SECTIONS.find(s=>s.key==='snow').render(row);
    assert.ok(snow.includes(facts.station) && snow.includes(facts.parcel));
    assert.match(snow,/Pilot estimates/);
    assert.ok(snow.includes(facts.calibration.tier+' · '));
    assert.doesNotMatch(snow,/Near miss|12 riders/);
    checkCalibratedCard(snow,facts);
    if(facts.calibration.tier==='discretion'){
      assert.equal(facts.passed,false);
      assert.equal(api.verifiedPlot(row),false);
      assert.doesNotMatch(api.snowVerdict(row),/\bpass\b|Blocked:/i);
      assert.match(api.snowVerdict(row),/included by discretion/);
    } else assert.ok(snow.includes('Floor '+facts.floor_verdict));
    assert.doesNotMatch(snow,/null m|undefined|V2/);
    assert.doesNotMatch(api.snowChecklist(facts),/Lasts to refill/);
  }
});

test('all western V2 cards use the published road start for the road gate',()=>{
  const api=plannerFixture('req=road');
  Object.assign(api.snowRoutes,require('../docs/snowrecon_routes.json'));
  for(const row of v2.rows){
    const road=api.snowRoutes[row.snowrecon_id].road;
    assert.ok(Number.isFinite(road.distance_m));
    assert.equal(api.snowMatches(api.snowFacts(row)),road.distance_m<=1000);
    assert.match(api.snowRoadLine(row),/route start/);
  }
});

test('route starts override old context for the verified preset',()=>{
  const api=plannerFixture('req=road');
  const row={snowrecon_id:'X',cf:'Japan',jp_bonus:{base_clear:true}};
  api.snowRoutes.X={cat:{feasible:true},floor_verdict:'pass',steep_sustained:false,
    return_15_25_m:150,road:{distance_m:340,road_class:'secondary',basis:'routes_osm'}};
  assert.match(api.snowRoadLine(row),/Road 340 m \(secondary, route start\)/);
  assert.ok(api.verifiedPlot(row));
  const existing={...row,osm_road_m:1001,osm_road_class:'track',road_basis:'context'};
  assert.equal(api.verifiedPlot(existing),true);
  assert.equal(api.snowMatches(api.snowFacts(existing)),true);
  assert.match(api.snowRoadLine(existing),/Road 340 m \(secondary, route start\)/);
});

test('planner preserves unknowns, excludes storm from filters and reads both vehicle results',()=>{
  const api=plannerFixture('req=storm');
  const lift=plannerFixture("req=lift");
  assert.equal(lift.snowMatches({tbar_ok:false,lift:true}),false);
  assert.ok(lift.snowMatches({tbar_ok:true,lift:false}));
  assert.ok(lift.snowMatches({tbar_ok:null,lift:true}));
  assert.equal(api.snowChecks({}).unknown,12);
  assert.equal(api.snowChecks({}).met,0);
  assert.equal(api.snowChecklist({}).match(/\? /g).length,12);
  assert.ok(api.snowMatches({}));
  for(const key of ['floor','steep','return','cat','sxs','road','lift','public','jp_base','jp_skithru','jp_view']){
    assert.equal(plannerFixture('req='+key).snowMatches({}),false);
    assert.equal(plannerFixture('allow='+key).snowMatches({}),true);
  }
  const row=v2.rows[0];
  api.snowRoutes[row.snowrecon_id]={cat:{feasible:true},tracked:{feasible:false}};
  const facts=api.snowFacts(row);
  assert.ok(plannerFixture('req=cat').snowMatches(facts));
  assert.equal(plannerFixture('allow=sxs').snowMatches(facts),false);
  const terrain=plannerFixture('req=steep,return,road');
  assert.ok(terrain.snowMatches({steep_sustained:false,return_15_25_m:150,osm_road_m:1000}));
  assert.equal(terrain.snowMatches({steep_sustained:false,return_15_25_m:149,osm_road_m:1000}),false);
  assert.equal(plannerFixture('req=public').snowMatches({cf:'USA',track:'private-only'}),false);
  assert.equal(plannerFixture('req=jp_view').snowMatches({cf:'USA',jp_view:true}),false);
});

test('OR/ID retains IDs, flags McCall bases and consistently applies land order', ()=>{
  const {snowDeck,belowMcCallFloor}=plannerFixture();
  const orid=v2.rows.filter(v=>v.deck==='orid');
  const low=orid.filter(v=>v.area==='McCall' && v.low<1700);
  assert.equal(low.length,21);
  const filtered=plannerFixture('req=floor');
  assert.deepEqual(filtered.snowDeck('orid'),[]); // absent station evidence
  for(const verdict of ['pass','fail','marginal',null]){
    const facts={floor_verdict:verdict};
    assert.equal(filtered.snowMatches(facts),verdict==='pass');
    assert.equal(plannerFixture('allow=floor').snowMatches(facts),verdict!=='fail');
  }
  assert.equal(filtered.jump('ORID-001').snowrecon_id,'ORID-001');
  const api=plannerFixture();
  for(const sort of ['score','met','planner','airline','view']){
    assert.deepEqual(plannerFixture('sort='+sort).snowDeck('orid'),snowDeck('orid'));
  }
  assert.deepEqual(new Set(snowDeck('orid')),new Set(orid));
  assert.deepEqual(new Set(snowDeck('ruby')),new Set(v2.rows.filter(v=>v.deck==='ruby')));
  assert.ok(low.every(v=>api.rankedOption(v).blocked));
  for(const base of [null,1700,1701]) assert.equal(belowMcCallFloor({...low[0],low:base}),false);
  assert.equal(belowMcCallFloor({...low[0],area:'Wallowas'}),false);
});

test('capacity compares model days with the mean storm interval and preserves unknowns',()=>{
  const values=new Map(), plot={snowrecon_id:'MT-O214'};
  const render=new Function('snowValues','const escHtml=String;'+section('  function snowMetrics(', '  function rowNotes(')+'return snowMetrics;')(values);
  const api=plannerFixture();
  for(const [v,symbol,label] of [
    [{storm:5,capacity_days:5},true,/5 days ✓ lasts to refill/],
    [{storm:9.83,capacity_days:3.11},false,/✗ tracked out 6.72 days before refill/],
    [{storm:4,capacity:null},null,/Terrain capacity —/],
    [{capacity:10,storm:3},null,/Terrain capacity 10 acres\/day/],
    [{capacity_days:5,refill:4},null,/Terrain capacity 5 days<\/div>/]
  ]){
    values.set(plot.snowrecon_id,v);
    const card=render(plot);
    assert.match(card,label);
    assert.equal(card.includes('snow-assumptions'),v.capacity!=null||v.capacity_days!=null);
    if(card.includes('snow-assumptions')){
      for(const text of ['12 riders','6 laps per rider per day','8 m track width','50% usable terrain']){
        assert.ok(card.includes(text),text);
      }
    }
    assert.equal(api.snowChecks(v).results.at(-1)[1],symbol);
  }
});

test('intermediate return above drop on MT-O214 omits the percentage', ()=>{
  const metrics=new Function('snowValues', 'const escHtml=String;'+section('  function snowMetrics(', '  function rowNotes(')+'return snowMetrics;');
  const values=new Map(Object.entries(v2.matches)), render=metrics(values);
  const plot={snowrecon_id:'MT-O214'};
  assert.ok(values.get(plot.snowrecon_id).return_m>values.get(plot.snowrecon_id).drop);
  assert.doesNotMatch(render(plot),/% of drop/);
  values.set(plot.snowrecon_id,{drop:200,return_m:100});
  assert.match(render(plot),/50% of drop/);
});

const {isPick, strongViewLand, filt} = new Function('ranked','REVIEWS','window','archives', `
  ${section('  const viewLabels', '  function topFeed')}
  return {isPick, strongViewLand, filt:(rows,state)=>{
    ${section('  function filt(rows)', '  // applyWeights() overwrites')}
    return filt(rows);
  }};
`)(true, {}, {}, {});

test('Top Picks need view evidence except for personal picks', ()=>{
  const top = {rank_tier:'top', coast_km:0.1};
  for(const fields of [{}, {v:'coastal'}, {view_score:39}, {name:'No ocean view'},
    {v:'no_view',view_score:70}]) assert.ok(!isPick({...top,...fields}));
  for(const fields of [{view_score:40}, {v:'sea_visible'}, {v:'mountain_view'}, {v:'waterfront'},
    {perks:['Panoramic ocean views']}, {view_verified:true}, {owner_pick:true}, {user_added:true}])
    assert.ok(isPick({...top,...fields}));
  assert.ok(!isPick({...top,deal:['restricted'],owner_pick:true}));
  assert.ok(!isPick({rank_tier:'standard',user_added:true}));
});

test('mountain geography alone does not establish a view', ()=>{
  const row = {rank_tier:'top', v:'mountain', ski_km:1};
  assert.ok(!isPick(row));
  assert.ok(!isPick({...row, view_score:4}));
  assert.ok(isPick({...row, view_score:40}));
  assert.ok(isPick({...row, view_verified:true}));
  assert.ok(isPick({...row, perks:['Mountain views']}));
});

test('raw land needs a strong or verified view', ()=>{
  assert.ok(strongViewLand({tp:'land',view_score:60}));
  assert.ok(strongViewLand({tp:'land',view_verified:true}));
  assert.ok(!strongViewLand({tp:'land',view_score:59,v:'waterfront'}));
  assert.ok(!strongViewLand({tp:'house',view_score:90}));
});

test('All listings and code, URL or name searches include no-view rows', ()=>{
  const rows=[{cf:'USA',v:'no_view',name:'Quiet lot',code:'US-ABC123',u:'example/Plot'}];
  const state={type:'all',countries:new Set(['USA']),maxU:10000};
  for(const query of ['', 'quiet', 'us-abc123', 'example/plot'])
    assert.deepEqual(filt(rows,{...state,query}),rows);
  assert.deepEqual(filt(rows,{...state,query:'unrelated'}),[]);
});

test('confirmed open views lead the land preset without changing ordinary score sorts', ()=>{
  const state={hunt:'view_land',sortKey:'view_score',sortAsc:false};
  const sort=new Function('state', section('  const viewLabels', '  function topFeed') +
    section('  function sortRows(rows)', '  function fmtUsd') + 'return sortRows;')(state);
  const open={v:'sea_view',view_verified:true}, low={...open,view_score:14};
  const high={view_score:98}, partial={v:'sea_visible',view_verified:true,view_score:61};
  const rows=[high,partial,open,low];
  assert.deepEqual(sort(rows),[low,open,high,partial]);
  state.hunt='best_view';
  assert.deepEqual(sort(rows),[high,partial,low,open]);
  assert.ok(!('view_score' in open));
});

test('confirmed open views precede higher market scores without bypassing exclusions', ()=>{
  const topFeed=new Function('ranked','REVIEWS',
    section('  const viewLabels','  prepareRanks();') +
    section('  function gemFeed(rows)','  const topButton=') + 'return topFeed;'
  )(true, {rejected:{thumb:'down'}});
  const high={rank_tier:'top',rank_score:95,cf:'USA',u:'high',view_score:80};
  const open={rank_tier:'top',rank_score:34,cf:'USA',u:'open',view_verified:true,v:'sea_view'};
  assert.deepEqual(topFeed([high,open,{...open,u:'rejected'},{...open,v:'no_view'},
    {...open,deal:['blocked']}]),[open,high]);
});

test('Honshu uses lift evidence and elevation without fabricating a score or clearance',()=>{
  const api=plannerFixture('req=lift');
  const row={deck:'honshu',cf:'Japan',snowrecon_id:'HON-001',lift:true,
    base_m:500,top_m:900,jp_base:'unverified'};
  const facts=api.snowFacts(row);
  assert.equal(facts.drop,400);
  assert.equal(facts.score,undefined);
  assert.ok(api.snowMatches(facts));
  assert.equal(plannerFixture('req=jp_base').snowMatches(facts),false);
  assert.equal(plannerFixture('allow=jp_base').snowMatches(facts),true);
});

test('local pricing is consistent across Top Picks, swipe notes, sorts and bid guidance', ()=>{
  const state={sortKey:'discount_pct',sortAsc:false};
  const api=new Function('ranked','REVIEWS','state',
    section('  const viewLabels','  prepareRanks();') +
    section('  function gemFeed(rows)','  const topButton=') +
    section('  function sortRows(rows)', '  function ratingClass') +
    section('  function compLabel(c)', '  function rowNotes') +
    section('  function fairValue(r)', '  // ---- offer-message') +
    'return {topFeed,sortRows,compNote,fairValue};'
  )(true, {}, state);
  const basic={rank_tier:'top',u:'other',cf:'Thailand',rank_score:90,v:'sea_view'};
  const comp={scope:'radius',radius_km:3,view_matched:true,confidence:'local',n:7,usd_m2:100,usd_rai:160000,fair_usd:160000,discount_pct:25,value:82,priority:true};
  const deal={...basic,rank_score:60,u:'deal',comp,m2:1600,usd:120000,days_on_market:160,drop_30d_pct:5};
  const staleShare={...deal,tenure_class:'company_share'};
  const unknown={...deal,tenure_class:'unknown'};
  const regional={...basic,tp:'apartment',tenure_class:'unknown',bench:{disc:90,conf:'low'}};
  for(const row of [staleShare,unknown,regional]){
    assert.equal(api.sortRows([row,deal])[0],deal);
    assert.equal(api.fairValue({...row,usd:120000,m2:1600}),null);
    assert.equal(api.compNote(row),'');
  }
  const premium={...basic,u:'premium',comp:{...comp,priority:false,discount_pct:-12,value:20}};
  assert.equal(api.topFeed([basic,premium,deal])[0],deal);
  // A flag outranks a stale priority bit in the Top Picks order.
  const stale={...deal,u:'stale',rank_score:99,bench:{flag:'verify area'}};
  assert.equal(api.topFeed([stale,basic,deal])[0],deal);
  for(const key of ['discount_pct','value']){
    state.sortKey=key;
    assert.deepEqual(api.sortRows([basic,premium,deal]),[deal,premium,basic]);
  }
  state.sortKey='discount_pct';
  const benched={...basic,cf:'Canada',u:'benched',bench:{lvl:'district',n:9,usd_m2:80,disc:40,conf:'medium',score:70}};
  assert.deepEqual(api.sortRows([basic,premium,deal,benched]).map(r=>r.u),['benched','deal','premium','other']);
  // Flagged asks never supply a discount, from the fallback or a priority comp, and show the warning.
  const fallback={...basic,u:'fallback',bench:{lvl:'region',n:40,usd_m2:300,disc:99.9,conf:'medium',flag:'verify price'}};
  const flaggedComp={...deal,u:'flagged',bench:{flag:'verify area'}};
  assert.deepEqual(api.sortRows([fallback,flaggedComp,benched,deal]).map(r=>r.u).slice(0,2),['benched','deal']);
  assert.match(api.compNote(fallback),/Verify price/);
  assert.match(api.compNote(flaggedComp,true),/Verify area/);
  assert.doesNotMatch(api.compNote(flaggedComp),/below local median/);
  assert.equal(api.compNote(basic),'');
  assert.match(api.compNote(deal),/25% below local median/);
  assert.match(api.compNote(deal),/5% in 30 days/);
  assert.match(api.compNote(premium),/12% above local median/);
  assert.match(api.compNote(deal,true),/7 asking prices · within 3 km · similar views/);
  const thin={...deal,comp_thin_n:4,comp:{...comp,confidence:'low',scope:'region',radius_km:null},bench:{disc:90}};
  const badPin={...deal,pin_flag:'at sea',view_score:99};
  const legacy={...deal,comp:{...comp,confidence:undefined,scope:'region',radius_km:null}};
  const verified={...thin,view_verified:true};
  const approx={...deal,loc_approx:true,view_verified:true};
  assert.deepEqual(api.topFeed([badPin,deal,verified]),[verified,deal]);
  assert.deepEqual(api.topFeed([approx]),[approx]);
  assert.deepEqual(api.topFeed([legacy]),[legacy]);
  for(const row of [thin,badPin,legacy,approx,{...benched,cf:'Thailand',m2:100,usd:2000}]){
    assert.equal(api.sortRows([row,deal])[0],deal);
    assert.doesNotMatch(api.compNote(row),/below local median/);
    assert.equal(api.fairValue(row),null);
  }
  assert.match(api.compNote(thin),/Low confidence · 4 comparable asks within 10 km/);
  const smallPool={...deal,tenure_class:'freehold',comp:{...comp,confidence:'low'}};
  assert.match(api.compNote(smallPool),/Low confidence · too few comparable asks for a discount/);
  assert.doesNotMatch(api.compNote(smallPool),/verify price|within 10 km/i);
  assert.match(api.compNote({...smallPool,comp:{...smallPool.comp,verify:true}}),/verify price and area/);
  assert.match(api.compNote({...smallPool,tenure_class:'leasehold'}),/verify tenure terms/);
  assert.match(api.compNote(badPin),/Verify map pin/);
  state.sortKey='view_score';
  assert.equal(api.sortRows([badPin,{view_score:1}])[0].view_score,1);
  assert.match(api.compNote(deal,true),/\/rai/);
  const fv=api.fairValue(deal);
  assert.equal(fv.fair,comp.fair_usd);
  assert.equal(fv.n,comp.n);
  assert.ok(fv.opening<deal.usd);
  assert.equal(api.fairValue({...deal,area_est:true}),null);
  assert.equal(api.fairValue({...deal,m2:undefined,upm:1.43}),null);
});

test('family swipe filter and card show supported deals and tolerate legacy rows', ()=>{
  const family=fs.readFileSync(path.join(__dirname,'../docs/family/index.html'),'utf8');
  const card={code:'1',cf:'Thailand',usd:120000,img:'x',perks:[],warn:[],view_verified:true,
    comp:{scope:'radius',radius_km:5,confidence:'local',n:7,discount_pct:25,value:82,priority:true,fair_usd:160000}};
  const old={...card,code:'2',comp:undefined};
  const flagged={...card,code:'3',bench:{flag:'verify price'}};
  const approx={...card,code:'4',approx:true};
  const soft={...card,code:'5',pin_flag:'at sea',view:99};
  const filters={};
  const {queue,cardHtml}=new Function('deck','$','fmt','esc',`
    const mine={},FOCUS=null;
    let country='Views at or below comps';
    ${family.slice(family.indexOf('  const counts={}; deck'),family.indexOf('  function showPhoto'))}
    return {queue,cardHtml};
  `)([old,card,flagged,approx,soft],()=>filters,String,String);
  // A flagged card with a stale priority bit is neither counted nor queued as a deal.
  assert.match(filters.innerHTML,/Views at or below comps · 1/);
  assert.deepEqual(queue(),[card]);
  assert.match(cardHtml(flagged),/Verify price/);
  assert.doesNotMatch(cardHtml(approx),/local median/);
  assert.match(cardHtml(soft),/Verify map pin/);
  assert.doesNotMatch(cardHtml(soft),/Verified view|local median|view 99/);
  assert.doesNotMatch(cardHtml(flagged),/local median/);
  assert.match(cardHtml(card),/25% below local median/);
  assert.match(cardHtml(card),/7 asks within 5 km/);
  assert.doesNotMatch(cardHtml(old),/local median/);
});

test('Japan land use gates the dedicated filter independently of verified gates',()=>{
  const required=plannerFixture('req=jp_landuse'), allow=plannerFixture('allow=jp_landuse');
  required.snowRoutes.X={cat:{feasible:true},floor_verdict:'pass',steep_sustained:false,
    return_15_25_m:150,road:{distance_m:340}};
  for(const [status,symbol] of [['blocked','✗'],['permit','?'],['unknown','?'],['notice','✓'],['none','✓']]){
    const row={snowrecon_id:'X',cf:'Japan',jp_bonus:{base_clear:true},jp_landuse:{
      status,parks:['支笏洞爺'],reserves:[],zones:{park_special:10},water_sources:[]}};
    const v=required.snowFacts(row);
    const html=required.snowChecklist(v)+required.snowLanduse(v);
    assert.ok(html.includes(symbol+' No park or water block'));
    assert.match(html,/Land use: Park 支笏洞爺/);
    assert.match(html,/MLIT 2015.*OpenStreetMap contributors.*Dec 2026.*not legal advice/);
    assert.equal(required.snowMatches(v),symbol==='✓');
    assert.equal(allow.snowMatches(v),symbol!=='✗');
    assert.ok(required.verifiedPlot(row));
  }
  const result=require('../data/snowrecon_landuse.json').plots['RB-002'];
  assert.match(required.snowLanduse({cf:'Japan',jp_landuse:result}),/m² water inside outline.*blocked ✗/);
});

test('verdict uses the six country gates, keeps unknowns and names the first blocker',()=>{
  const api=plannerFixture();
  const row={cf:'Japan',snowrecon_id:'X',jp_bonus:{base_clear:true},resort:'niseko',view_targets:['yotei']};
  const pass={floor_verdict:'pass',steep_sustained:false,return_15_25_m:150,cat:{feasible:true},osm_road_m:1000};
  const strip=r=>{
    const html=api.snowVerdict(r);
    assert.equal(html.match(/data-result=/g).length,6);
    return html.replace(/<[^>]+>/g,'');
  };
  assert.match(strip(row),/Forest ✓Floor \?Steep \?Return \?Cat \?Road \?.*Unverified/s);
  api.snowValues.set('X',{...pass,score:86});
  assert.match(strip(row),/Forest ✓Floor ✓Steep ✓Return ✓Cat ✓Road ✓.*6 gates verified.*Niseko · views Yōtei/s);
  assert.match(strip({...row,permit_profile:{permit_profile:'heavy'}}),/6 gates verified · permits heavy/);
  assert.match(strip({...row,jp_landuse:require('../data/snowrecon_landuse.json').plots['RB-002']}),/Blocked: OSM water/);
  api.snowValues.set('X',{...pass,floor_verdict:'fail',plot_mesh_cm:116,mesh_cm_star:142});
  assert.match(strip(row),/Floor ✗.*Floor: mesh 116 vs 142 cm/s);
  assert.match(strip({...row,jp_bonus:{base_clear:false},hoan_pct:23}),/Forest ✗.*Blocked: 保安林 23%/s);
  assert.match(strip({cf:'USA',snowrecon_id:'ORID-043'}),/PAD-US ✗.*Blocked: PAD-US WA\/IRA/s);
});

test('registry orders available sections, summarizes evidence and keeps each renderer reachable',()=>{
  const api=plannerFixture();
  const row={cf:'Japan',snowrecon_id:'X',rg:'Sample deck',hoan_pct:23,kokuyu_pct:0,
    jp_landuse:require('../data/snowrecon_landuse.json').plots['RB-002']};
  api.snowValues.set('X',{floor_verdict:'pass',capacity_days:2,osm_road_m:340,return_15_25_m:180});
  const render=r=>api.snowSections(r,[r]);
  api.SNOW_SECTIONS.reverse();
  const card=render(row);
  assert.deepEqual([...card.matchAll(/data-section="(\w+)"/g)].map(m=>m[1]),
    ['checklist','snow','terrain','access','lift','forest','notes']);
  for(const text of ['known ·','Floor ✓ · 2 days capacity','15–25° return 180 m','Road 340 m · Cat ?',
    'T-bar ?','Base ? · blocked','Sample deck']){
    assert.ok([...card.matchAll(/<summary>(.*?)<\/summary>/g)].some(m=>m[1].includes(text)),text);
  }
  for(const text of ['snow-checks','snowAdd','snowNext','snow-floor','Terrain capacity','snowTerrain',
    'Road 340 m','snowRoutes','snow-tbar','保安 23%','snow-landuse','47876.85 m²','Row notes']) assert.ok(card.includes(text),text);
  assert.doesNotMatch(card,/snowFilters|snow-public-land/);
  assert.match(api.snowFilterBar([row],row),/id="snowFilters"/);
  assert.doesNotMatch(render({cf:'Japan',snowrecon_id:'Y'}),/data-section="forest"/);
  const us=render({cf:'USA',snowrecon_id:'ORID-043'});
  assert.match(us,/snow-public-land.*PAD-US 4.0/);
  assert.doesNotMatch(us,/snow-landuse|snow-japan/);
});

test('section state survives redraws, defaults by width and respects temporary hash overrides',()=>{
  const data=new Map([['snowrecon_filters_v1','req=road']]);
  const storage={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)};
  const opened=api=>api.SNOW_SECTIONS.map(s=>s.key).filter(api.sectionOpen);
  const phone=plannerFixture('',storage);
  assert.deepEqual(opened(phone),[]);
  assert.deepEqual(opened(plannerFixture('',storage,true)),['checklist']);
  phone.saveSection('checklist',false);
  phone.saveSection('lift',true);
  assert.deepEqual(opened(plannerFixture('',storage,true)),['lift']);
  storage.setItem('snowrecon_filters_v1','req=road');
  const linked=plannerFixture('open=terrain,access&layers=lines',storage,true);
  assert.deepEqual(opened(linked),['terrain','access']);
  assert.equal(data.get('snowrecon_filters_v1'),'req=road');
  linked.saveSection('access',false);
  assert.deepEqual(opened(linked),['terrain']);
  assert.equal(linked.location.searchParams.get('plot'),'ORID-043');
  assert.match(linked.location.hash,/layers=lines&open=terrain$/);
  assert.deepEqual(opened(plannerFixture('open=',storage,true)),[]);
  assert.deepEqual(opened(plannerFixture('',storage)),['lift']);
  storage.setItem('snowrecon_sections_v1','{');
  assert.deepEqual(opened(plannerFixture('',storage)),[]);
  const denied=()=>{throw Error('storage disabled')};
  const offline=plannerFixture('',{getItem:denied,setItem:denied});
  offline.saveSection('snow',true);
  assert.deepEqual(opened(offline),['snow']);
});

test('Japan permit check and farmland filter treat boundary slivers consistently',()=>{
  const api=plannerFixture('req=no_farmland');
  for(const [level,pct,ha,expected] of [
    ['heavy',6,1.2,false],['standard',5,1.2,null],['standard',1,0,null],
    ['standard',0.006,1.2,null],['standard',0,1.2,null],['light',0.05,1,true],['light',0,0,true]
  ]){
    const row={cf:'Japan',permit_profile:{permit_profile:level,nouyouchi_pct:pct,farmland_ha:0,forestplan_ha:ha,rinchi_permit:ha>1}};
    const v=api.snowFacts(row);
    assert.equal(api.snowMatches(v),pct<=0.05);
    assert.equal(api.snowChecks(v).results.find(([label])=>label.startsWith('Permits'))[1],expected);
    const chip=api.snowPermitChip(row);
    const forest=api.SNOW_SECTIONS.find(s=>s.key==='forest');
    assert.ok(forest.available(row));
    assert.equal(forest.render(row),chip);
    assert.ok(forest.summary(row).endsWith(' · permits '+level));
    assert.equal(api.snowVerdict(row).includes('permits heavy'),level==='heavy');
    assert.equal(chip.includes('林地開発許可'),ha>1);
    assert.equal(chip.includes('農振除外'),pct>0.05);
    assert.equal(chip.includes('boundary sliver'),pct>0&&pct<=0.05);
    assert.match(chip,/5% heavy threshold is for screening only.*Not legal advice/);
  }
  assert.equal(api.snowMatches({cf:'Japan'}),false);
});

// Run the direct-link startup and close handlers, including the real country
// replacement in hydrate(). Stub the market controls that follow replacement.
const directLink = new AsyncFunction('readJSON', 'location', `
  const history={replaceState(state,title,url){location.href=url.href;}};
  let DATA, slim=null, fullRequest=null, snowMode=true, COUNTRY_COUNTS_ALL;
  const loadingEl={remove(){}}, document={body:{appendChild(){}}},
        triageBg={classList:{remove(){}}}, SnowReconMap={unmount(){}},
        userListings=[], savedPlots=[], westRows=[], HIDDEN=new Set();
  function render(){}
  ${section('  let MANIFEST;', '  const snowHashes =')}
  // This fixture exercises the root route. Region modules resolve relative to
  // docs/index.html in the browser, not to the test directory under Node.
  const snowHashes={'#snowrecon':null};
  ${section('  // A view is a subset', '  // A code or import link')}
  ${section('  try {\n    if(slim) DATA=', '  // ⭐ Top List')}
  ${section('  const manifestCounts=', '  const snowValues=')}
  ${section('  let honshuEdge,', '  // ---- cross-references:')}
  ${section('  async function hydrate()', '    DATA.forEach(applyXref);')}
  }
  ${section('  async function ensureFull(', '  // ---- controls wiring')}
  ${section('  function closeTriage()', '  function openSnowDeck(')}
  return {DATA, loadedCountries, async leave(){closeTriage(); await fullRequest; return DATA;}};
`);

for(const withView of [true,false]){
  test('direct #snowrecon '+(withView?'uses the view':'falls back to Japan and USA')+' then replaces rows on exit', async ()=>{
    const jp={cf:'Japan',u:'jp',rb:'src:snowrecon'}, us={cf:'USA',u:'us',rb:'src:snowrecon_us'};
    const files={'Japan.json':[jp,{cf:'Japan',u:'other'}],'USA.json':[us],'Canada.json':[{cf:'Canada',u:'ca'}]};
    const manifest=manifestFor(files);
    if(withView){
      manifest.views={snowrecon:{path:'view.json',rows:2,sha256:'digest'}};
      files['view.json']=[{...jp},{...us}];
    }
    const calls=[];
    const location=new URL('https://land.test/index.html?other=1&plot=abc#snowrecon?layers=route');
    const api=await directLink(async (path,hash)=>{
      if(path==='shards/manifest.json') return manifest;
      calls.push(path);
      if(path==='view.json') assert.equal(hash,'digest');
      return files[path];
    },location);
    assert.deepEqual(calls,withView?['view.json']:['Japan.json','USA.json']);
    assert.equal(api.loadedCountries.size,withView?0:2);
    if(withView) assert.deepEqual(api.DATA,[jp,us]);
    const rows=await api.leave();
    assert.equal(location.href,'https://land.test/index.html?other=1');
    assert.deepEqual(rows.map(r=>r.u),['jp','other','us','ca']);
    assert.equal(rows[0],jp);
    assert.deepEqual(calls.filter(p=>p!=='view.json'),['Japan.json','USA.json','Canada.json']);
  });
}

test('direct #snowrecon discards a view with the wrong digest and loads both countries', async ()=>{
  const files={
    'Japan.json':[{cf:'Japan',u:'jp'}],
    'USA.json':[{cf:'USA',u:'us'}],
    'Canada.json':[{cf:'Canada',u:'ca'}]
  };
  const manifest=manifestFor(files);
  manifest.views={snowrecon:{path:'view.json',rows:1,sha256:'0'.repeat(64)}};
  files['shards/manifest.json']=manifest;
  files['view.json']=[{cf:'Japan',u:'untrusted',rb:'src:snowrecon'}];
  const calls=[];
  const readJSON=new Function('fetch',
    section('  async function readJSON(', '  // ---- per-country shards')+'return readJSON;'
  )(async path=>{
    calls.push(path);
    return Response.json(files[path]);
  });
  const api=await directLink(readJSON,{hash:'#snowrecon'});
  assert.deepEqual(calls,['shards/manifest.json','view.json','Japan.json','USA.json']);
  assert.deepEqual(api.DATA.map(r=>r.u),['jp','us']);
});

test('regional lift references render inside Snow without changing planner gates',()=>{
  const api=plannerFixture();
  const row={cf:'Japan',snowrecon_id:'X'};
  const render=()=>api.SNOW_SECTIONS.find(s=>s.key==='snow').render(row);
  api.snowValues.set('X',{region:'Shiribeshi',floor_verdict:'pass'});
  const before=api.snowVerdict(row);
  assert.doesNotMatch(render(),/snow-floor-ref/);
  api.snowFloorRefs.regions={...require('../docs/snowrecon_floor_check.json').regions};
  assert.match(render(),/Regional check: Shiribeshi .*lowest passing base [0-9]+ m/);
  assert.equal(api.snowVerdict(row),before);
  row.cf='USA';
  api.snowValues.set('X',{region:'McCall',floor_verdict:'fail'});
  assert.match(render(),/⚠ Floor suspect: McCall .*mapped lift bases/);
  assert.equal(api.snowFacts(row).floor_verdict,'fail');
  api.snowValues.set('X',{region:'Wallowas'});
  assert.match(render(),/Wallowas .*reference only \(no floor\)/);
  api.snowFloorRefs.regions.Wallowas={count:0,radius_km:60};
  assert.match(render(),/No mapped operating ski area within 60 km/);
  assert.doesNotMatch(render(),/undefined|NaN|null/);
});

test('floor policy v1 and device-only v2 preview share the six gate checks',()=>{
  const policy=require('../scripts/snowrecon_policy.json');
  const saved=new Map();
  const storage={getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v)};
  const api=plannerFixture('',storage);
  assert.equal(api.SNOWRECON_FLOOR_POLICY,policy.SNOWRECON_FLOOR_POLICY);
  assert.equal(api.SNOWRECON_FLOOR_POLICY,'v1');
  saved.clear();
  const row={snowrecon_id:'X',cf:'Japan',jp_bonus:{base_clear:true}};
  const facts=Object.freeze({floor_verdict:'fail',floor_verdict_v2:'pass',steep_sustained:false,
    return_15_25_m:150,cat:{feasible:true},osm_road_m:1000});
  api.snowValues.set('X',facts);
  assert.equal(api.verifiedPlot(row),false);
  assert.match(api.snowFilterBar([],row),/Floor policy preview: v2/);
  const snow=api.SNOW_SECTIONS.find(s=>s.key==='snow');
  for(const render of [snow.render,snow.summary,api.snowVerdict])
    assert.match(render(row),/Floor v1 ✗ .*v2 ✓/);
  api.setFloorPreview(true);
  assert.equal(api.verifiedPlot(row),true);
  assert.match(api.snowVerdict(row),/6 gates verified/);
  assert.deepEqual([...saved],[['snowrecon_floor_preview_v2','1']]);
  assert.equal(plannerFixture('',storage).snowFloorCheck(facts),true);
  assert.equal(plannerFixture().snowFloorCheck(facts),false);
  assert.equal(api.snowFloorCheck({...facts,floor_verdict_v2:null}),null);
  api.setFloorPreview(false);
  assert.equal(api.verifiedPlot(row),false);
});

test('public land panel has no map, warns on stale checks and expires on Japan time',()=>{
  const panel=new Function('escHtml',section('  function salePanel(', '  let doyuStatus;')+'return salePanel;')(String);
  const snapshot=JSON.parse(fs.readFileSync(path.join(__dirname,'../docs/snowrecon_landsale.json'),'utf8'));
  assert.match(html, /'#snowrecon-landsale': 'landsale'/);
  assert.doesNotMatch(panel(snapshot), /snowMap|data-plot/);
  snapshot.leads=[{status:'auction',municipality:'釧路市',area_m2:69122,estimate_yen:18690000,
    opens:'2027-02-08',closes:'2027-02-16',notice:'https://www.koubai.nta.go.jp/'}];
  const end=Date.parse('2027-02-17T00:00:00+09:00');
  assert.match(panel(snapshot,end-1), /Official notice/);
  assert.doesNotMatch(panel(snapshot,end), /Official notice/);
  assert.match(panel(snapshot,Date.parse(snapshot.checked_at)+8*86400000), /Stale/);
});

test('regional floors drive verification and sale badges expose only municipality and area',()=>{
  const api=plannerFixture();
  assert.deepEqual(api.floorRegions,require('../scripts/snowrecon_policy.json').regions);
  api.floorRegions.Kamikawa='v2';
  const facts={floor_verdict:'fail',floor_verdict_v2:'pass'};
  assert.equal(api.snowFloorCheck({...facts,region:'Kamikawa'}),true);
  assert.equal(api.snowFloorCheck({...facts,region:'North44'}),false);
  const grid={counts:{A:{v1:1,v2:2,active:1}},covered:2,total:3};
  const sales={leads:[{location_basis:'municipality',municipality:'鶴居村',area_m2:178194.81,notice:'hidden'}]};
  assert.doesNotMatch(api.opportunityTable(grid,{}),/Public land lead/);
  const table=api.opportunityTable(grid,sales);
  assert.match(table,/鶴居村 · 17.82 ha/);
  assert.doesNotMatch(table,/hidden/);
});

test('graded and Kamikawa gates require independent policy decisions',()=>{
  const api=plannerFixture('');
  const batch={terrain_basis:'dem1a',coverage_ratio:1,relief_1a:160,graded_1a:160,steep_msr:{median:10},sustained_1a:false,
    floor_verdict:'pending',steep_sustained:false,return_mode:'graded',
    return_15_25_m:100,return_graded_m:160,cat:{feasible:true}};
  const row={deck:'hokkaido-batch',cf:'Japan',jp_bonus:{base_clear:true},osm_road_m:10,batch};
  assert.equal(api.verifiedPlot(row),false);
  batch.return_graded=true;
  assert.equal(api.verifiedPlot(row),false);
  batch.floor_verdict='pass';
  assert.equal(api.verifiedPlot(row),true);
  batch.terrain_basis='dem5a (no lidar)';
  assert.equal(api.verifiedPlot(row),false);
  batch.terrain_basis='dem1a';
  batch.return_graded=false;
  assert.equal(api.verifiedPlot(row),false);
});

test('base and ski-through verification depends on the BST policy and full LiDAR',()=>{
  const api=plannerFixture('');
  const batch={lane:'base+skithrough',terrain_basis:'dem1a',coverage_ratio:1,relief_1a:180,
    return_1a:120,return_msr:{median:160,p25:135},steep_msr:{median:15},sustained_1a:false,floor_verdict:'pass',cat:{feasible:true},tbar_ok:true};
  const row={deck:'hokkaido-batch',handoff_lane:'bst',cf:'Japan',jp_bonus:{base_clear:true},osm_road_m:10,batch};
  assert.equal(api.verifiedPlot(row),false);
  batch.bst_ready=true;
  assert.equal(api.verifiedPlot(row),true);
  batch.return_msr.p25=134;
  assert.equal(api.verifiedPlot(row),false);
  batch.return_msr.p25=135;
  batch.coverage_ratio=0.99;
  assert.equal(api.verifiedPlot(row),false);
});

test('batch policy preview persists by device, reorders the deck and preserves live floors',()=>{
  const values=new Map();
  const storage={getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)};
  const manifest=require('../docs/shards/manifest.json');
  const cards=require('../docs/'+manifest.views.snowrecon.path).filter(r=>r.handoff_lane==='returns');
  const row=cards.find(r=>r.snowrecon_id==='HB-029');
  const original=JSON.stringify(cards);
  const api=plannerFixture('',storage,false,[...cards].reverse());
  values.clear(); // Fixture setup persists the initial filter query.
  assert.ok(api.rankedOption(row).blocked);
  api.previewSwitch('Kamikawa',true);
  assert.equal(api.verifiedPlot(row),false);
  api.previewSwitch('return_graded',true);
  assert.equal(cards.filter(api.verifiedPlot).length,4);
  assert.match(api.snowVerdict(row),/Preview · 6 gates verified/);
  assert.match(api.snowVerdict(row),/Floor v1 ✗ · v2 ✓/);
  assert.deepEqual([...values.keys()],['snowrecon_policy_preview_v1']);
  assert.ok(plannerFixture('',storage).verifiedPlot(row));
  assert.equal(plannerFixture('').verifiedPlot(row),false);
  api.previewSwitch('Kamikawa',false);
  assert.equal(cards.filter(api.verifiedPlot).length,3);
  assert.equal(api.verifiedPlot(row),false);
  assert.equal(JSON.stringify(cards),original);
});


test('opportunity table distinguishes resumed screens from remaining limits',()=>{
  const grid=require('../docs/snowrecon_opportunity.json');
  const table=plannerFixture().opportunityTable(grid,{});
  assert.match(table,/<th>Resumed<\/th><th>Limit left<\/th>/);
  assert.match(table,/美瑛町<\/th>[^]*?<td>220<\/td><td>0<\/td><\/tr>/);
});

test('road recheck labels trials and keeps graded and owned access off by default',()=>{
  const api=plannerFixture();
  const report=require('../docs/snowrecon_restation.json');
  const panel=()=>api.stationPanel(report);
  assert.match(panel(),/Closest rejected bottom/);
  assert.doesNotMatch(panel(),/Graded preview|0 qualify/);
  api.previewSwitch('owned_access',true);
  assert.match(panel(),/0 qualify/);
  api.previewSwitch('return_graded',true);
  assert.match(panel(),/Graded preview/);
});

test('return calibration is evidence only and graded preview names remaining gates',()=>{
  const report=require('../docs/snowrecon_return_scale.json');
  const api=plannerFixture();
  const panel=()=>api.returnScalePanel(report);
  assert.equal(api.returnScalePanel(null),'');
  assert.match(panel(),/3 of 48 runs passed/);
  assert.match(panel(),/小樽市 · 3 searches capped after 81 whole-lot trials/);
  assert.equal(panel().split('evidence/run82/').length-1,10);
  assert.doesNotMatch(panel(),/data-policy="(segment30|return_metric)"|Held at T-bar/);
  api.previewSwitch('return_graded',true);
  assert.match(panel(),/Held at T-bar/);
  for(const key of ['allow_skithrough','accept_a13_outside']){
    api.previewSwitch(key,true);
    assert.ok(panel().includes('data-policy="'+key+'" checked'));
  }
  assert.match(panel(),/0 additional plots/);
});

function checkCalibratedCard(snow,v){
  const c=v.calibration, days=c.gates.capacity.value;
  assert.ok(snow.includes('4 riders above floor · capacity '+(days==null?'unverified':days.toFixed(2)+' days')));
  assert.doesNotMatch(snow,/station floor|undefined|null m|12 riders|\d+\.\d{4,} m/);
  if(c.floor_m==null){
    assert.match(snow,/Floor unverified/);
    assert.doesNotMatch(snow,/Floor ✗|Floor fail|margin/);
  } else {
    assert.ok(snow.includes(c.floor_m.toFixed(1)+' ±'));
    assert.match(snow,/\d+\.\d{2} m vertical above floor · margin [+-]?\d+\.\d{2} m vs /);
  }
  if(c.tier==='discretion'){
    assert.ok(snow.includes('Return 149.36 m — 0.64 m under 150 m, included by discretion'));
    assert.ok(snow.includes('252.21 m relief'));
    assert.ok(snow.includes('150.21 m vertical above floor · margin +0.21 m'));
    assert.doesNotMatch(snow,/\bpass\b/i);
  }
}

test('Bitterroot planner rows stay separate from Montana and reload by stable parcel IDs', async ()=>{
  const snapshot=JSON.parse(fs.readFileSync(path.join(__dirname,'../docs/bitterroot/index.json')));
  const loader=new AsyncFunction('reviews','readJSON','DATA','slim',
    section('  const snowValues=', '  function mergeListings(')+
    section('  function isExtraSnowDeck(', '  function snowMark(')+
    'await Promise.all([loadBitterroot(),loadBitterroot()]);return {snowBaseDeck,snowValues};');
  const {snowBaseDeck,snowValues}=await loader(reviews,async p=>p==='bitterroot/index.json'?snapshot:v2,[],null);
  const deck=snowBaseDeck('bitterroot');
  assert.equal(deck.length,snapshot.rows.length);
  assert.equal(snowBaseDeck('montana').length,0);
  const row=deck[0];
  assert.equal(row.snowrecon_id,'BR-'+snapshot.rows[0].ids.join('-'));

  const planner=plannerFixture('',undefined,false,deck);
  const snowSection=planner.SNOW_SECTIONS.find(s=>s.key==='snow');
  for(const plot of deck){
    const v=snowValues.get(plot.snowrecon_id);
    assert.ok(v.land_status);
    assert.equal(v.land_status,plot.land_status);
    assert.equal(v.tier??v.calibration.tier,plot.tier);
    planner.snowValues.set(plot.snowrecon_id,v);
    const verdict=v.gates.floor==null?'unverified':v.gates.floor?'pass':'fail';
    assert.equal(v.floor_verdict,verdict);
    if(v.calibration.tier==='discretion') assert.match(snowSection.summary(plot),/included by discretion/);
    else if(v.calibration.shortfall) assert.match(snowSection.summary(plot),/under 150 m · unverified/);
    else assert.ok(snowSection.summary(plot).startsWith('Floor '+verdict+' · 4 riders'));
    checkCalibratedCard(snowSection.render(plot),v);
  }
  const sections=planner.snowSections(row,deck);
  for(const text of ['USGS 3DEP','USFS adjacent','TIGER','SNOTEL','4 riders above floor','T-bar corridor'])
    assert.ok(sections.includes(text),text);
  assert.equal(planner.verifiedPlot(row),false);
  const api=await fixture();
  api.files['bitterroot/index.json']=snapshot;
  const saved=await api.resolveSaved([[row.u,{cf:'USA'}]]);
  assert.equal(saved.get(row.u).snowrecon_id,row.snowrecon_id);
});


test('US shortfall text truncates measurements and distinguishes missing evidence',()=>{
  const note=new Function(section('  const usCentimetres=', '  function usFloorStatus(')+'return usDiscretion')();
  const render=(gate,value,tier)=>note({calibration:{tier,shortfall:{gate,value,threshold:150}}});
  assert.equal(render('intermediate',149.996,'discretion'),'Return 149.99 m — 0.01 m under 150 m, included by discretion');
  assert.equal(render('intermediate',147,'unverified'),'Return 147.00 m — 3.00 m under 150 m · unverified');
  assert.equal(render('vertical',145,'unverified'),'Relief 145.00 m — 5.00 m under 150 m · unverified');
  assert.equal(render('floor',146.95,'discretion'),'Vertical above floor 146.95 m — 3.05 m under 150 m, included by discretion');
});
