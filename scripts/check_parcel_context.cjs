// Run at repo root with Playwright and Chrome. Exercise the production deck loader,
// map and data files, including deep links to rejected plots. Stub external tiles.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve('docs');
const region = process.argv[2] || 'us';
const report = require('../docs/parcel_context/'+region+'/coverage.json');
const samples = new Map();
for (const [id, row] of Object.entries(report)) {
  for (const tab of row.decks) {
    if (!samples.has(tab) || row.rings > report[samples.get(tab)].rings) samples.set(tab,id);
  }
}
async function test(browser, width) {
  const page = await browser.newPage({viewport:{width,height:width===390?844:900},hasTouch:width===390});
  const errors = [];
  page.on('pageerror', e => errors.push(e.stack));
  page.on('console', m => { if (m.type()==='error') errors.push(m.text()); });
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (url.host !== 'land.test') {
      if (url.pathname.endsWith('.js')) return route.fulfill({contentType:'text/javascript',body:''});
      if (process.env.PHOTOS && ['server.arcgisonline.com','cyberjapandata.gsi.go.jp'].includes(url.host)) return route.continue();
      return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>'});
    }
    const file = path.resolve(root,'.'+decodeURIComponent(url.pathname));
    assert(file.startsWith(root+path.sep));
    if (file===path.join(root,'index.html')) {
      const body = fs.readFileSync(file,'utf8').replace('snowBaseDeck=reviewDecks.plots;',
        'snowBaseDeck=reviewDecks.plots;window.openTab=openSnowDeck;window.catalog=()=>({snowCatalog,snowBaseDeck,reviews,reviewDecks});L.Map.addInitHook(function(){if(this.getContainer().id==="snowMap")window.live=this});');
      return route.fulfill({body,contentType:'text/html'});
    }
    if (process.env.BEFORE && file.endsWith('/snowrecon_map.js')) return route.fulfill({path:process.env.BEFORE});
    if (!fs.existsSync(file)) console.log('missing',url.pathname);
    return route.fulfill({path:file});
  });
  await page.goto('https://land.test/index.html#snowrecon-colorado');
  await page.waitForSelector('#snowRegionTab');
  if (width===390 && !process.env.PHOTOS) {
    // Use the actual lazy catalog, including assembly alternatives and rejected cards.
    const ids = await page.evaluate(async region=>{
      const {snowCatalog,snowBaseDeck,reviews,reviewDecks}=window.catalog();
      const result={};
      for(const {id:tab} of snowCatalog()) {
        if (reviews.country(tab)!==(region==='jp'?'Japan':'USA')) continue;
        await reviewDecks.ensure(tab);
        const rows=snowBaseDeck(tab);
        if(rows.length) result[tab]=rows.map(row=>SnowReconMap.plotId(row)).sort();
      }
      return result;
    },region);
    const expected={};
    for (const tab of samples.keys()) {
      expected[tab]=Object.keys(report).filter(id=>report[id].decks.includes(tab)).sort();
    }
    assert.deepEqual(ids,expected);
  }
  for (const [tab,id] of samples) {
    if (process.env.ONLY && !process.env.ONLY.split(',').includes(tab)) continue;
    console.log(width, tab, id);
    await page.evaluate(async ([tab,id]) => {
      history.replaceState(null,'','?plot='+encodeURIComponent(id)+'#snowrecon-'+tab);
      await window.openTab(tab);
    },[tab,id]);
    await page.waitForFunction(id=>window.live?._snowRow?.snowrecon_id===id && live._loaded,id,{timeout:10000});
    await page.locator('#snowMap').scrollIntoViewIfNeeded();
    const center = await page.evaluate(()=>live.getCenter());
    for (const [dx,dy] of [[0,0],[2000,0],[0,2000],[-2000,0],[0,-2000]]) {
      await page.evaluate(({dx,dy,center})=>{
        live.setView([center.lat+dy/111111,center.lng+dx/111111/Math.cos(center.lat*Math.PI/180)],13,{animate:false});
      },{dx,dy,center});
      await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
      if (!process.env.BEFORE) await page.waitForFunction(()=>{
        const canvas=live.getPane('parcelContext')?.querySelector('canvas');
        if (!canvas) return false;
        const box=canvas.getBoundingClientRect(), map=live.getContainer().getBoundingClientRect();
        const k=canvas.width/box.width;
        return canvas.getContext('2d').getImageData((map.x-box.x)*k,(map.y-box.y)*k,map.width*k,map.height*k)
          .data.some((v,i)=>i%4===3 && v>32);
      },null,{timeout:12000});
      if (process.env.PHOTOS && !dx && !dy) {
        await page.waitForFunction(()=>document.querySelectorAll('#snowMap img.leaflet-tile-loaded').length>=4);
        await page.waitForTimeout(1000);
        await page.screenshot({path:path.join(process.env.PHOTOS,tab+(process.env.BEFORE?'-before':'-after')+'.png')});
      }
    }
    if (tab==='decisions' && !process.env.PHOTOS) {
      await page.locator('#snowEvidence').click();
      const canvas=page.locator('.lift-map .leaflet-parcelContext-pane canvas');
      await canvas.waitFor({timeout:12000});
      const lots=page.locator('.map-review .map-quick [data-layer="parcels"]');
      await lots.click();
      await canvas.waitFor({state:'hidden'});
      await lots.click();
      await canvas.waitFor();
    }
  }
  assert.deepEqual(errors,[]);
  await page.close();
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {for(const width of process.env.PHOTOS?[390]:[390,1440]) await test(browser,width);}
  finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
