// NODE_PATH=... node tests/snowrecon_land_browser.cjs
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {waitForWhiteParcelRings} = require('./parcel_outlines.cjs');
const root = path.resolve('docs');

async function check(browser,width,japan) {
  const page = await browser.newPage({viewport:{width,height:844},hasTouch:width===390});
  const errors=[], requests=[];
  page.on('pageerror', e=>errors.push(e.message));
  page.setDefaultTimeout(12000);
  let fail = false, hold;
  await page.route('**/*', async route=>{
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/query') && url.hostname.endsWith('.arcgis.com')) {
      requests.push(url);
      if (hold) await hold;
      if (fail) return route.fulfill({json:{error:{code:503}}});
      const [x,y,X,Y] = url.searchParams.get('geometry').split(',').map(Number);
      const geometry={type:'Polygon',coordinates:[[[x,y],[X,y],[x,Y],[x,y]]]};
      return route.fulfill({json:{type:'FeatureCollection',features:[{type:'Feature',properties:{},geometry}]}});
    }
    if (url.origin!=='https://land.test') return route.abort();
    if (url.pathname.includes('parks-jp')) requests.push(url);
    const file=path.resolve(root,'.'+url.pathname);
    return file.startsWith(root+path.sep)&&fs.existsSync(file)
      ? route.fulfill({path:file}) : route.fulfill({status:404});
  });
  const plot=japan?'B3-01#snowrecon-japan':'MB-40111708101010000-40111709101010000#snowrecon-owner-blocks';
  const tap=selector=>page.locator(selector)[width===390?'tap':'click']();
  const parks='[data-land=parks]', state='[data-land=stateLand]';
  const pressed=async (sel,value)=>assert.equal(await page.getAttribute(sel,'aria-pressed'),String(value));
  const selected='#snowMap :is(.map-outline,.review-member,.nevada-member)';
  await page.goto('https://land.test/index.html?plot='+plot,{waitUntil:'domcontentloaded'});
  await page.waitForSelector(parks,{state:'attached'});
  assert.ok((await page.innerText('.snow-progress')).includes(plot.split('#')[0]));
  await waitForWhiteParcelRings(page);
  await pressed('#snowParcels',true);
  await pressed(parks,false);
  assert.equal(requests.length,0);
  await tap('#snowParcels');
  await page.waitForSelector('#snowMap .leaflet-parcelContext-pane',{state:'hidden'});
  await page.waitForSelector(selected);
  if (!japan) assert.ok(await page.locator('#snowMap :is(.review-member,.nevada-member)').evaluateAll(
    paths=>paths.length>=2 && paths.every(p=>getComputedStyle(p).stroke!=='none')));
  assert.equal(await page.locator('#snowMap :is(.map-neighbor,.mt-neighbors,.review-neighbors):visible').count(),0);
  assert.ok(await page.isHidden('#snowLayerPanel'));
  assert.equal(await page.locator('.map-quick [data-land]').count(),2);
  const rail = await page.locator('#snowParcels, .map-quick [data-land]').evaluateAll(buttons =>
    buttons.map(b=>[b.offsetTop,b.offsetHeight,b.scrollWidth-b.clientWidth]));
  assert.ok(rail.every(([y,h,overflow])=>y===rail[0][0] && h>=44 && overflow<=1), JSON.stringify(rail));
  const mapBox = await page.locator('#snowMap').boundingBox();
  const railBox = await page.locator('#snowMapStage .map-quick').boundingBox();
  assert.ok(railBox.x>=0 && railBox.x+railBox.width<=width && railBox.y+railBox.height<=mapBox.y);
  await tap(parks);
  await page.waitForSelector('.land-parks',{state:'attached'});
  await pressed(parks,true);
  assert.equal((await page.locator('#snowMap').boundingBox()).height,mapBox.height);
  const legend = page.locator('#snowLegend');
  if (japan) {
    assert.match(await legend.innerText(),/国立公園.*MLIT/s);
    assert.match(await legend.innerText(),/国定公園/);
    assert.match(await page.innerText(state),/道有林/);
    assert.equal(await page.locator(state+' .land-name').evaluate(el=>el.getClientRects().length),1);
    const palette = await legend.locator('.land-symbol:visible').evaluateAll(items=>
      items.map(item=>item.style.getPropertyValue('--land-color')));
    assert.deepEqual(palette,['#60f387','#ffad66']);
    assert.ok(await page.locator('.land-parks').evaluateAll((paths,colors)=>
      paths.every(p=>colors.includes(p.getAttribute('stroke'))),palette));
    assert.ok(await page.isDisabled(state));
    assert.match(await page.innerText(state),/not available here/);
    assert.equal(requests.length,1);
  } else {
    await pressed(state,false);
    await tap(state);
    await page.waitForSelector('.land-stateLand',{state:'attached'});
    assert.ok(requests.some(u=>u.searchParams.get('where')==="Own_Type='STAT'"));
    assert.ok(requests.some(u=>u.pathname.includes('NPS_Land')));
    assert.ok(requests.some(u=>u.pathname.includes('ProclaimedForest')));
    for (const url of requests) {
      assert.equal(url.searchParams.get('outFields'),'OBJECTID');
      assert.equal(url.searchParams.get('geometryType'),'esriGeometryEnvelope');
    }
    assert.match(await legend.innerText(),/NPS.*USFS.*PAD-US/s);
    const colors = await legend.locator('.land-symbol:visible').evaluateAll(items=>
      items.map(item=>item.style.getPropertyValue('--land-color')));
    assert.deepEqual(await page.locator('.land-parks,.land-stateLand').evaluateAll(paths=>
      paths.map(p=>p.getAttribute('stroke')).sort()),colors.sort());
    const count = requests.length;
    await tap('#snowMap .leaflet-control-zoom-in');
    await page.locator('#snowMap').press('ArrowRight');
    await page.waitForTimeout(700);
    await tap('#snowMap .leaflet-control-zoom-out');
    await page.waitForTimeout(700);
    assert.equal(requests.length,count,'local zoom and pan stay cached');
    await tap('#snowLayers');
    let release;
    hold = new Promise(resolve=>{release=resolve;});
    const old = await page.locator('.land-stateLand').elementHandle();
    const next = page.waitForRequest(r=>r.url().includes('Fee_Managers_PADUS'));
    await tap('#snowRegion');
    await next;
    assert.ok(await old.evaluate(el=>el.isConnected),'old boundary stays while loading');
    release();
    hold = null;
    await old.waitForElementState('hidden');
    await legend.getByText(/loading/).first().waitFor({state:'hidden'});
    await tap('#snowLayerDone');
    const lastOffset = name => Number(requests.findLast(u=>u.pathname.includes(name))
      .searchParams.get('maxAllowableOffset'));
    const simplified = ['NPS_Land','Fee_Managers_PADUS'];
    const coarse = simplified.map(lastOffset);
    const forest = await page.locator('.land-parks[stroke="#b9ed62"]').elementHandle();
    const regionCount = requests.length;
    const finer = simplified.map(name=>page.waitForRequest(r=>r.url().includes(name)));
    await tap('#snowFit');
    await Promise.all(finer);
    await legend.getByText(/loading/).first().waitFor({state:'hidden'});
    for (const [i,name] of simplified.entries()) {
      assert.ok(lastOffset(name)>0 && lastOffset(name)<coarse[i]/2,name+' refreshes at Fit detail');
    }
    assert.equal(requests.length,regionCount+2,'unsimplified USFS stays cached');
    assert.ok(await forest.evaluate(el=>el.isConnected));
    await tap(state);
    await page.waitForSelector('.land-stateLand',{state:'detached'});
    assert.doesNotMatch(await legend.innerText(),/PAD-US/);
  }
  const prior = requests.length;
  await tap(parks);
  await page.waitForSelector('.land-parks',{state:'detached'});
  await tap(parks);
  await page.waitForSelector('.land-parks',{state:'attached'});
  assert.equal(requests.length,prior,'showing cached parks needs no new request');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.ok(await page.isHidden('#snowLayerPanel'));
  await page.waitForSelector(selected);
  const before=requests.length;
  await page.reload({waitUntil:'domcontentloaded'});
  await page.waitForSelector(parks,{state:'attached'});
  await pressed('#snowParcels',false);
  await pressed(parks,true);
  // Restored layers render without a click, drag or wheel event.
  await page.waitForSelector('.land-parks',{state:'attached'});
  await legend.getByText(/loading/).first().waitFor({state:'hidden'});
  assert.equal(await legend.locator('.land-symbol:visible').count(),2);
  assert.match(await legend.innerText(),japan ? /国立公園.*国定公園/s : /NPS.*USFS/s);
  assert.equal(requests.length-before,japan ? 1 : 2);
  if (!japan) {
    await pressed(state,false);
    assert.ok(!requests.slice(before).some(u=>u.pathname.includes('Fee_Managers_PADUS')));
    await tap(state);
    await page.waitForSelector('.land-stateLand',{state:'attached'});
    await page.reload({waitUntil:'domcontentloaded'});
    await page.waitForSelector('.land-stateLand',{state:'attached'});
    await pressed(state,true);
    assert.match(await legend.innerText(),/PAD-US/);
    fail=true;
    await page.reload({waitUntil:'domcontentloaded'});
    await legend.getByText(/unavailable/).first().waitFor();
  }
  await tap('#snowParcels');
  await waitForWhiteParcelRings(page);
  if (japan) {
    await page.goto('https://land.test/index.html?plot=HON-010#snowrecon-honshu',{waitUntil:'domcontentloaded'});
    await page.waitForSelector(state);
    assert.match(await page.innerText(state),/県有林/);
    assert.equal(await page.locator(state+' .land-name').evaluate(el=>el.getClientRects().length),1);
    assert.ok(await page.isDisabled(state));
  }
  if (japan && width===390) {
    // Each deep link starts with a cold land-option cache. The Japanese
    // outlines can require a second, asynchronous cadastral face check.
    const plots=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_plots.geojson'))).features;
    for (const [id,deck] of [['HON-010','honshu'],['B3-01','japan'],['B3-06','japan'],['BR-13136604101030000','bitterroot']]) {
      await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+deck,{waitUntil:'domcontentloaded'});
      const [file]=await Promise.all([page.waitForEvent('download'),tap('#snowEarth button:enabled')]);
      assert.equal(file.suggestedFilename(),'snowrecon-'+id+'.kml');
      const xml=fs.readFileSync(await file.path(),'utf8');
      const expected=deck==='bitterroot' ? JSON.parse(fs.readFileSync(path.join(root,'bitterroot',id+'.json'))).plot :
        plots.find(f=>f.properties.id===id).geometry;
      const rings=expected.type==='Polygon'?expected.coordinates:expected.coordinates.flat();
      const exported=[...xml.matchAll(/<coordinates>(.*?)<\/coordinates>/g)].map(m=>m[1].split(' '));
      assert.deepEqual(exported.map(r=>r.sort()),rings.map(r=>r.map(([x,y])=>x+','+y).sort()));
      assert.equal(xml.includes('Search area'),id==='HON-010');
      assert.doesNotMatch(await page.innerText('#snowEarth'),/unavailable/);
    }
  }
  if (!japan && width===390) {
    const earth = '#snowEarth button:first-child';
    const alternate = 'MT-4794AFC2C63919B1';
    for (const [id,count] of [[plot.split('#')[0],2],[alternate,3]]) {
      if (id===alternate) {
        await tap('#landPick summary');
        await page.locator('#landPick button').filter({hasText:id}).tap();
      }
      const box=await page.locator(earth).boundingBox();
      assert.ok(box.height>=44 && box.x>=0 && box.x+box.width<=width);
      const [file]=await Promise.all([page.waitForEvent('download'),tap(earth)]);
      assert.equal(file.suggestedFilename(),'snowrecon-'+id+'.kml');
      const xml=fs.readFileSync(await file.path(),'utf8');
      assert.equal(xml.match(/<Polygon>/g).length,count);
      assert.equal(xml.includes('Cat to return start'),id===alternate);
      assert.ok(xml.includes(id) && !xml.includes('40111720401010000'));
      assert.ok((await page.innerText('.snow-progress')).includes(id));
    }
    const [site]=await Promise.all([page.waitForEvent('download'),tap('#snowEarth button:nth-child(2)')]);
    assert.equal(site.suggestedFilename(),'sweetgrass.kml');
    assert.deepEqual(fs.readFileSync(await site.path()),fs.readFileSync(path.join(root,'snowrecon_us/sweetgrass/sweetgrass.kml')));
  }
  assert.deepEqual(errors,[]);
  await page.close();
  console.log(width,plot,'passed');
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {
    for (const width of [390,1280]) for (const japan of [false,true]) await check(browser,width,japan);
  } finally { await browser.close(); }
})();
