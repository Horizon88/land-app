const {waitForWhiteParcelRings} = require('./parcel_outlines.cjs');
// Run from the repo root with Playwright installed. No live services or tile requests.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs'), origin='https://land.test/';
const html=fs.readFileSync(path.join(root,'index.html'),'utf8');
const hashes=[...html.matchAll(/'(\#snowrecon[\w-]*)':/g)].map(m=>m[1]);
const rejected=['orwa-assemblies-3','nvca-assemblies','mtidwy-recovery','pnw-recovery','bigbelt-seam','wy-ranch','colorado'];
const empty=['sierra-west','nv-sweep','or-gaps','rankoshi-resume','furano-roads','ashibetsu','elsewhere','bst','verify-doyu','hokkaido-screen','central-cascades'];
async function check(browser,viewport,honshuOnly=false,landsOnly=false){
  const page=await browser.newPage();
  await page.setViewportSize(viewport);
  const errors=[], requests=[];
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text;}}});
  });
  page.on('pageerror',e=>errors.push(e.message));
  page.setDefaultTimeout(30000);
  await page.route('**/*',r=>{
    const u=new URL(r.request().url()), file=path.resolve(root,'.'+u.pathname);
    if(!u.href.startsWith(origin)||r.request().resourceType()==='image') return r.abort();
    requests.push(u.pathname);
    if(u.pathname==='/data/snowrecon_us_r2_route_detail.json')
      return r.fulfill({path:path.resolve('data/snowrecon_us_r2_route_detail.json')});
    if(file.startsWith(root+path.sep)&&fs.existsSync(file)) return r.fulfill({path:file});
    errors.push('Missing local file '+u.pathname);
    return r.fulfill({status:404});
  });
  const card=page.locator('#triageBg.snow.show');
  const progress=card.locator('.snow-progress');
  async function open(url){
    await page.goto(origin+url,{waitUntil:'domcontentloaded'});
    await card.locator('#snowRegionTab').waitFor();
    assert.deepEqual(errors,[],url);
  }
  async function controls(){
    for(const [id,label] of [['triKeep','Keep'],['triSkip','Pass'],['snowPinBtn','Add pin'],['snowBack','Back']]){
      const button=card.locator('#'+id);
      assert.ok(await button.isVisible(),page.url()+' missing '+label);
      assert.equal(await button.innerText(),label);
      if(id!=='snowBack') assert.ok(await button.isEnabled());
    }
    await card.locator('#snowMap.leaflet-container').waitFor();
    assert.ok(await card.locator('#triageCard').evaluate(el=>el.scrollWidth<=el.clientWidth),page.url());
  }
  try {
    if(honshuOnly){
      const rows=new Map(Object.entries(require('../docs/snowrecon_honshu_order.json').cards));
      await open('index.html#snowrecon-honshu');
      assert.match(await progress.innerText(),/1 of 37 .*HON-EDGE-01/);
      while(rows.size){
        const id=(await progress.innerText()).split(' · ').at(-1),row=rows.get(id);
        assert.ok(rows.delete(id),id);
        assert.ok((await progress.innerText()).includes(id),id);
        const fail=card.locator('.snow-body > .snow-story > .honshu-fail:first-child');
        assert.equal(await fail.count(),Number(row.class===3),id);
        if(id==='HON-010') assert.equal(await fail.innerText(),'Fails: 42% national forest, 55% protection forest; inside operating Shinshu-Matsumoto Nomugitoge Ski Resort (野麦峠スキー場)');
        const survey=await card.locator('.search-only').count();
        assert.equal(await card.locator('.land-score').count(),1-survey);
        if(survey) assert.match(await card.locator('.search-only').innerText(),/lot boundaries unknown/);
        assert.ok(await card.locator('.snow-access').count(),id);
        const sizes=await card.locator('.honshu-reason').evaluateAll(els=>els.map(el=>[el.scrollWidth-el.clientWidth,el.clientHeight/parseFloat(getComputedStyle(el).lineHeight)]));
        assert.ok(sizes.every(([overflow,lines])=>overflow<=0&&lines<=2.05),id+' '+JSON.stringify(sizes));
        await card.locator(id==='HON-010'?'#triKeep':'#triSkip').click();
      }
      for(const [id,mark] of [['HON-010','Kept'],['HON-EDGE-01','Passed']]){
        await open('index.html?plot='+id+'#snowrecon-honshu');
        const text=await progress.innerText();
        assert.ok(text.includes(id)&&text.includes(mark),text);
      }
      console.log('390 px Honshu · 37 cards, reasons, access and saved links OK');
      return;
    }
    await open('index.html#snowrecon');
    assert.ok(!requests.some(p=>p.includes('pnw-sweep')||p.includes('candidate_book')));
    if(landsOnly){
      for(const [id,right,wrong] of [
        ['IDS-43N07E020200','id-sweep','west-us'],['IDS-43N07E100200','id-sweep','west-us'],
        ['MT-O101','us','montana']
      ]){
        for(const suffix of ['#snowrecon-'+wrong,'','#snowrecon-'+right]){
          await open('index.html?plot='+id+suffix);
          assert.ok((await progress.innerText()).includes(id),page.url());
          assert.equal(new URL(page.url()).hash.split('?')[0],'#snowrecon-'+right);
        }
      }
      await page.goto(origin+'index.html?plot=NO-SUCH-PLOT',{waitUntil:'domcontentloaded'});
      await card.locator('[role=alert]').waitFor();
      assert.match(await card.innerText(),/NO-SUCH-PLOT was not found/);
      await open('index.html#snowrecon-japan');
      assert.match(await progress.innerText(),/1 of 60 · B3-01/);
      assert.match(await card.locator('.land-panel').innerText(),/vertical 195.2 m · return 175.59 m · road 118 m/);
      assert.match(await card.locator('.snow-story').innerText(),/CR-B 175.59 m/);
      await open('index.html?plot=B3-06#snowrecon-japan');
      assert.match(await card.locator('.land-panel').innerText(),/vertical 56.9 m · return unknown · road 0 m/);
      await open('index.html#snowrecon-clear');
      assert.match(await card.locator('.land-list-notice').innerText(),/all blocked/);
      assert.doesNotMatch(await card.locator('.land-score summary').innerText(),/Land #/);
      for(const [id,hash,height,back,run,days,status] of [
        ['NW-MT-56439508101010000','west-us',550.37,'≥120.16 m',15,3.28,/return superseded by CR-B/],
        ['NW-ID-RP57N03W030001A','west-us',467.8,'≥259.99 m',58.15,5.24,/Passed lidar check/],
        ['IDS-43N07E020200','id-sweep',579.65,'≥138.45 m',69,4.15,/return superseded by CR-B/],
        ['IDS-43N07E100200','id-sweep',500.98,'≥116.57 m',101.82,4.15,/101\.8 m · 1\.8 m over/],
        ['MT-O101','us',null,'unknown',41,7.71,/No lidar check/]
      ]){
        await open('index.html?plot='+id+'#snowrecon-'+hash);
        const panel=card.locator('.land-panel');
        const visible=await panel.innerText();
        assert.ok(visible.includes('return '+back),visible);
        assert.ok(visible.includes(height==null?'V2 routed drop 246.1 m':'vertical '+height+' m'),visible);
        assert.match(await panel.locator('.land-lidar').innerText(),status);
        assert.equal(await panel.locator('.land-block').count(),id==='IDS-43N07E100200'?1:0);
        await panel.locator('.land-score summary').click();
        const breakdown=await panel.locator('.land-score').innerText();
        assert.ok(breakdown.includes(' · '+run+' m · '),breakdown);
        assert.ok(breakdown.includes(' · '+days+' days · '),breakdown);
        if(height!==null) assert.ok(breakdown.includes(days+' days · lidar measurement'));
      }
      const liked='MT-4794AFC2C63919B1';
      await open('index.html?plot='+liked+'#snowrecon-owner-blocks');
      const picker=card.locator('#landPick');
      await controls();
      assert.match(await progress.innerText(),/1 of 52 · MT-4794AFC2C63919B1/);
      const choose=async id=>{
        await picker.locator('summary').click();
        const buttons=picker.locator('button');
        const target=id?buttons.filter({hasText:id}):buttons.first();
        assert.ok((await target.boundingBox()).height>=44);
        assert.ok(await target.evaluate(el=>el.scrollWidth<=el.clientWidth));
        await target.click();
      };
      const selected=picker.locator('[aria-pressed=true]');
      assert.ok((await selected.textContent()).includes(liked));
      assert.match(await selected.textContent(),/401117.*\+.*401117.*ha.*57.2/s);
      assert.match(await card.locator('#landLot').textContent(),/401117/);
      assert.equal(await card.locator('.land-block').count(),0);
      assert.match(await card.locator('.land-review').innerText(),/Steep terrain review/);
      assert.match(await card.locator('.land-score summary').innerText(),/This option 57.2.*best option on this land/);
      assert.match(await card.locator('#landLot option').nth(1).innerText(),/40111705101010000/);
      await card.locator('.land-score summary').click();
      assert.equal(await card.locator('.land-score > div').count(),15);
      assert.ok(await card.locator('.land-alternative').count());
      await card.locator('#landLot').selectOption('1');
      await card.locator('.land-focus').first().waitFor({state:'attached'});
      await card.locator('#landLot').selectOption('');
      assert.equal(await card.locator('.land-focus').count(),0);
      const firstMap=await card.locator('.map-outline').first().getAttribute('d');
      await card.locator('#snowNotes').fill('Proposed assembly');
      await choose();
      assert.match(await card.locator('.land-review').innerText(),/Recommended road layout · Base \+ East/);
      assert.match(await card.locator('.land-score summary').innerText(),/This option 67\.8/);
      assert.doesNotMatch(await card.locator('.land-score summary').innerText(),/57.2/);
      await controls();
      assert.equal(await card.locator('.land-block').count(),0);
      assert.notEqual(await card.locator('.map-outline').first().getAttribute('d'),firstMap);
      assert.match(await progress.innerText(),/1 of 52 · MB-/);
      assert.equal(await card.locator('#snowNotes').inputValue(),'');
      await choose(liked);
      assert.equal(await card.locator('#snowNotes').inputValue(),'Proposed assembly');
      await card.locator('#triSkip').click();
      await open('index.html#snowrecon-owner-blocks');
      assert.match(await progress.innerText(),/1 of 52 · MB-/);
      assert.doesNotMatch(await progress.innerText(),/Passed/);
      await choose(liked);
      assert.match(await progress.innerText(),/Passed option/);
      await card.locator('#triKeep').click();
      await open('index.html#snowrecon-owner-blocks');
      assert.match(await progress.innerText(),/2 of 52/);
      await card.locator('#snowKept').click();
      await card.locator('[data-jump]').first().click();
      assert.ok((await progress.innerText()).includes(liked));
      await open('index.html?plot='+liked+'#snowrecon-central-mt');
      assert.match(await card.locator('.land-review').innerText(),/Steep terrain review/);
      assert.equal(await card.locator('.land-block').count(),0);
      for(const [tab,id] of [
        ['owner-blocks','MB-25033610101010000-25033611101010000-25033614101010000'],
        ['owner-blocks','MB-25033603101010000-25033610101010000'],
        ['owner-windows','CW-MT-25033610101010000'],
        ['clearwater','CW-MT-25033610101010000']
      ]){
        await open('index.html?plot='+id+'#snowrecon-'+tab);
        assert.ok((await progress.innerText()).includes(id));
        assert.match(await card.locator('.land-block').innerText(),/Not a lead.*Operating resort or private club land/);
        assert.doesNotMatch(await card.locator('.snow-story').innerText(),/passed the terrain screen/i);
      }
      for(const id of ['SR-OG035','SR-OG058']){
        await open('index.html?plot='+id+'#snowrecon-japan');
        assert.ok((await progress.innerText()).includes(id));
        assert.match(await card.locator('.land-block').innerText(),/Mapped ski-area overlap · ownership unverified/);
        assert.match(await card.locator('#snowVerdict').innerText(),/Not a lead/);
      }
      await open('index.html?plot=SR-OSA-B01#snowrecon-japan');
      assert.match(await card.locator('.land-block').innerText(),/Protection forest/);
      assert.match(await card.locator('.land-review').innerText(),/mapped abandoned/);
      await open('index.html?plot=R93-1a6410910877#snowrecon-top-picks');
      assert.match(await card.locator('.land-score summary').innerText(),/52.7/);
      assert.match(await card.locator('.land-panel').innerText(),/CR-B 178.36 m.*Conditional alternative.*Recorded base.*fails · 0 m.*road 310.75 m/s);
      assert.equal(await card.locator('.land-block').count(),0);
      await open('index.html?plot=HON-EDGE-01#snowrecon-honshu');
      assert.equal(await card.locator('.land-block').count(),0);
      assert.match(await card.locator('.land-review').innerText(),/boundary review/);
      assert.match(await card.locator('.land-score summary').innerText(),/41.8/);
      assert.match(await card.locator('#landLot').textContent(),/622-2.*622-1/s);
      assert.doesNotMatch(await card.innerText(),/Western screen|V2 score|Screen score|Display score/);
      assert.deepEqual(errors,[]);
      console.log(viewport.width,'grouped land selection, lot focus, votes, notes and liked links OK');
      return;
    }
    const extra=await page.evaluate(async()=>Object.keys((await import('./snowrecon_decks.js')).regions));
    const all=new Set([...hashes,...extra.map(id=>'#snowrecon-'+id)]);
    for(const hash of all){
      await open('index.html?case='+all.size+hash.slice(1)+hash);
      const tab=await card.locator('#snowRegionTab').inputValue();
      assert.equal(tab,({'#snowrecon-mtid-gaps':'west-us','#snowrecon-mtidwy-assemblies':'west-us','#snowrecon-idwy-assemblies-2':'west-us','#snowrecon-idwy-assemblies-3':'west-us','#snowrecon-idwy-newsites':'west-us','#snowrecon':'japan','#snowrecon-us':'montana','#snowrecon-or-id':'orid','#snowrecon-clear':'clearable','#snowrecon-furano':'snowrecon-furano'})[hash]||hash.slice(11),hash);
      if(tab==='landsale'){await card.locator('#salePanel').waitFor();continue;}
      if(empty.includes(tab)){
        assert.ok(await card.locator('#snowEmpty').count()||/0 of 0/.test(await progress.innerText()));
        continue;
      }
      if(rejected.includes(tab)){
        if(tab!=='nvca-assemblies') await card.locator('#snowEmpty').waitFor();
        if (await page.locator('details:not([open]):has(#snowRejected)').count()) await page.locator('details:has(#snowRejected) > summary').click();
        await card.locator('#snowRejected').check();
      }
      await controls();
      if(hash==='#snowrecon-idwy-assemblies-2') assert.match(await progress.innerText(),/IDW-/);
      if(hash==='#snowrecon-mtid-gaps') assert.match(await progress.innerText(),/GAP-ID-/);
      if(hash==='#snowrecon-mtidwy-assemblies') assert.match(await progress.innerText(),/ASM-/);
      if(hash==='#snowrecon-idwy-assemblies-2') assert.match(await progress.innerText(),/IDW-ID-/);
      if(hash==='#snowrecon-idwy-newsites') assert.match(await progress.innerText(),/NS18-/);
      if(hash==='#snowrecon-idwy-assemblies-3') assert.match(await progress.innerText(),/ID3-WY-/);
      if(tab==='mt-assemblies-2') assert.match(await progress.innerText(),/ASM-MT-/);
      if(tab==='top-picks'){
        assert.match(await progress.innerText(),/1 of 18 · R93-7601a57e109d/);
        assert.match(await card.locator('.land-panel').innerText(),/CR-B 168.72 m/);
      }
      console.log(viewport.width,hash,await progress.innerText());
    }
    const jp='R93-1a6410910877',pnw='PNW-53041-034866001000';
    for(const [url,id] of [
      ['snowrecon_us/swmt/index.html?deck=mtidwy-recovery#REC-ID-45N03E220200','REC-ID-45N03E220200'],
      ['snowrecon_us/pnw-recovery/index.html?plot=REC-53015-EV1201002-1','REC-53015-EV1201002-1'],
      ['snowrecon_capacity_new_sites.html#'+jp,jp],
      ['snowrecon_candidate_book.html#'+jp,jp],['snowrecon_g02_22_resume.html#R93-96bedbc615a1','R93-96bedbc615a1'],
      ['snowrecon_fringe_g02_22.html#R99-13ad02926dfd','R99-13ad02926dfd'],
      ['index.html?plot=HON-EDGE-01#snowrecon-honshu','HON-EDGE-01'],
      ['snowrecon_niseko_g02_22.html','R96-994343341272'],
      ['snowrecon_us/swmt/index.html?deck=pnw-sweep#'+pnw+'?layers=slope',pnw],
      ['index.html?plot='+jp+'#snowrecon-top-picks',jp],
      ['index.html?plot='+pnw+'#snowrecon-pnw-sweep',pnw]
    ]){
      await open(url);
      await controls();
      assert.ok((await progress.innerText()).includes(id),url);
      if(id===jp) assert.match(await card.locator('.snow-metrics').first().innerText(),/赤井川村 字山梨 224-1, 10-2 · conditional/);
      if(id===jp || id.startsWith('R96-') || id==='HON-EDGE-01'){
        await waitForWhiteParcelRings(page);
        assert.ok(!requests.includes('/snowrecon_neighbors/'+id+'.geojson'));
      }else if(id===pnw || id.startsWith('REC-')) await waitForWhiteParcelRings(page);
      if(url.includes('capacity_new_sites')){
        assert.equal(await card.locator('#snowRegionTab').inputValue(),'capacity-new-sites');
        assert.match(await progress.innerText(),/2 of 13/);
        assert.match(await card.locator('.snow-metrics').last().innerText(),/T3 .context only./);
      }
      await card.locator('#snowMap .leaflet-overlay-pane path').first().waitFor({state:'attached'});
    }
    assert.match(await card.locator('.snow-metrics').last().innerText(),/floor 1091 m/);
    await card.locator('#snowCopy').click();
    assert.equal(await card.locator('#snowCopy').innerText(),'Copied ✓');
    assert.equal(await page.evaluate(()=>window.copied),origin+'index.html?plot='+pnw+'#snowrecon-pnw-sweep');
    await card.locator('#snowPinBtn').click();
    await card.locator('#snowMap').click();
    await card.locator('.snow-pin-input').fill('Access here');
    await card.locator('.snow-pin-save').click();
    await card.locator('#snowNotes').fill('Check winter road');
    await card.locator('#triKeep').click();
    await page.reload({waitUntil:'domcontentloaded'});
    await card.locator('.snow-pin').waitFor();
    assert.match(await progress.innerText(),/Kept/);
    assert.equal(await card.locator('#snowNotes').inputValue(),'Check winter road');
    await card.locator('.snow-pin').click();
    assert.equal(await card.locator('.snow-pin-text').innerText(),'Access here');
    await open('index.html?other=1#snowrecon-top-picks');
    await card.locator('#snowKeeps').click();
    await card.locator('[data-jump]').filter({hasText:pnw}).click();
    assert.ok((await progress.innerText()).includes(pnw));
    const utah=require('../docs/snowrecon_us/utah/index.json').rows.find(r=>r.tier==='discretion');
    await page.evaluate(id=>localStorage.setItem('snowrecon_utah_keeps_v1',JSON.stringify([id])),utah.snowrecon_id);
    await open('snowrecon_us/utah/index.html?plot='+utah.snowrecon_id+'#snowrecon-utah');
    assert.match(await progress.innerText(),/Kept/);
    assert.match(await card.locator('.land-panel').innerText(),/vertical 150\.02 m · return ≥106\.79 m/);
    assert.match(await card.locator('.land-panel').innerText(),/Failed floor checks/);
    assert.doesNotMatch(await card.locator('.snow-metrics').last().innerText(),/149\.83 m|-[\d.]+ m short/);
    await card.locator('#triSkip').click();
    await card.locator('#snowBack').click();
    assert.match(await progress.innerText(),/Kept/);
    const id=require('../docs/snowrecon_us/pnw-sweep/index.json').rows.find(r=>r.tier==='fail').snowrecon_id;
    await open('index.html?plot='+id+'#snowrecon-pnw-sweep');
    assert.ok(await card.locator('#snowRejected').isChecked());
    assert.ok((await progress.innerText()).includes(id));
    if (await page.locator('details:not([open]):has(#snowRejected)').count()) await page.locator('details:has(#snowRejected) > summary').click();
    await card.locator('#snowRejected').uncheck();
    assert.match(await progress.innerText(),/1 of 17 · PNW-53033-1221099001/);
    assert.deepEqual(errors,[]);
    console.log(viewport.width,all.size,'routes, legacy links, deep links, Keep, note and pin OK');
   } finally {
    await page.evaluate(()=>localStorage.clear()).catch(()=>{});
    await page.close();
  }
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try{
    const context=await browser.newContext({hasTouch:true});
    if(!process.argv.includes('--honshu')) await check(context,{width:390,height:844},false,true);
    if(process.argv.includes('--lands')) return;
    await check(context,{width:390,height:844},true);
    if(!process.argv.includes('--honshu')){
      await check(context,{width:390,height:844});
      if(!process.argv.includes('--phone')) await check(context,{width:1440,height:900});
    }
  }
  finally{await browser.close();}
})().catch(e=>{console.error(e); process.exitCode=1;});
