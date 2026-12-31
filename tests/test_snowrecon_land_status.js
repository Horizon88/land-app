const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const docs = path.resolve(__dirname, '../docs');
const readJSON = async file => JSON.parse(fs.readFileSync(path.join(docs, file)));
const html = fs.readFileSync(path.join(docs, 'index.html'), 'utf8');
const section = (start, end) => html.slice(html.indexOf(start), html.indexOf(end, html.indexOf(start)));
const resort = 'operating resort or private club land';
const clear = 'no resort or club evidence';
const unchecked = 'owner not checked';
const lots = ['25033610101010000','25033611101010000','25033614101010000'];
const block = 'MB-' + lots.join('-');

test('Rule 10 screens the live US loaders, including rejected examples and variants', async t => {
  const reviews = await import('../docs/snowrecon_decks.js');
  const {default:cards} = await import('../docs/snowrecon_us/land-screen.js');
  const listing = new Function('reviews', section('  function westernListing(', '  let bitterrootRequest;') +
    'return westernListing;')(reviews);
  const registry = reviews.register(()=>[],()=>[],{readJSON,westernListing:listing});
  // The Sweet Grass module loads its companion file relative to import.meta.url.
  t.mock.method(globalThis, 'fetch', async url => ({ok:true,json:()=>JSON.parse(fs.readFileSync(url))}));
  const decks = new Map();
  for (const tab of Object.keys(reviews.regions)) {
    if (reviews.country(tab)!=='USA') continue;
    await registry.ensure(tab);
    decks.set(tab, registry.plots(tab));
  }
  const western = section('  async function loadInholdings()', '  let honshuEdge,');
  const files = [...western.matchAll(/'([^']+\.json)'/g)].map(m=>m[1]);
  const west = [];
  for (const file of new Set(files)) {
    for (const row of (await readJSON(file)).rows || []) west.push(listing(row));
  }
  decks.set('west-us', west);
  const shadow = [];
  for (const state of ['mt','id','wa','or','nv']) {
    for (const row of (await readJSON('snowrecon_us/r2-shadow/'+state+'.json')).rows)
      if (row.shadow_only && !row.superseded_by_r0) shadow.push(listing({...row,deck:'west-us'}));
  }
  decks.set('r2-shadow', shadow);
  const card = (tab,id) => {
    const row = decks.get(tab).find(r=>r.snowrecon_id===id);
    assert.ok(row,tab+' '+id);
    return row;
  };
  for (const [tab,entries] of Object.entries(cards)) {
    assert.equal(new Set(entries.map(([id])=>id)).size,entries.length);
    for (const [id,status,built] of entries) {
      assert.match(id,/^[A-Za-z0-9_.-]+$/);
      assert.ok([resort,unchecked,clear].includes(status));
      assert.equal(typeof built,'boolean');
      if (decks.has(tab)) {
        assert.equal(card(tab,id).land_status,status,id);
        assert.equal(card(tab,id).built_on,built,id);
      }
    }
  }
  for (const [tab,rows] of decks) {
    for (const row of rows) {
      const id = row.snowrecon_id;
      assert.ok([resort,unchecked,clear].includes(row.land_status),tab+' '+id);
      if (lots.some(lot=>id.includes(lot)||row.review?.parcel?.includes(lot)))
        assert.equal(row.land_status,resort,id);
      if (row.land_status!==resort) continue;
      assert.equal(row.tier,'Not a lead',id);
      if (row.review) {
        assert.equal(row.review.tier,'Not a lead',id);
        assert.doesNotMatch(reviews.summary(row).slice(0,2).join(' '),/\bpass\b/i,id);
      }
    }
    // The final sort now operates on options, then their fixed leaders.
    const {lands,option}=await import('../docs/snowrecon_lands.js');
    const options=rows.slice().reverse().map(r=>option(r,r.review||r));
    const groups=lands(options);
    assert.equal(groups.flat().length,rows.length);
    for(const ordered of [groups.map(g=>g[0]),...groups]){
      const first=ordered.findIndex(o=>o.r.land_status===resort);
      if(first>=0) assert.ok(ordered.slice(first).every(o=>o.r.land_status===resort&&o.blocked),tab);
    }
  }
  for (const lot of lots) {
    assert.equal(card('owner-blocks',block).review.parcel_land_status[lot],resort);
    assert.equal(listing({deck:'west-us',parcel:lot,tier:'pass'}).tier,'Not a lead');
  }
  const pair=card('owner-windows','MB-25033613101010000-25033624101010000');
  assert.deepEqual(pair.review.parcel_land_status,{'25033613101010000':resort,'25033624101010000':resort});
  for (const tab of ['owner-windows','clearwater'])
    assert.equal(card(tab,'CW-MT-'+lots[0]).land_status,resort);
  for (const id of ['MT-4794AFC2C63919B1','MT-510D28D0A6A517B8'])
    assert.equal(card('owner-blocks',id).land_status,clear);
  for (const [tab,id,status] of [
    ['clearwater','CW-ID-RP37N05E070002',clear],
    ['utah','UT-WEBER-230440009--230440010',resort],
    ['utah','UT-WEBER-230120211--231280034',unchecked],
    ['utah','UT-SUMMIT-PP-61--PP-65-A',unchecked],
    ['east-or','EOR-41063-203143-3502-203159-4200',unchecked],
    ['west-us','ASM-MT-C1050A5483FD68D8',clear],
    ['west-us','GAP-ID-RPM5N11E110510',unchecked],
    ['fs-edge','FSE-258-ID-9CF6089ED5318D13',clear],
    ['fs-edge','FSE-309-WA-180C68A6D254C193',unchecked],
    ['fs-edge','FSE-34-MT-F4D8C790F82CD27D',clear],
    ['mt-assemblies-2','ASM-MT-97B98B3352248529',clear],
    ['mt-assemblies-2','ASM-MT-FBEBD005C8AD379A',resort],
    ['west-us','WEST-WY-3219-062-00-021',unchecked],
    ['west-us','WEST-WY-3119-172-00-687',clear],
  ]) assert.equal(card(tab,id).land_status,status,id);
});

test('US research map pass filter uses screened tiers across all published decks', async () => {
  const {default:cards} = await import('../docs/snowrecon_us/land-screen.js');
  for (const [id,tab,,,lon,,,,,tier,,,,status] of (await readJSON('research/index.json')).plots) {
    if (lon>=0) continue;
    assert.ok([resort,unchecked,clear].includes(status),tab+' '+id);
    const source=cards[tab]?.find(([key])=>key===id);
    assert.equal(status,source?.[1]??unchecked,id);
    if (status===unchecked) assert.notEqual(tier,'pass',id);
    if (status===resort) assert.equal(tier,'Not a lead',id);
  }
});

test('stories never reuse a terrain pass for club land or unchecked owners', async () => {
  const {storyBlock} = await import('../docs/snowrecon_story.js');
  const {default:cards} = await import('../docs/snowrecon_us/land-screen.js');
  const stories = storyBlock(await readJSON('snowrecon_story.json'), String);
  const counts = {};
  for (const [tab,entries] of Object.entries(cards)) {
    for (const [id,status] of entries) {
      counts[status]=(counts[status]||0)+1;
      if (status===clear) continue;
      const story=stories.render(id,tab,'',status);
      if (status===unchecked) {
        assert.match(story,/Owner not checked/,id);
        assert.doesNotMatch(story,/Not a lead:/,id);
      } else {
        assert.match(story,/Not a lead: this is already private ski-club or resort land/,id);
      }
      assert.doesNotMatch(story,/passed the terrain screen|Review category: pass|6 gates verified/i,id);
    }
  }
  assert.deepEqual(counts,{[unchecked]:763,[clear]:2396,[resort]:283});
});

test('unchecked ownership retains failed terrain in stored values, cards, story and map', async () => {
  const reviews = await import('../docs/snowrecon_decks.js');
  const {register} = await import('../docs/nevada/deck.js');
  const westernListing = new Function('reviews',section('  function westernListing(', '  let bitterrootRequest;') +
    'return westernListing;')(reviews);
  const westRows=[], snowValues=new Map();
  const [load,,,evidence] = register(async()=>{},()=>westRows,()=>[],()=>'',()=>'',()=>
    ({readJSON,westernListing,westRows,snowValues}));
  await load();
  for (const row of westRows) {
    const v=snowValues.get(row.snowrecon_id);
    assert.equal(v.land_status,unchecked);
    assert.equal(row.nevada,v);
    assert.notEqual(v.tier,'pass');
    assert.notEqual(v.calibration.tier,'pass');
    assert.notEqual(v.passed,true);
  }
  const id='NV-ELKO-7410003';
  const row=westRows.find(r=>r.snowrecon_id===id);
  assert.equal(row.tier,'fail');
  assert.match(evidence(row),/FAIL · Owner not checked/);
  const {storyBlock}=await import('../docs/snowrecon_story.js');
  const data=await readJSON('snowrecon_story.json');
  const blocker='Blocked: Return ≥150 m · Owner not checked';
  assert.equal(data.plots[id].metric.blocker,blocker);
  assert.ok(storyBlock(data,String).render(id,'nevada','',unchecked).includes(blocker));
  const map=(await readJSON('research/index.json')).plots.find(r=>r[0]===id);
  assert.equal(reviews.landLabel(map[13],map[9]),'fail · Owner not checked');
  assert.equal(reviews.landLabel(unchecked,'6 gates verified'),'Owner not checked');
  assert.equal(reviews.landLabel(unchecked,'pass'),'Owner not checked');
});

test('resort notice has at least 7:1 contrast', async () => {
  const {landNotice} = await import('../docs/snowrecon_us/land-status.js');
  const notice=landNotice(resort);
  const luminance=hex=>{
    const [r,g,b]=hex.match(/../g).map(x=>parseInt(x,16)/255)
      .map(c=>c<=0.04045 ? c/12.92 : ((c+0.055)/1.055)**2.4);
    return 0.2126*r+0.7152*g+0.0722*b;
  };
  const fg=luminance(notice.match(/color:#([a-f0-9]{6})/i)[1]);
  const bg=luminance(notice.match(/background:#([a-f0-9]{6})/i)[1]);
  const ratio=(bg+0.05)/(fg+0.05);
  assert.ok(ratio>=7,ratio.toFixed(2));
});
