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
    let release;
    hold = new Promise(resolve=>{release=resolve;});
    const old = await page.locator('.land-stateLand').elementHandle();
    const next = page.waitForRequest(r=>r.url().includes('Fee_Managers_PADUS'));
    await tap('#snowMap .leaflet-control-zoom-out');
    await page.waitForTimeout(450);
    await tap('#snowMap .leaflet-control-zoom-out');
    await next;
    assert.ok(await old.evaluate(el=>el.isConnected),'old boundary stays while loading');
    release();
    hold = null;
    await old.waitForElementState('hidden');
    await page.waitForSelector('.land-stateLand',{state:'attached'});
    await tap('#snowFit');
    await page.waitForTimeout(600);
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
  assert.equal(requests.length,before);
  fail=true;
  await tap('#snowLayers');
  if (!japan) await legend.getByText(/unavailable/).first().waitFor();
  await tap('#snowLayerDone');
  await tap('#snowParcels');
  await waitForWhiteParcelRings(page);
  if (japan) {
    await page.goto('https://land.test/index.html?plot=HON-010#snowrecon-honshu',{waitUntil:'domcontentloaded'});
    await page.waitForSelector(state);
    assert.match(await page.innerText(state),/県有林/);
    assert.ok(await page.isDisabled(state));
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
