// Serve docs locally, e.g. python3 -m http.server 18164 --directory docs
// Requires Playwright with Chromium and WebKit. The Idaho contrast test needs live tiles.
const {chromium, webkit, devices} = require('playwright');
const assert = require('node:assert/strict');
const url = process.env.SNOW_URL || 'http://127.0.0.1:18164/index.html';
const cards = ['IDW-ID-287DCFD62598D4E8#snowrecon-idwy-assemblies-2',
  'RN-01#snowrecon-rankoshi','HON-010#snowrecon-honshu','HB-031#snowrecon-decisions'];

// Compare composited pixels with and without the actual canvas and SVG overlays.
// Sample only after the selected imagery has loaded and the tile fade is over.
async function contrast(page, base) {
  const map = page.locator('#snowMap');
  const service = base === 'sat' ? 'World_Imagery' : 'USGSTopo';
  await map.locator('img.leaflet-tile-loaded[src*="'+service+'"]').first().waitFor();
  await map.locator('.leaflet-parcelContext-pane canvas').waitFor();
  await page.waitForTimeout(1100);
  const capture = async () => (await map.screenshot()).toString('base64');
  const normal = await capture();
  const hide = await page.addStyleTag({content:'#snowMap .leaflet-overlay-pane {visibility:hidden}'});
  const parcels = await capture();
  const both = await page.addStyleTag({content:'#snowMap .leaflet-parcelContext-pane {visibility:hidden}'});
  const terrain = await capture();
  await both.evaluate(e=>e.remove());
  await hide.evaluate(e=>e.remove());
  const ratios = await page.evaluate(async images => {
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d',{willReadFrequently:true});
    const data = [];
    for (const src of images) {
      const img = new Image();
      img.src='data:image/png;base64,'+src;
      await img.decode();
      canvas.width=img.width; canvas.height=img.height;
      ctx.drawImage(img,0,0);
      data.push(ctx.getImageData(0,0,img.width,img.height).data);
    }
    function luminance(d,i) {
      return [.2126,.7152,.0722].reduce((sum,w,j)=>{
        const v=d[i+j]/255;
        return sum+w*(v<=.04045?v/12.92:((v+.055)/1.055)**2.4);
      },.05);
    }
    // Count high-contrast stroke pixels, excluding controls and attribution.
    return [0,1].map(k=>{
      let count=0;
      for(let i=0;i<data[k].length-4*canvas.width*32;i+=4) {
        if(i/4%canvas.width<60) continue;
        const ratio=luminance(data[k],i)/luminance(data[k+1],i);
        if(ratio>3 || ratio<1/3) count++;
      }
      return count;
    });
  },[normal,parcels,terrain]);
  console.log(base,'plot and parcel pixels above 3:1',ratios);
  assert.ok(ratios[0]>400 && ratios[1]>900);
}

async function check(browser,mobile) {
  const page = await browser.newPage(mobile
    ? {...devices['iPhone 13'],viewport:{width:390,height:844},deviceScaleFactor:1}
    : {viewport:{width:1440,height:900}});
  const errors=[];
  page.on('console',m=>{if(m.type()==='error') errors.push(m.text().slice(0,100));});
  page.on('pageerror',e=>errors.push(e.message));
  // Keep the test local. Only the contrast test needs external imagery.
  let live=false;
  await page.route('https://**/*',route=>{
    if(live && /World_Imagery|USGSTopo|terrarium/.test(route.request().url())) return route.continue();
    return route.fulfill({contentType:'text/javascript',body:''});
  });
  page.setDefaultTimeout(12000);
  const tap = selector=>page.locator(selector)[mobile?'tap':'click']();
  async function visit(query) {
    await page.waitForLoadState('networkidle');
    await page.goto(url+'?'+query,{waitUntil:'domcontentloaded'});
  }
  async function controls(review=false) {
    const scope=review?'.map-review ':'#snowMapStage ';
    const sheet=scope+'.map-sheet';
    const opener=scope+'.snow-toolbar [aria-expanded]';
    const expand=review?'.map-expand':'#snowFullMap';
    const base=async key=>{
      await tap(review?'[data-base='+key+']':'label:has(#snow'+(key==='sat'?'Sat':'Topo')+')');
      await page.waitForSelector(scope.trim()+'[data-background='+key+']');
    };
    await base('sat');
    if(live) await contrast(page,'sat');
    await base('topo');
    if(live) await contrast(page,'topo');
    await base('sat');
    await tap(opener);
    await base('topo');
    for(const sel of review?['.map-quick [data-layer=slope]','.map-quick [data-layer=parcels]']:['#snowSlope','#snowParcels']){
      const old=await page.getAttribute(sel,'aria-pressed');
      await tap(sel);
      assert.notEqual(await page.getAttribute(sel,'aria-pressed'),old);
      if (/slope/i.test(sel)) assert.equal(await page.isVisible(scope+'.snow-slope-key'),old==='false');
      assert.ok(await page.isVisible(sheet));
    }
    for(const b of (await page.locator(sheet).locator('.lift-keys button,#snowLayerGroups button').all()).slice(0,2)){
      await b[mobile?'tap':'click']();
      assert.ok(await page.isVisible(sheet));
    }
    const map=page.locator(scope+'.leaflet-container');
    await map.scrollIntoViewIfNeeded();
    await map[mobile?'tap':'click']();
    const pos=()=>map.locator('.leaflet-map-pane').evaluate(el=>el.style.transform);
    const before=await pos(), box=await map.boundingBox();
    await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
    await page.mouse.down();
    await page.mouse.move(box.x+box.width/2+70,box.y+box.height/2+20,{steps:10});
    await page.mouse.up();
    assert.notEqual(await pos(),before);
    assert.ok(await page.isVisible(sheet));
    await tap(expand);
    await page.waitForSelector('.map-deck.full');
    assert.equal(await page.innerText(expand),'Exit');
    await base('sat'); await base('topo');
    assert.ok(await page.isVisible(sheet));
    await tap(review?'.map-close':'#snowLayerDone');
    await tap(expand);
    assert.equal(await page.locator('.map-deck.full').count(),0);
    assert.ok(await page.locator('.map-quick :is(label,button),.snow-toolbar button').evaluateAll(els=>
      els.every(e=>e.offsetWidth>=44 && e.offsetHeight>=44)));
  }
  for(const card of cards) {
    console.log(browser.browserType().name(),mobile?'touch':'desktop',card);
    live=mobile && card===cards[0];
    await visit('plot='+card);
    await controls();
    live=false;
    const prefs=()=>page.evaluate(()=>SnowReconMap.readLayers());
    const expected=await prefs();
    await page.fill('#snowNotes','Local smoke test');
    await tap('#snowPinBtn');
    await tap('#snowMap');
    await page.fill('.snow-pin-input','Local pin');
    await tap('.snow-pin-save');
    await page.waitForFunction(()=>/Note.*1 pin/.test(document.querySelector('#snowNoteBadge')?.textContent));
    const progress=await page.innerText('.snow-progress');
    const record=await page.evaluate(id=>SnowReconMap.exportObject().plots[id],card.split('#')[0]);
    assert.equal(record.note,'Local smoke test');
    assert.equal(record.pins[0].text,'Local pin');
    // Let pending parcel downloads settle before unmounting the map.
    await page.waitForLoadState('networkidle');
    await tap('#triKeep');
    await page.waitForFunction(last=>document.querySelector('.snow-progress')?.innerText!==last,progress);
    await page.waitForSelector('label:has(#snowTopo:checked)');
    assert.deepEqual(await prefs(),expected);
    await page.waitForLoadState('networkidle');
    const kept=await page.innerText('.snow-progress');
    await tap('#triSkip');
    await page.waitForFunction(last=>document.querySelector('.snow-progress')?.innerText!==last,kept);
    await page.waitForSelector('label:has(#snowTopo:checked)');
    await page.waitForLoadState('networkidle');
    await page.reload({waitUntil:'domcontentloaded'});
    await page.waitForSelector('label:has(#snowTopo:checked)');
    assert.deepEqual(await prefs(),expected);
  }
  await tap('#snowEvidence');
  await controls(true);
  await visit('discretion=1#snowrecon-japan');
  await controls(true);
  await tap('.map-review [data-base=sat]');
  const parcels=await page.getAttribute('.map-review [data-layer=parcels]','aria-pressed');
  await tap('.dr-top button');
  await page.waitForSelector('label:has(#snowSat:checked)');
  assert.equal(await page.getAttribute('#snowParcels','aria-pressed'),parcels);
  await visit('plot=RN-01#snowrecon-rankoshi?layers=lines,route,tbar');
  await page.waitForSelector('#snowSlope[aria-pressed=false]');
  assert.deepEqual(errors,[]);
  await page.close();
}
(async()=>{
  for(const engine of [chromium,webkit]){
    const browser=await engine.launch();
    try {for(const mobile of [true,false]) await check(browser,mobile);}
    finally {await browser.close();}
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
