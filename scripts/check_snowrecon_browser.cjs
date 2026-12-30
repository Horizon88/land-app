const {waitForWhiteParcelRings, waitForJapanOutlines} = require('../tests/parcel_outlines.cjs');
// Run from the repo root with Playwright and Chrome installed. Only tiles and
// third-party scripts use the network. Plot data comes from the actual checkout.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');

async function selectRegion(page,tab){
  await page.selectOption('#snowRegionTab',tab);
  await page.locator('#snowRegionTab[data-current="'+tab+'"]').waitFor();
}

async function checkRankoshi(browser, root) {
  const report = JSON.parse(fs.readFileSync(path.join(root,'snowrecon_rankoshi_resume.json')));
  const page = await browser.newPage({viewport:{width:375,height:812},hasTouch:true});
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.route('https://land.test/**', route => {
      const file = path.resolve(root,'.'+new URL(route.request().url()).pathname);
      return file.startsWith(root+path.sep) && fs.existsSync(file)
        ? route.fulfill({path:file}) : route.fulfill({status:404});
    });
    await page.goto('https://land.test/snowrecon_rankoshi_resume.html?evidence=1');
    await page.locator('table').waitFor();
    assert.equal(await page.locator('tr.group').count(),Object.keys(report.groups).length);
    assert.equal(await page.locator('.result').count(),report.sites.length);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=375));
    await page.locator('a[href="#roads"]').click();
    await page.locator('.lift-map .leaflet-tile-loaded').first().waitFor();
    assert.equal(await page.locator('.lift-map path[stroke-dasharray]').count(),2);
    assert.deepEqual(await page.locator('.chiban').allTextContents(),['OSM','GSI','Low point']);
    const road=report.groups['rankoshi-roads'].rows[0];
    for (const src of ['osm','gsi'])
      assert.ok((await page.locator('dl').innerText()).includes(road[src].distance_m+' m'));
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=375));
    await page.getByText('All results',{exact:false}).click();
    await page.locator('table').waitFor();
    assert.deepEqual(errors,[]);
    console.log('Verified 375px Rankoshi overview, road lines, distances and back link');
  } finally { await page.close(); }
}

async function checkNiseko(browser, root) {
  const report = JSON.parse(fs.readFileSync(path.join(root,'snowrecon_niseko_g02_22.json')));
  const page = await browser.newPage({viewport:{width:375,height:812},hasTouch:true});
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.route('https://land.test/**', route => {
      const file = path.resolve(root,'.'+new URL(route.request().url()).pathname);
      return file.startsWith(root+path.sep) && fs.existsSync(file)
        ? route.fulfill({path:file}) : route.fulfill({status:404});
    });
    await page.goto('https://land.test/snowrecon_niseko_g02_22.html?evidence=1');
    await page.locator('table').waitFor();
    assert.equal(await page.locator('tbody tr').count(),Object.keys(report.towns).length);
    assert.equal(await page.locator('.result').count(),report.sites.length);
    assert.equal(await page.locator('.counts b').last().textContent(),'0');
    assert.ok(report.sites.length);
    for (const site of report.sites) {
      await page.locator('a[href="#'+site.id+'"]').click();
      await page.locator('.lift-map .leaflet-tile-loaded').first().waitFor();
      await page.locator('.lift-map path').first().waitFor();
      assert.match(await page.locator('.warn').innerText(),/道有林 to confirm by title/);
      assert.deepEqual(await page.locator('.chiban').allTextContents(),site.map.parcels.map(p=>p.地番));
      for (const key of ['parcels','band','steep','kokuyu','hoan']) {
        const button=page.locator('[data-layer="'+key+'"]');
        const before=await button.getAttribute('aria-pressed');
        await button.click();
        assert.notEqual(await button.getAttribute('aria-pressed'),before);
        if(key==='parcels') await page.locator('.chiban').first().waitFor({state:'detached'});
        await button.click();
        assert.equal(await button.getAttribute('aria-pressed'),before);
      }
      await page.locator('.leaflet-control-zoom-in').click();
      await page.getByText('Zoom to lots').click();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=375));
      await page.getByText('All towns',{exact:false}).click();
      await page.locator('.result').first().waitFor();
    }
    assert.deepEqual(errors,[]);
    console.log('Verified 375px Niseko registry deck, lot labels, overlays and zoom');
  } finally { await page.close(); }
}

async function checkStartup(browser, root) {
  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'shards/manifest.json')));
  const {views, ...legacy} = manifest;
  const countries = ['Japan','USA'].flatMap(cf => manifest.countries[cf].shards);
  for (const hash of ['snowrecon','snowrecon-us','snowrecon-or-id','snowrecon-west-us']) {
    for (const fallback of [true,false]) {
      const page = await browser.newPage({viewport:{width:412,height:880},hasTouch:true});
      try {
        const requests = [];
        await page.route('https://land.test/**', route => {
          const name = new URL(route.request().url()).pathname.slice(1);
          if (name === 'shards/manifest.json' && fallback) return route.fulfill({json:legacy});
          if ((name.startsWith('shards/') && name !== 'shards/manifest.json') || name === 'listings.json')
            requests.push(name);
          const file = path.resolve(root,name);
          return file.startsWith(root + path.sep) && fs.existsSync(file)
            ? route.fulfill({path:file}) : route.fulfill({status:404});
        });
        await page.addInitScript(() => {
          localStorage.setItem('snowrecon_view_v1','slides');
          document.addEventListener('DOMContentLoaded',()=>L.Map.addInitHook(function(){
            if(this.getContainer().id==='snowMap') window.startMap=this;
          }));
          document.addEventListener('load', e => {
            if (e.target.matches?.('#snowMap img.leaflet-tile')) window.firstTile ??= performance.now();
          }, true);
        });
        await page.goto('https://land.test/index.html#'+hash,{waitUntil:'domcontentloaded',timeout:120000});
        await page.locator('#snowLayers').waitFor();
        const expected = fallback ? countries : [views.snowrecon.path];
        assert.deepEqual(requests.slice().sort(),expected.slice().sort());
        await page.waitForFunction(()=>window.firstTile);
        const bytes = requests.reduce((n,p)=>n+fs.statSync(path.join(root,p)).size,0);
        console.log('#'+hash, fallback?'before':'after', '412px',bytes,'listing bytes',
          Math.round(await page.evaluate(()=>window.firstTile)),'ms to first tile');
        if (!fallback) {
          await page.locator('#snowLayers').tap();
          await page.locator('#snowLayerDone').tap();
          await page.locator('#snowNotes').fill('startup check');
          await page.locator('#snowPinBtn').tap();
          await page.locator('#snowPinBtn[aria-pressed=true]').waitFor();
          assert.equal(await page.locator('#snowNotes').inputValue(),'startup check');
          for (const button of ['#triKeep','#triSkip']) {
            const id = await page.evaluate(()=>window.startMap._snowRow.snowrecon_id);
            await page.locator(button).tap();
            await page.waitForFunction(old=>window.startMap._snowRow.snowrecon_id!==old,id);
          }
        }
      } finally { await page.close(); }
    }
  }
}

async function check() {
  const browser = await chromium.launch({channel:'chrome', headless:true});
  try {
    const page = await browser.newPage({viewport:{width:412,height:880}, hasTouch:true});
    page.setDefaultNavigationTimeout(120000);
    page.on('console',msg=>{
      if(msg.type()==='error' && !msg.text().startsWith('Failed to load resource')) errors.push(msg.text());
    });
    let terrainLoads = 0;
    const terrain = [], routes = [], tbars = [], geo = new Map(), errors = [];
    page.on('request', r => {
      if (r.url().endsWith('/snowrecon_terrain.geojson')) terrainLoads++;
      if (r.url().includes('/snowrecon_tbar/')) tbars.push(new URL(r.url()).pathname);
      if (r.url().includes('/snowrecon_routes/')) routes.push(new URL(r.url()).pathname);
    });
    page.on('pageerror', e => errors.push(e.message));
    page.on('response', r => {
      if (r.url().includes('/snowrecon_terrain/')) terrain.push(r);
      if (r.url().endsWith('.geojson')) geo.set(new URL(r.url()).pathname, r.status());
    });
    const root = path.resolve('docs');
    await require('../tests/honshu_edge_browser.cjs')(browser);
    await require('../tests/mtid_gaps_browser.cjs')(browser);
    await require('../tests/mtid_gaps_browser.cjs')(browser, 'mtidwy-assemblies');
    await require('../tests/mtid_gaps_browser.cjs')(browser, 'idwy-assemblies-2');
    await require('../tests/mtid_gaps_browser.cjs')(browser, 'idwy-assemblies-3');
    await require('../tests/mtid_gaps_browser.cjs')(browser, 'idwy-assemblies-3', 1280);
    await require('../tests/mtid_gaps_browser.cjs')(browser, 'idwy-newsites');
    await require('../tests/mtid_gaps_browser.cjs')(browser, 'idwy-newsites', 1280);
    await checkRankoshi(browser,root);
    await checkNiseko(browser,root);
    await checkStartup(browser,root);
    await page.route('https://land.test/**', route => {
      const file = path.resolve(root, '.' + new URL(route.request().url()).pathname);
      return file.startsWith(root + path.sep) && fs.existsSync(file)
        ? route.fulfill({path:file}) : route.fulfill({status:404});
    });
    await page.addInitScript(() => localStorage.setItem('snowrecon_view_v1', 'slides'));
    await page.addInitScript(() => {
      document.addEventListener('DOMContentLoaded', () => {
        L.Map.addInitHook(function(){ if(this.getContainer().id==='snowMap') window.testMap=this; });
      });
    });
    const paintedSlope = () => page.waitForFunction(() => Array.from(document.querySelectorAll('#snowMap canvas')).some(c => {
        const d=c.getContext('2d').getImageData(0,0,256,256).data;
        for(let i=0;i<d.length;i+=4) if(d[i]===158 && d[i+2]===255 && d[i+3]>0) return true;
        return false;
      }), null, {polling:400});
    const audit = JSON.parse(fs.readFileSync(path.resolve('data/snowrecon_handoff_audit.json'))).plots;
    const shots = process.env.HANDOFF_SHOTS || path.join(require('node:os').tmpdir(),'snowrecon-handoff');
    fs.mkdirSync(shots,{recursive:true});
    const checkConsole = msg => {
      if (msg.type()==='error' && msg.text().startsWith('Failed to load resource'))
        errors.push(msg.location().url + ' ' + msg.text());
    };
    page.on('console',checkConsole);
    for (const [id, report] of Object.entries(audit)) {
      const tab = ({graded:'returns','kamikawa-v2':'returns','base+skithrough':'bst'})[report.lane] || report.lane;
      const url = `https://land.test/index.html?plot=${id}#snowrecon-${tab}`;
      await page.goto(url,{waitUntil:'domcontentloaded'});
      await page.waitForFunction(pid=>window.testMap?._snowRow?.snowrecon_id===pid,id);
      assert((await page.locator('.snow-audit').textContent()).includes(report.status));
      if(tab==='hokkaido-batch'){
        const verdict=await page.locator('#snowVerdict').innerText();
        assert.match(verdict,/unverified \(snow hold\)/);
        assert.doesNotMatch(verdict,/Floor ✓|6 gates verified/);
      }
      const plot = page.locator('#snowMap path[stroke="#ffffff"][stroke-width="3"]').first();
      await plot.waitFor();
      assert(await plot.evaluate(el=>el.getTotalLength()>0 && el.getAttribute('stroke-opacity')!=='0'));
      await waitForJapanOutlines(page);
      assert.equal(geo.get('/snowrecon_neighbors/'+id+'.geojson'),200);
      await paintedSlope();
      await page.locator('#snowMap').evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
      await page.waitForFunction(()=>document.querySelector('#snowMap img.leaflet-tile-loaded'));
      await page.screenshot({path:path.join(shots,id+'.png')});
      assert.deepEqual(errors,[]);
      console.log(id,'412px white plot + neighbors, purple slope, audit chip, no console errors');
    }
    page.off('console',checkConsole);
    await page.evaluate(()=>localStorage.clear());
    // Let Chrome commit scrolling and layout before the next touch on the fixed footer.
    const tapPass = async () => {
      await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
      await page.locator('#triSkip').tap();
    };
    for(const [width,height] of [[375,812],[412,880]]){
      await page.setViewportSize({width,height});
      for(const hash of ['snowrecon','snowrecon-us','snowrecon-or-id','snowrecon-west-us','snowrecon-resort-belt']){
        await page.goto('https://land.test/index.html?layout='+width+hash+'#'+hash,{waitUntil:'domcontentloaded'});
        await page.waitForSelector('#snowMap.leaflet-container');
        const top=await page.locator('#snowMap').evaluate(map=>{
          const body=map.closest('.snow-body'), strip=document.querySelector('#snowVerdict');
          if(strip.scrollWidth>strip.clientWidth || body.scrollWidth>body.clientWidth ||
             map.getBoundingClientRect().top>=body.getBoundingClientRect().bottom) return Infinity;
          return map.getBoundingClientRect().top-map.closest('.triage-card').getBoundingClientRect().top;
        });
        console.log(width+'×'+height, hash, 'map top',Math.round(top),'px');
        assert.ok(top>=0 && top<=812);
        assert.equal(await page.locator('.snow-section[open]').count(),0);
        assert.equal(await page.locator('.snow-top #snowFilters').count(),1);
        assert.equal(await page.locator('#snowVerdict [data-result]').count(),6);
        await page.locator('#snowVerdict').tap();
        await page.locator('#snow-section-checklist[open] .snow-checks').waitFor();
        await page.locator('#snow-section-checklist > summary').tap();
        await page.locator('#snow-section-terrain > summary').tap();
        await page.waitForFunction(()=>JSON.parse(localStorage.snowrecon_sections_v1||'{}').terrain);
        const previous=await page.locator('.snow-progress').innerText();
        await tapPass();
        await page.waitForFunction(old=>document.querySelector('.snow-progress').innerText!==old,previous);
        assert.deepEqual(await page.locator('.snow-section[open]').evaluateAll(els=>els.map(el=>el.dataset.section)),['terrain']);
        if(hash==='snowrecon'){
          await page.reload({waitUntil:'domcontentloaded'});
          await page.locator('#snow-section-terrain[open]').waitFor();
          await page.goto('https://land.test/index.html?linked='+width+'#snowrecon?open=access,snow',{waitUntil:'domcontentloaded'});
          await page.locator('#snowMap.leaflet-container').waitFor();
          assert.deepEqual(await page.locator('.snow-section[open]').evaluateAll(els=>els.map(el=>el.dataset.section)),['snow','access']);
          await page.locator('#snow-section-snow > summary').tap();
          await page.waitForFunction(()=>location.hash.endsWith('&open=access'));
          await page.locator('#snowViewSlides').tap();
          await page.locator('#triPhoto').waitFor();
          await page.locator('#snowViewMap').tap();
          await page.locator('#snowMap.leaflet-container').waitFor();
          assert.equal(await page.locator('#snow-section-access').evaluate(el=>el.open),true);
        }
        await page.evaluate(()=>localStorage.clear());
      }
    }
    // Exercise the remaining evidence and comparison checks with sections expanded.
    await page.addInitScript(()=>localStorage.setItem('snowrecon_sections_v1', JSON.stringify({
      checklist:true,snow:true,terrain:true,access:true,lift:true,forest:true,notes:true
    })));
    terrain.length = routes.length = tbars.length = 0;
    geo.clear();
    for (const [width,height] of [[375,812],[412,880]]) {
      await page.setViewportSize({width,height});
      await page.goto('https://land.test/index.html?mobile='+width+'#snowrecon-rankoshi',{waitUntil:'domcontentloaded'});
      await page.waitForSelector('#snowSlope[aria-pressed=true]',{state:'attached'});
      const toolbar = page.locator('.snow-toolbar');
      assert.ok(await toolbar.evaluate(bar => {
        const buttons = [...bar.querySelectorAll('button')];
        return buttons.length === 4 && buttons.every(b => b.offsetTop === buttons[0].offsetTop && b.scrollWidth <= b.clientWidth) &&
          bar.scrollWidth <= bar.clientWidth && document.documentElement.scrollWidth <= innerWidth;
      }));
      assert.equal(await page.locator('#snowSat').isChecked(),true);
      assert.equal(await page.locator('.snow-layer[aria-pressed=true]').count(),1);
      assert.equal(await page.locator('#snowLifts').count(),0);
      const capture = async (el,name) => {
        if (process.env.SNOW_SCREENSHOTS) await el.screenshot({path:path.join(process.env.SNOW_SCREENSHOTS,name+width+'.png')});
      };
      await capture(toolbar,'after');
      await page.locator('#snowLayers').tap();
      await page.locator('[data-preset=clean]').tap();
      assert.equal(await page.locator('.snow-layer[aria-pressed=true]').count(),0);
      await waitForJapanOutlines(page);
      await page.locator('[data-preset=custom]').tap();
      assert.equal(await page.locator('#snowSlope').getAttribute('aria-pressed'),'true');
      await page.locator('[data-preset=planner]').tap();
      async function plannerDrawn() {
        for (const selector of ['.snow-steepness canvas','.leaflet-snowLines-pane path','.leaflet-snowRoute-pane path','.leaflet-snowTbar-pane path']) {
          await page.waitForSelector('#snowMap '+selector,{state:'attached',timeout:10000});
        }
        await paintedSlope();
        assert.equal(await page.locator('.snow-layer[aria-pressed=true]').count(),4);
        assert.equal(await page.locator('[data-preset=planner]').getAttribute('aria-pressed'),'true');
        assert.match(await page.locator('#snowLegend').innerText(),/Cat ≤25°/);
      }
      await plannerDrawn();
      await capture(page.locator('#snowLayerPanel'),'panel');
      await page.locator('#snowLayerDone').tap();
      await page.locator('#snowMapStage').scrollIntoViewIfNeeded();
      await page.waitForSelector('#snowMap .leaflet-tile-loaded');
      await capture(page.locator('#snowMapStage'),'map');
      await tapPass();
      await page.waitForFunction(()=>window.testMap._snowRow.snowrecon_id!=='RN-01');
      const next = await page.evaluate(()=>window.testMap._snowRow.snowrecon_id);
      console.log('Next plot',next);
      await plannerDrawn();
      for (const id of ['RN-01',next]) {
        assert.equal(terrain.filter(r=>r.url().endsWith('/'+id+'.geojson')).length,1);
        assert.equal(routes.filter(r=>r.endsWith('/'+id+'.json')).length,1);
        assert.equal(tbars.filter(r=>r.endsWith('/'+id+'.geojson')).length,1);
      }
      await page.reload({waitUntil:'domcontentloaded'});
      await plannerDrawn();
      await page.locator('#snowPinBtn').tap();
      await page.locator('#snowMap').tap({position:{x:170,y:121}});
      await page.locator('.snow-pin-input').waitFor();
      await page.goto('https://land.test/index.html?shared='+width+'#snowrecon-rankoshi?layers=lines,route,tbar',{waitUntil:'domcontentloaded'});
      await page.waitForSelector('#snowRoute[aria-pressed=true]',{state:'attached'});
      assert.equal(await page.locator('#snowSlope').getAttribute('aria-pressed'),'false');
      assert.equal(await page.evaluate(()=>JSON.parse(localStorage.snowrecon_layers_v1).preset),'planner');
      console.log(width+'×'+height,'one row, Planner draws 4 overlays, 1 shard per Lines/route/T-bar per plot, Pass, reload, pin and hash override verified');
      await page.evaluate(()=>localStorage.clear());
      terrain.length = routes.length = tbars.length = 0;
      geo.clear();
    }
    await page.goto('https://land.test/index.html#snowrecon-rankoshi', {waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowMap.leaflet-container', {timeout:120000});
    assert.equal(await page.locator('#snowRegionTab').inputValue(), 'rankoshi');
    async function toggleLayer(button, desired) {
      await button.waitFor({state:'attached'});
      if (desired !== undefined && await button.getAttribute('aria-pressed') === String(desired)) return;
      await page.locator('#snowLayers').click();
      await button.click();
      await page.locator('#snowLayerDone').click();
    }
    const tbar = page.locator('#snowTbar');
    await tbar.waitFor({state:'attached'});
    assert.deepEqual(tbars, []);
    await toggleLayer(tbar);
    const alignment = page.locator('#snowMap .leaflet-snowTbar-pane path[stroke="#ffffff"]');
    await alignment.waitFor();
    assert.equal(await alignment.evaluate(el => el.closest('.leaflet-snowTbar-pane').style.zIndex), '420');
    await toggleLayer(tbar);
    await alignment.waitFor({state:'detached'});
    assert.deepEqual(tbars, ['/snowrecon_tbar/RN-01.geojson']);
    assert.match(await page.locator('.snow-tbar').innerText(), /T-bar line .*avg .*cross/);
    console.log('First T-bar tap, 1 shard, pane 420, removed on toggle');
    const route = page.locator('#snowRoutes button').first();
    await route.waitFor();
    assert.deepEqual(routes, []);
    assert.match(await page.locator('#snowRoutes').innerText(), /3\.517 km · max 24\.71° · 50\.9 m\/km/);
    await route.click();
    const trace = page.locator('#snowMap path[stroke="#facc15"][stroke-dasharray]');
    await trace.waitFor();
    assert.deepEqual(routes, ['/snowrecon_routes/RN-01.json']);
    await route.click();
    await trace.waitFor({state:'detached'});
    const tracked = page.locator('#snowRoutes button').last();
    assert.match(await tracked.innerText(), /Tracked SxS/);
    await tracked.click();
    await trace.waitFor();
    await tracked.click();
    await trace.waitFor({state:'detached'});
    assert.equal(routes.length, 1);
    await page.locator('#snowFit').click();
    await page.waitForFunction(() => !window.testMap._animatingZoom);
    const zoom = () => page.evaluate(() => window.testMap.getZoom());
    const client = await page.context().newCDPSession(page);
    const waitZoom = async (level, direction) => {
      await page.waitForFunction(([z,d]) => (window.testMap.getZoom()-z)*d>0, [level,direction]);
      await page.waitForFunction(() => !window.testMap._animatingZoom);
    };
    for (const [tab,id] of [['rankoshi','RN-01'],['orid','ORID-005'],['ruby','RUBY-001'],['japan','B3-01']]) {
      if (tab !== 'rankoshi') await selectRegion(page,tab);
      await page.waitForSelector('#snowMap path[stroke="#22d3ee"]');
      if(tab==='orid'||tab==='ruby') await waitForWhiteParcelRings(page);
      else await waitForJapanOutlines(page);
      assert.equal(await page.locator('#snowSlope').getAttribute('aria-pressed'), 'true');
      await paintedSlope();
      const lines = page.locator('#snowLines');
      if (tab==='rankoshi') {
        assert.equal(await lines.getAttribute('aria-pressed'), 'false');
        assert.equal(terrain.length, 0);
        await toggleLayer(lines);
      }
      const green = page.locator('#snowMap path[fill="#16d766"]');
      await green.first().waitFor();
      if (tab==='rankoshi') {
        assert.equal(terrainLoads, 0);
        assert.equal(terrain.length, 1);
        assert.equal(new URL(terrain[0].url()).pathname, '/snowrecon_terrain/RN-01.geojson');
        const bytes = (await terrain[0].body()).length;
        assert.ok(bytes < 100000);
        console.log('First Lines tap', bytes, 'bytes, 1 shard, 0 monolith requests');
      }
      assert.equal(await green.first().evaluate(el => el.closest('.leaflet-snowLines-pane').style.zIndex), '410');
      assert.equal(await lines.getAttribute('aria-pressed'), 'true');
      assert.match(await page.locator('#snowTerrain').innerText(), /15–25°: .*return .* m · >35°/);
      await toggleLayer(page.locator('#snowSlope'));
      await green.first().waitFor();
      await toggleLayer(lines);
      assert.equal(await green.count(), 0);
      await toggleLayer(page.locator('#snowSlope'));
      await toggleLayer(lines);
      await green.first().waitFor();
      assert.equal(terrain.filter(r => r.url().endsWith('/'+id+'.geojson')).length, 1);
      await page.locator('#snowMap').scrollIntoViewIfNeeded();
      const frame=await page.locator('#snowMap').boundingBox();
      const x=frame.x+frame.width/2, y=frame.y+frame.height/2;
      if (tab==='rankoshi') {
        const start=await zoom();
        await page.locator('#snowMap .leaflet-control-zoom-in').click();
        await waitZoom(start,1);
        await page.locator('#snowMap .leaflet-control-zoom-out').click();
        await waitZoom(start+1,-1);
        await page.mouse.move(x,y);
        await page.mouse.wheel(0,-90);
        await waitZoom(start,1);
        const before=await zoom();
        const touch = (type,r) => client.send('Input.dispatchTouchEvent', {
          type, touchPoints:r?[{x:x-r,y,id:1},{x:x+r,y,id:2}]:[]
        });
        await touch('touchStart',30);
        for (const r of [38,50,65,80]) await touch('touchMove',r);
        await touch('touchEnd');
        await waitZoom(before,1);
      }
      assert.equal(geo.get('/snowrecon_neighbors/'+id+'.geojson'),200);
      if (tab==='orid' || tab==='ruby') {
        assert.match(await page.locator('.snow-capacity').innerText(), /Terrain capacity [0-9.]+ days [✓✗]/);
      }
      if (tab==='orid') assert.match(await page.locator('.snow-metrics:not(#mtwyAudit)').innerText(), /V2 estimate 82\.49/);
      if (tab==='ruby') assert.match(await page.locator('.snow-metrics:not(#mtwyAudit)').innerText(), /V2 estimate/);
      assert.equal(await page.locator('#snowNotes').inputValue(),'');
      await page.locator('#snowNotes').fill('note '+id);
      const neighbor = page.locator('#snowMap path.map-neighbor.leaflet-interactive').first();
      await page.locator('#snowPinBtn').click();
      if (tab==='orid') assert.equal(await neighbor.evaluate(el=>getComputedStyle(el).pointerEvents),'none');
      await page.locator('#snowMap').click({position:{x:171,y:120},force:true});
      await page.locator('.snow-pin-input').fill('pin '+id);
      if (tab==='orid') assert.notEqual(await neighbor.evaluate(el=>getComputedStyle(el).pointerEvents),'none');
      await page.locator('.snow-pin-save').click();
      await page.waitForFunction(id => {
        const d=SnowReconMap.exportObject().plots[id];
        return d?.note==='note '+id && d.pins[0]?.text==='pin '+id;
      },id);
      console.log('Verified',id);
    }
    await selectRegion(page,'orid');
    await page.waitForSelector('#snowMap .snow-pin');
    assert.equal(await page.locator('#snowNotes').inputValue(),'note ORID-005');
    for (const [hash,id] of [['ruby','RUBY-001'],['or-id','ORID-005']]) {
      await page.goto('https://land.test/index.html?deck='+hash+'#snowrecon-'+hash, {waitUntil:'domcontentloaded'});
      await page.waitForSelector('#snowMap .snow-pin');
      assert.equal(await page.locator('#snowNotes').inputValue(),'note '+id);
      assert.match(await page.locator('.snow-public-land').innerText(), /PAD-US 4\.0/);
      assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,id),'pin '+id);
    }
    assert.equal(geo.get('/snowrecon_plots.geojson'),200);
    assert.equal(geo.get('/snowrecon_parcels.geojson'),200);
    assert.deepEqual([...geo].filter(([,status]) => status!==200),[]);
    await page.locator('#triKeep').click();
    await selectRegion(page,'ruby');
    await page.locator('#triKeep').click();
    for (const reload of [false,true]) {
      if (reload) {
        await page.evaluate(() => { location.hash = 'snowrecon'; });
        await page.reload({waitUntil:'domcontentloaded'});
        await page.waitForSelector('#snowRegionTab[data-current="ruby"]', {timeout:120000});
      }
      await page.keyboard.press('Escape');
      if (!reload) await page.locator('#mMore').click();
      await page.locator('#slChip').click({timeout:150000});
      const body = page.locator('#shortlistBody');
      await body.getByText(/2 picked/).waitFor();
      assert.doesNotMatch(await body.innerText(), /Unavailable/);
      for (const id of ['ORID-005','RUBY-001']) {
        assert.equal(await body.locator('.sl-picks [data-detail$="'+id+'"]').count(), 1);
      }
    }
    console.log('Verified western Keeps, shortlist and remembered Ruby tab after reload');
    await page.goto('https://land.test/index.html?plot=ORID-001#snowrecon-or-id', {waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowMap path[stroke="#22d3ee"]');
    assert.match(await page.locator('.snow-progress').innerText(), /20 of 40/);
    assert.match(await page.locator('.snow-metrics:not(#mtwyAudit)').innerText(), /V2 unranked/);
    assert.match(await page.locator('.snow-flag').first().innerText(), /1,700 m · Listed last/);
    assert.match(await page.locator('.snow-floor-ref').innerText(), /Floor suspect: McCall .*mapped lift bases/);
    assert.match(await page.locator('.snow-floor').innerText(), /Region floor 1,700 ± 40 m .*McCall.*fail/);
    console.log('Verified direct access to deferred McCall plot ORID-001');
    await page.goto('https://land.test/index.html#snowrecon-furano', {waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowRegionTab[data-current="snowrecon-furano"]', {timeout:120000});
    await page.waitForSelector('#snowMap path[stroke="#22d3ee"]');
    await page.waitForSelector('#snowRoutes button');
    console.log('Verified Furano map and route controls');
    await selectRegion(page,'japan');
    await page.goto('https://land.test/index.html?plot=HR1-01#snowrecon', {waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowMap path[stroke="#22d3ee"]');
    await toggleLayer(page.locator('#snowLines'), true);
    await page.waitForSelector('#snowMap path[fill="#8020dc"]', {state:'attached'});
    assert.equal(geo.get('/snowrecon_terrain/HR1-01.geojson'),200);
    console.log('Verified gzip terrain on HR1-01');
    // This full lot is within 10% but outside the old 1% fallback.
    await page.goto('https://land.test/index.html?plot=W1-03#snowrecon', {waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowMap path[stroke="#22d3ee"]', {timeout:120000});
    await waitForJapanOutlines(page);
    assert.equal(geo.get('/snowrecon_neighbors/W1-03.geojson'),200);
    console.log('Verified W1-03 parcel and neighbor lines');
    await toggleLayer(page.locator('#snowLines'), true);
    // At fit zoom this narrow 102 m strip can be a single screen pixel wide.
    await page.waitForSelector('#snowMap path[fill="#8020dc"]', {state:'attached'});
    assert.match(await page.locator('#snowTerrain').innerText(), /sustained/);
    await page.goto('https://land.test/index.html#snowrecon-ruby', {waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowRegionTab[data-current="ruby"]');
    await page.waitForSelector('#snowMap path[stroke="#22d3ee"]');
    await toggleLayer(page.locator('#snowLines'), true);
    await page.waitForSelector('#snowMap path[fill="#16d766"]');
    assert.equal(terrainLoads, 0);
    console.log('Verified sustained and return overlays, direct Ruby hash');
    await page.setViewportSize({width:375,height:850});
    await page.goto('https://land.test/index.html?plot=ORID-001#snowrecon-or-id?req=floor',{waitUntil:'domcontentloaded'});
    await page.getByText('Linked plot outside filters').waitFor();
    assert.match(await page.locator('#snowFilters > summary').innerText(),/· 0 of 40/);
    await page.locator('#snowFilters > summary').click();
    await page.locator('[data-check="jp_view"]').click();
    await page.getByText(/No plots match/).waitFor();
    await page.locator('#snowReset').click();
    await page.locator('[data-check="floor"]').click();
    assert.match(await page.locator('#snowFilters > summary').innerText(),/· 0 of 40/);
    await page.goto('https://land.test/index.html?deck=stored#snowrecon-or-id',{waitUntil:'domcontentloaded'});
    await page.getByText(/· 0 of 40 plots/).waitFor();
    for(const hash of ['snowrecon','snowrecon-us','snowrecon-or-id','snowrecon-west-us','snowrecon-nevada','snowrecon-ruby','snowrecon-furano','snowrecon-honshu']){
      await page.evaluate(()=>{
        localStorage.setItem('snowrecon_tab_v1','japan');
        localStorage.removeItem('snowrecon_compare_v1');
      });
      await page.goto('https://land.test/index.html?deck='+hash+'#'+hash+'?sort=rank',{waitUntil:'domcontentloaded'});
      await page.locator('#snowFilters > summary').click();
      if(['snowrecon','snowrecon-us'].includes(hash)){
        const floor=page.locator('[data-check="floor"]');
        await floor.click();
        if(hash==='snowrecon'){
          await page.locator('.snow-floor').filter({hasText:/Snow line ✓ .*mesh normal max depth.*G02-12.*pass/}).waitFor();
        } else await page.getByText(/No plots match/).waitFor();
        await floor.click();
        await page.locator('.snow-floor').waitFor();
        assert.equal(await floor.getAttribute('data-mode'),'2');
        await floor.click();
      }
      const checkKey=hash==='snowrecon-honshu'?'lift':'road';
      for(const key of [checkKey,'jp_view']){
        const chip=page.locator('[data-check="'+key+'"]');
        await chip.click();
        await chip.click();
        assert.equal(await chip.getAttribute('data-mode'),'2');
      }
      assert.ok(page.url().includes('allow='+checkKey+',jp_view'));
      if(hash==='snowrecon-honshu'){
        // Exercise the disused lifts on HON-010 independently of display order.
        for(let i=0;i<4 && !(await page.locator('.snow-progress').innerText()).includes('HON-010');i++)
          await page.locator('#snowNext').click();
        assert.match(await page.locator('.snow-progress').innerText(),/HON-010/);
      }
      assert.ok(await page.locator('.snow-chips').evaluate(el=>el.lastElementChild.offsetTop>el.firstElementChild.offsetTop));
      await page.locator('#snowAdd').click();
      await page.locator('#snowNext').click();
      await page.locator('#snowAdd').click();
      assert.equal(await page.locator('[data-map]').count(),2);
      assert.ok(await page.locator('.snow-scroll').evaluate(el=>{
        el.scrollLeft=20;
        return el.scrollLeft>0 && document.documentElement.scrollWidth<=375 &&
          el.closest('.snow-body').scrollWidth<=el.closest('.snow-body').clientWidth;
      }));
      if(hash==='snowrecon-or-id'){
        await page.locator('#snowNext').click();
        await page.locator('#snowAdd').click();
        await page.reload({waitUntil:'domcontentloaded'});
        await page.locator('#snowCompare summary').click();
        assert.equal(await page.locator('[data-map]').count(),3);
        assert.equal(await page.locator('[data-check="road"]').getAttribute('data-mode'),'2');
        for(const width of [1280,375]){
          await page.setViewportSize({width,height:850});
          for(const parent of ['.snow-metrics:not(#mtwyAudit)','#snowCompare']){
            const assumptions=page.locator(parent+' .snow-assumptions');
            await assumptions.waitFor();
            assert.deepEqual(await assumptions.locator('span').allTextContents(),
              ['Assumes 12 riders','6 laps per rider per day','8 m track width','50% usable terrain']);
            assert.ok(await assumptions.evaluate(el=>{
              const body=el.closest('.snow-body');
              return el.scrollWidth<=el.clientWidth && body.scrollWidth<=body.clientWidth &&
                Array.from(el.children).every(item=>item.offsetWidth<=el.clientWidth);
            }),parent+' assumptions overflow at '+width);
          }
        }
        if(process.env.SNOW_SCREENSHOTS){
          await page.setViewportSize({width:900,height:1500});
          await page.locator('#snowFilters > summary').click();
          for(const [name,selector] of [['filters','#snowFilters'],['checklist','#snowPlanner .snow-checks'],['compare','#snowCompare']]){
            await page.locator(selector).screenshot({path:path.join(process.env.SNOW_SCREENSHOTS,name+'.png')});
          }
          await page.setViewportSize({width:375,height:850});
        }
      }
      const first=await page.locator('[data-map="0"]').innerText();
      if(fs.existsSync(path.join(root,'snowrecon_routes.json'))){
        const route=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_routes.json')))[first]?.cat;
        if(route?.feasible){
          assert.equal(await page.locator('#snowCompare tbody tr').filter({hasText:'Cat (km)'}).locator('td').first().innerText(),String(route.cat_route_km));
        }
      }
      await page.locator('[data-map="0"]').click();
      await page.waitForFunction(id=>window.testMap._snowRow.snowrecon_id===id,first);
      if(hash==='snowrecon-honshu'){
        const hon=await page.evaluate(()=>window.testMap._snowRow);
        assert.equal(hon.top_m,2036);
        assert.deepEqual(hon.jp_bonus,{base_clear:hon.jp_base,skithru:hon.jp_skithru,resort_view:null});
        assert.equal(await page.locator('.snow-japan').count(),0);
        assert.match(await page.locator('.snow-body').innerText(),/Prefectural forest unverified/);
        assert.equal(geo.has('/snowrecon_lifts/'+first+'.geojson'),false);
        await toggleLayer(page.locator('#snowLifts'));
        const lift=page.locator('#snowMap path[stroke="#ffffff"][stroke-dasharray="6 5"]');
        await lift.first().waitFor();
        assert.equal(geo.get('/snowrecon_lifts/'+first+'.geojson'),200);
        await toggleLayer(page.locator('#snowLifts'));
        await lift.first().waitFor({state:'detached'});
        await toggleLayer(page.locator('#snowLines'), true);
        await page.waitForSelector('#snowMap path[fill="#16d766"]',{state:'attached'});
        await page.locator('#snowRoutes button').first().click();
        await trace.waitFor();
        await page.locator('#snowNotes').fill('Honshu trial');
        await page.locator('#snowPinBtn').click();
        await page.locator('#snowMap').click({position:{x:171,y:120},force:true});
        await page.locator('.snow-pin-input').fill('Honshu pin');
        await page.locator('.snow-pin-save').click();
        await page.locator('#snowNext').click();
        await page.locator('#snowCompare summary').click();
        await page.locator('[data-map="0"]').click();
        await page.waitForSelector('#snowMap .snow-pin');
        await page.waitForFunction(()=>document.querySelector('#snowNotes')?.value==='Honshu trial');
      }
      if(hash==='snowrecon-nevada'){
        const paths = page.locator('#snowMap path.nevada-member[stroke="#ffffff"][stroke-width="1.35"]');
        await paths.first().waitFor();
        const current = await page.evaluate(()=>window.testMap._snowRow.nevada);
        assert.equal(await paths.count(), current.parcel.split(' + ').length);
        const legend = await page.locator('#snowLegend').textContent();
        assert.match(legend,/Parcels/);
        assert.doesNotMatch(legend,/\bPlot\b/);
      }else if(hash==='snowrecon-west-us'){
        // This deck ships the cadastral plot inline, without neighboring linework.
        await page.waitForSelector('#snowMap path[stroke="#22d3ee"][stroke-width="3"]');
        assert.match(await page.locator('.snow-metrics:not(#mtwyAudit)').last().textContent(),/Pilot estimates/);
      }else if(['snowrecon-us','snowrecon-or-id','snowrecon-ruby'].includes(hash)) await waitForWhiteParcelRings(page);
      else await waitForJapanOutlines(page);
      await page.waitForFunction(()=>Array.from(document.querySelectorAll('#snowMap canvas')).some(c=>{
        const d=c.getContext('2d').getImageData(0,0,256,256).data;
        for(let i=0;i<d.length;i+=4) if(d[i]===158 && d[i+2]===255 && d[i+3]>0) return true;
        return false;
      }),null,{polling:400});
      console.log('Verified 375px filters, compare and map',hash);
    }
    // The bare #snowrecon route restores the previous tab, here Honshu.
    await page.evaluate(()=>localStorage.setItem('snowrecon_tab_v1','japan'));
    for(const hash of ['snowrecon','snowrecon-rankoshi','snowrecon-furano','snowrecon-north44','snowrecon-multiparcel']){
      await page.goto('https://land.test/index.html?gate='+hash+'#'+hash+'?sort=rank',{waitUntil:'domcontentloaded'});
      await waitForJapanOutlines(page);
      await page.waitForFunction(()=>Array.from(document.querySelectorAll('#snowMap canvas')).some(c=>{
        const d=c.getContext('2d').getImageData(0,0,256,256).data;
        for(let i=0;i<d.length;i+=4) if(d[i]===158 && d[i+2]===255 && d[i+3]>0) return true;
        return false;
      }),null,{polling:400});
      assert.match(await page.locator('.snow-japan').innerText(), /国有 .*保安|Base clear ✗ .*道有林 not needed/);
      await page.locator('.snow-floor').waitFor();
      console.log('Verified Japan evidence, snow line, outlines and steepness',hash);
    }
    await page.setViewportSize({width:375,height:812});
    for(const id of ['HON-005','HON-028','HON-033']){
      await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-honshu',{waitUntil:'domcontentloaded'});
      await page.waitForFunction(id=>window.testMap?._snowRow?.snowrecon_id===id,id);
      const parcels=page.locator(`a[href="snowrecon_honshu_swarm_a.html#${id}"]`).first();
      assert.ok(await parcels.isVisible(),id+' parcel map link');
      const hold=page.locator('.iwate-hold').first();
      assert.match(await hold.innerText(),id==='HON-033'?/outside Iwate/:/56.4% matched/);
      assert.ok(await hold.evaluate(el=>el.getBoundingClientRect().right<=375));
      if(id!=='HON-033'){
        await toggleLayer(page.locator('#snowForestCheck'),true);
        await page.waitForSelector('#snowMap path[stroke="#38dec6"]',{state:'attached'});
        await page.waitForSelector('#snowMap path[stroke="#ff875e"]',{state:'attached'});
      }
      if(process.env.IWATE_SHOTS){
        await page.locator('#snowMap').scrollIntoViewIfNeeded();
        await page.waitForTimeout(3500);
        await page.screenshot({path:path.join(process.env.IWATE_SHOTS,id+'.png')});
      }
    }
    console.log('Verified Morioka-area registry holds and A13 layers at 375px');
    for(const [id,tab,zone] of [['FN-02','furano',true],['IB1-02','japan',false]]){
      await page.goto(`https://land.test/index.html?plot=${id}#snowrecon-${tab}?sort=rank`,{waitUntil:'domcontentloaded'});
      await page.waitForFunction(id=>window.testMap?._snowRow?.snowrecon_id===id,id);
      const chip=await page.locator('.snow-permits').innerText();
      assert.match(chip,/standard.*林地開発許可/s);
      assert.equal(chip.includes('農振除外'),zone);
      assert.equal(chip.includes('boundary sliver'),!zone);
      assert.match(await page.locator('#snowPlanner .snow-checks').innerText(),/\? Permits \(permit\)/);
      console.log('Verified forest permit and agricultural-zone status',id);
    }
    for(const [id,pct] of [['E01-04',23],['W1-05',4],['HR1-08',3]]){
      await page.goto(`https://land.test/index.html?plot=${id}#snowrecon-japan?sort=rank`,{waitUntil:'domcontentloaded'});
      await page.waitForFunction(id=>window.testMap?._snowRow?.snowrecon_id===id,id);
      assert.ok((await page.locator('.snow-japan').innerText()).includes(`Base clear ✗ (保安 ${pct}%) · 道有林 not needed`));
      assert.match(await page.locator('#snowPlanner .snow-checks').innerText(),/✗ Base clear/);
      if(id==='E01-04'){
        await page.locator('#snowLayers').click();
        const a13=page.locator('#snowA13');
        assert.equal(await a13.getAttribute('aria-pressed'),'false');
        await a13.click();
        await page.waitForSelector('#snowMap path[fill="url(#snowForestHatch)"]',{state:'attached'});
        await a13.click();
        await page.waitForSelector('#snowMap path[fill="url(#snowForestHatch)"]',{state:'detached'});
        console.log('Verified optional A13 forest hatching');
      }
      console.log('Verified forest block and checklist',id);
    }
    for(const [id,expected] of [
      ['NT3-08',/Base 296 m \(DEM minimum in outline\).*903 ± 162 m .*Iwate.*fail/],
      ['NT1-12',/Base 694 m \(DEM minimum in outline\).*903 ± 162 m .*Iwate.*fail/],
      ['NT2-05v',/Base 513 m \(route point, unverified proxy\).*Iwate.*fail/],
    ]){
      await page.evaluate(()=>localStorage.setItem('snowrecon_tab_v1','japan'));
      await page.goto('https://land.test/index.html?plot='+id+'#snowrecon?sort=rank',{waitUntil:'domcontentloaded'});
      await page.waitForFunction(id=>window.testMap?._snowRow?.snowrecon_id===id,id);
      assert.match(await page.locator('.snow-floor').innerText(),expected);
      assert.match(await page.locator('.snow-floor-ref').innerText(), /Floor suspect: Iwate .*mapped lift bases/);
      console.log('Verified Iwate base source, verdict and lift reference',id);
    }
    for(const [id,tab,visible] of [['RN-04','rankoshi',true],['RN-13','rankoshi',false],
                                    ['RN-19','rankoshi',false],['MP-04','multiparcel',true]]){
      await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab+'?sort=rank',{waitUntil:'domcontentloaded'});
      await page.waitForFunction(id=>window.testMap?._snowRow?.snowrecon_id===id,id);
      const evidence=await page.locator('.snow-japan').innerText();
      assert.equal(evidence.includes('Yōtei'),visible,id);
      if(id==='RN-04') assert.match(evidence,/Base clear ✗ .*code table R3.*共和町/);
      else assert.match(evidence,/道有林 unverified · .+/);
      assert.match(evidence,/Legacy 道有林 %.*PR #31/);
      console.log('Verified Yōtei and legacy evidence',id);
    }
    await page.setViewportSize({width:1280,height:850});
    await page.goto('https://land.test/index.html?plot=RUBY-001#snowrecon-ruby?sort=rank',{waitUntil:'domcontentloaded'});
    await waitForWhiteParcelRings(page);
    assert.match(await page.locator('.snow-floor').innerText(), /Ruby, 11 SNOTEL/);
    assert.ok(await page.locator('.snow-floor').evaluate(el=>el.scrollWidth<=el.clientWidth));
    await page.waitForFunction(()=>Array.from(document.querySelectorAll('#snowMap canvas')).some(c=>{
      const pixels=c.getContext('2d').getImageData(0,0,256,256).data;
      for(let i=0;i<pixels.length;i+=4) if(pixels[i]===158 && pixels[i+2]===255 && pixels[i+3]) return true;
      return false;
    }));
    console.log('Verified desktop snow line, white outline and purple steepness');
    await page.goto('https://land.test/index.html?screen=bst#snowrecon-bst',{waitUntil:'domcontentloaded'});
    await page.locator('#snowRegionTab[data-current="bst"]').waitFor();
    if (await page.locator('[data-tab="bst"]').innerText().then(t=>t.includes('through 0'))) {
      await page.getByText(/No publishable base/).waitFor();
      const bstText=await page.locator('.snow-body').innerText();
      assert.match(bstText, /No clearing, lifts or buildings/);
      assert.match(bstText, /138 Kamikawa v2 preview cells/);
      assert.match(bstText, /美瑛町 assembly had 70\.98 m of relief/);
      assert.equal(await page.locator('a[href^="evidence/run66/"]').count(),3);
      assert.equal(await page.locator('a[href="evidence/run68/index.html"]').count(),1);
      if (await page.locator('#snowFilters:not([open])').count()) await page.locator('#snowFilters > summary').click();
      await page.locator('a[href="evidence/run70/index.html"]').click();
      await page.getByText(/LiDAR 99.5626%/).waitFor();
      await page.locator('#pick').selectOption('共和町/94');
      assert.match(await page.locator('#chip').innerText(), /120.22 m², interior/);
      assert.ok(await page.locator('#map .leaflet-overlay-pane path').count()>0);
      await page.locator('.leaflet-control-layers-selector').uncheck();
      assert.equal(await page.locator('#map .leaflet-overlay-pane path').count(),0);
      console.log('Verified gap map, edge and interior chips and layer toggle');
      console.log('Verified BST deep link, no-clear warning and three rejected examples');
    }
    await page.goto('https://land.test/index.html?screen=1#snowrecon-hokkaido-screen?sort=rank',{waitUntil:'domcontentloaded'});
    await page.getByText(/No below-70 plots/).waitFor();
    const capture=async name=>{
      if(process.env.SCREEN_EVIDENCE) await page.locator('#triageCard').screenshot({
        path:path.join(process.env.SCREEN_EVIDENCE,name+'.png')});
    };
    await capture('screen');
    const furanoCount=async()=> (await page.locator('[data-tab="snowrecon-furano"]').textContent()).match(/✓ \d+$/)[0];
    const deviceSettings=()=>page.evaluate(()=>Object.fromEntries(Object.entries(localStorage)
      .filter(([k])=>k!=='snowrecon_floor_preview_v2')));
    const beforePreview=await deviceSettings();
    assert.equal(await furanoCount(),'✓ 0');
    await page.locator('#snowFilters > summary').click();
    await page.locator('#floorPreview').check();
    assert.equal(await furanoCount(),'✓ 1');
    assert.deepEqual(await deviceSettings(),beforePreview);
    await page.locator('#floorPreview').uncheck();
    assert.equal(await furanoCount(),'✓ 0');
    assert.deepEqual(await deviceSettings(),beforePreview);
    console.log('Verified device-only floor preview, Furano 0 → 1 → 0');
    await selectRegion(page,'rankoshi');
    if (await page.locator('#snowFilters:not([open])').count()) await page.locator('#snowFilters > summary').click();
    await page.locator('#snowVerified').click();
    await page.waitForFunction(()=>window.testMap?._snowRow?.snowrecon_id==='RN-07');
    assert.match(await page.locator('.snow-floor').innerText(),/Snow line ✓ .*mesh normal max depth.*pass/);
    assert.equal(await page.locator('[data-check][data-mode="1"]').count(),6);
    assert.equal(await page.locator('#snowSort').inputValue(),'view');
    await capture('preset');
    await page.setViewportSize({width:375,height:850});
    await capture('mobile');
    await page.reload({waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>window.testMap?._snowRow?.snowrecon_id==='RN-07');
    assert.match(await page.locator('.snow-floor').innerText(),/Snow line ✓ .*mesh normal max depth.*pass/);
    await page.locator('#snowFilters > summary').click();
    await page.locator('#snowReset').click();
    await waitForJapanOutlines(page);
    console.log('Verified Hokkaido screen empty state, RN-07 passes six required gates, sort, reload and map reset');
    const hb = JSON.parse(fs.readFileSync(path.join(__dirname,'../data/snowrecon_batch.json'))).plots;
    if(hb['HB-001']){
      await page.goto('https://land.test/index.html#snowrecon-hokkaido-batch?',{waitUntil:'domcontentloaded'});
      await page.waitForFunction(()=>window.testMap?._snowRow?.batch?.planner_rank===1);
      assert.equal(await page.locator('#snowSort').inputValue(),'planner');
      for(const text of ['Rank 1 · unverified (snow hold)','GSI DEM line of sight','Storm interval','Capacity '])
        await page.locator('.snow-flag').filter({hasText:text}).first().waitFor();
      await page.waitForSelector('.snow-flag:has-text("Rusutsu blocked"):has-text("Yōtei rim clear")');
      await page.goto('https://land.test/index.html?plot=HB-008#snowrecon-hokkaido-batch',{waitUntil:'domcontentloaded'});
      await page.waitForSelector('.snow-flag:has-text("Rusutsu marginal"):has-text("Yōtei rim marginal")');
      console.log('Verified HB planner default, separate Yōtei and resort rays, HB-008 marginal, storm and capacity');
      await page.goto('https://land.test/index.html?plot=HB-001#snowrecon-hokkaido-batch',{waitUntil:'domcontentloaded'});
      await page.waitForFunction(()=>window.testMap?._snowRow?.snowrecon_id==='HB-001');
      assert.match(await page.locator('.snow-flag').first().innerText(),/LiDAR measured/);
      await page.locator('#snowVerdict .normal-chip').filter({hasText:/G02-12.*G02-22/}).waitFor();
      await page.locator('#snowFilters > summary').click();
      assert.match(await page.locator('.snow-handoff').innerText(),/5 G02-12 baseline · 5 unverified \(snow hold\) · 0 clear on G02-22/);
      assert.match(await page.locator('.snow-notice.hold').innerText(),/71 cm .*158.1 cm .*Lookup not recommended/);
      assert.match(await page.locator('#snowVerdict strong').innerText(),/unverified \(snow hold\)/);
      assert.doesNotMatch(await page.locator('#snowVerdict').innerText(),/Floor ✓|6 gates verified/);
      assert.doesNotMatch(await page.locator('#policyPanel > summary').innerText(),/5 verified/);
      if(process.env.SNOWRECON_R90_SCREENSHOT)
        await page.screenshot({path:path.join(process.env.SNOWRECON_R90_SCREENSHOT,'batch.png')});
      const policyPanel=page.locator('#policyPanel');
      await policyPanel.locator(':scope > summary').click();
      const normals=policyPanel.locator('#normalsPreview');
      assert.equal(await normals.isChecked(),false);
      await normals.check();
      const changes=policyPanel.locator('#normalResults');
      assert.equal(await changes.locator(':scope > .normal-row').count(),13);
      assert.ok(await changes.evaluate(t=>t.getBoundingClientRect().right<=375));
      if(process.env.SNOWRECON_R89_SCREENSHOT) {
        await normals.scrollIntoViewIfNeeded();
        await page.screenshot({path:path.join(process.env.SNOWRECON_R89_SCREENSHOT,'sites.png')});
      }
      await normals.uncheck();
      assert.match(await policyPanel.innerText(),/2014 民有林 coverage failed calibration/);
      assert.equal(await policyPanel.locator('a[href="evidence/run83/index.html"]').count(),1);
      assert.equal(await policyPanel.locator('[data-policy="accept_minyurin_2014"]').count(),0);
      const owned=policyPanel.locator('[data-policy="owned_access"]');
      assert.equal(await owned.isChecked(),false);
      await owned.check();
      assert.match(await policyPanel.innerText(),/0 qualify/);
      await policyPanel.locator('details summary').filter({hasText:'Road recheck'}).click();
      assert.match(await policyPanel.innerText(),/Closest rejected bottom/);
      assert.doesNotMatch(await policyPanel.innerText(),/Graded preview · 3 m/);
      await owned.uncheck();
      await policyPanel.locator('details summary').filter({hasText:'Return test'}).click();
      assert.match(await policyPanel.innerText(),/3 of 48 runs passed/);
      assert.equal(await policyPanel.locator('a[href^="evidence/run82/"]').count(),10);
      assert.equal(await policyPanel.locator('[data-policy="return_metric"]').count(),0);
      assert.ok(await policyPanel.locator('table').filter({hasText:'Sample'}).filter({hasText:'Pixel'}).evaluate(t=>t.getBoundingClientRect().right<=375));
      const gradedToggle=policyPanel.locator('[data-policy="return_graded"]');
      await gradedToggle.check();
      assert.match(await policyPanel.innerText(),/Held at T-bar/);
      const flag=policyPanel.locator('[data-policy="tbar_flag"]');
      await flag.check();
      assert.match(await policyPanel.innerText(),/12 preview/);
      const search=policyPanel.locator('#previewSearch');
      await search.locator('summary').click();
      assert.match(await search.locator('summary').innerText(),/Replayed 12 · Searched 12 · 314 deferred/);
      assert.match(await search.innerText(),/1,497 of 1,500 tiles/);
      assert.equal(await search.locator('tbody tr').count(),10);
      assert.equal(await search.locator('tbody td:visible').count(),30);
      assert.ok(await search.evaluate(el=>el.scrollWidth<=el.clientWidth && el.getBoundingClientRect().right<=375));
      if(process.env.SNOWRECON_R88_SCREENSHOT){
        await search.evaluate(el=>el.scrollIntoView({block:'center'}));
        await page.screenshot({path:process.env.SNOWRECON_R88_SCREENSHOT});
      }
      console.log('Verified Run 88 search counts and ten towns at 375px');
      await search.locator('summary').click();
      await policyPanel.locator('#liftCases > summary').click();
      const maps=policyPanel.locator('[data-lift-map]');
      assert.equal(await maps.count(),4);
      for(let i=0;i<4;i++){
        await maps.nth(i).click();
        const modal=page.locator('.lift-preview');
        await modal.locator('path[stroke-dasharray="9 6"]').waitFor({state:'attached'});
        assert.ok(await modal.evaluate(d=>d.getBoundingClientRect().right<=375 && d.scrollWidth<=d.clientWidth));
        const buttons=modal.locator('.lift-keys button');
        assert.equal(await buttons.count(),5);
        for(const button of await buttons.all()){
          const before=await button.getAttribute('aria-pressed');
          await button.click();
          assert.notEqual(await button.getAttribute('aria-pressed'),before);
        }
        await modal.locator('header button').click();
        await modal.waitFor({state:'detached'});
      }
      await flag.uncheck();
      console.log('Verified four graded lift previews, 375px layouts and all five layers');
      await gradedToggle.uncheck();
      console.log('Verified 375px return comparison, ten overlays and graded holds');
      await policyPanel.locator(':scope > summary').click();
      console.log('Verified rejected DEM1A trials, owned-access preview off by default and graded separation');
      await page.locator('#snowNorth summary').click();
      assert.match(await page.locator('#snowNorth').innerText(), /244 target cells.*4 ski-through/);
      assert.equal(await page.locator('#snowNorth a').getAttribute('href'), 'evidence/run73/index.html');
      await page.locator('#snowNorth summary').click();
      console.log('Verified North chip and link on Japan batch');
      const lots = await page.locator('#snow-section-parcels').textContent();
      assert.strictEqual(await page.locator('#snowTrim').getAttribute('href'),'evidence/run74/index.html');
      for(const p of hb['HB-001'].parcels) assert(lots.includes(p.所在) && lots.includes(p.地番));
      await page.locator('#snowVerified').click();
      await page.waitForSelector('#snowFilters > summary:has-text("0 of 14")');
      assert.equal(await page.locator('#snowVerdict').count(),0);
      await page.locator('#snowReset').click();
      await page.goto('https://land.test/index.html?plot=HB-002#snowrecon-hokkaido-batch',{waitUntil:'domcontentloaded'});
      await page.waitForSelector('.snow-flag:has-text("Return 127.33 m")');
      await page.waitForSelector('.snow-flag:has-text("single 3 m grid 99.80 m")');
      await page.goto('https://land.test/index.html?plot=HB-003#snowrecon-hokkaido-batch',{waitUntil:'domcontentloaded'});
      await page.waitForSelector('.snow-flag:has-text("Demoted by LiDAR"):has-text("p25 111.99 m"):has-text("183.33 m")');
      const registry = Object.keys(hb).filter(id=>hb[id].handoff_lane==='verify-doyu');
      if(registry.length){
        await page.goto('https://land.test/index.html?plot='+registry[0]+'#snowrecon-verify-doyu?',{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>window.testMap?._snowRow?.snowrecon_id===id,registry[0]);
        assert.match(await page.locator('.snow-flag').filter({hasText:'道有林'}).innerText(),/verify via registry/);
        const forestText = await page.locator('#snow-section-forest').textContent();
        assert.match(forestText,/道有林 verify via registry/);
        assert.doesNotMatch(forestText,/municipality absent/);
      }else{
        await page.goto('https://land.test/index.html?plot=HB-016#snowrecon-verify-doyu?',{waitUntil:'domcontentloaded'});
        await page.waitForSelector('#snowRegionTab[data-current=verify-doyu]');
        assert.match(await page.locator('#snowFilters > summary').innerText(),/0 of 0/);
        assert.equal(await page.locator('#snow-section-parcels').count(),0);
      }
      await page.locator('#snowFilters > summary').click();
      const hold=page.locator('details.snow-flag').filter({hasText:'蘭越町'});
      await hold.locator('summary').click();
      assert.match(await hold.innerText(),/base unverified[\s\S]*478-2[\s\S]*91.97 m[\s\S]*197.69 m/);
      await hold.locator('summary').click();
      console.log('Verified Rankoshi registry hold, ski-through designation and MSR');
      assert.match(await page.locator('[data-tab=verify-doyu]').innerText(),new RegExp(registry.length+'\\s+✓ 0'));
      assert.match(await page.locator('[data-tab=hokkaido-batch]').innerText(),/14\s*$/);
      await page.locator('#snowVerified').click();
      await page.waitForSelector('#snowFilters > summary:has-text("0 of ")');
      await page.locator('#snowReset').click();
      const upgrades=Object.keys(hb).filter(id=>hb[id].lane);
      const natural=upgrades.filter(id=>hb[id].lane==='natural-grown');
      const graded=upgrades.filter(id=>hb[id].return_mode==='graded');
      const kami=upgrades.find(id=>hb[id].lane==='kamikawa-v2');
      for(const id of [...graded.slice(0,3), ...(kami?[kami]:[])]){
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-returns?layers=slope,return_track',{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>window.testMap?._snowRow?.snowrecon_id===id,id);
        assert.match(await page.locator('[data-tab=returns]').innerText(),new RegExp(upgrades.length+'\\s+✓ '+natural.length+'$'));
        if(hb[id].return_mode==='graded'){
          await page.waitForSelector('#snowMap path[stroke="#ff8a00"]');
          assert.match(await page.locator('.snow-flag').allTextContents().then(a=>a.join(' ')),/graded track/);
        }
        if(id===kami) assert.match(await page.locator('.snow-flag').allTextContents().then(a=>a.join(' ')),/Kamikawa v2/);
      }
      console.log('Checked proposed tracks and floor preview',graded.slice(0,3),kami);
      console.log('Verified HB deep links, parcels, separate registry tab and preset exclusion');
    }
    await page.goto('https://land.test/index.html?belt=1#snowrecon-resort-belt?',{waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>window.testMap?._snowRow?.snowrecon_id==='RB-002');
    assert.match(await page.locator('.snow-metrics:not(#mtwyAudit)').innerText(),/Mapped parcel assembly, \d+ parcels/);
    assert.match(await page.locator('.snow-permits').innerText(),/heavy.*農用地区域 5.09%.*MAFF fields 3.13 ha.*92.32 ha/s);
    await waitForJapanOutlines(page);
    await page.waitForFunction(()=>Array.from(document.querySelectorAll('#snowMap canvas')).some(c=>{
      const pixels=c.getContext('2d').getImageData(0,0,256,256).data;
      for(let i=0;i<pixels.length;i+=4) if(pixels[i]===158 && pixels[i+2]===255 && pixels[i+3]) return true;
      return false;
    }));
    assert.match(await page.locator('.snow-landuse').innerText(),/47876.85 m² water inside outline .*blocked ✗/);
    assert.match(await page.locator('#snowPlanner .snow-checks').innerText(),/✗ No park or water block/);
    assert.match(await page.locator('.snow-permits').innerText(),/5% heavy threshold is for screening only/);
    console.log('Verified RB-002 assembly, planner first, white boundaries and purple steepness');
    await page.goto('https://land.test/index.html?plot=RB-001#snowrecon-resort-belt?',{waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>window.testMap?._snowRow?.snowrecon_id==='RB-001');
    assert.match(await page.locator('.snow-permits').innerText(),/run corridor only.*standard.*林地開発許可/s);
    assert.match(await page.locator('.snow-metrics:not(#mtwyAudit)').innerText(),/unscored by model.*parcel outline pending.*Kiroro.*Yōtei/s);
    assert.match(await page.locator('#snowRegionTab option:checked').textContent(),/✓ 1/);
    await page.locator('#snowFilters > summary').click();
    assert.equal(await page.locator('#snowSort').inputValue(),'planner');
    await toggleLayer(page.locator('#snowLines'), true);
    await page.waitForSelector('#snowMap path[fill="#16d766"]',{state:'attached'});
    await toggleLayer(page.locator('#snowTbar'));
    await page.waitForSelector('#snowMap .leaflet-snowTbar-pane path');
    // Cat route was selected on Honshu and should still be on for RB-001.
    await page.waitForSelector('#snowRoutes button[aria-pressed=true]');
    await page.waitForSelector('#snowMap path[stroke="#facc15"]');
    await page.locator('#snowNotes').fill('belt note');
    await page.locator('#snowPinBtn').click();
    await page.locator('#snowPinBtn[aria-pressed=true]').waitFor();
    await page.locator('#snowMap').evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
    // Pin on open map background, away from interactive route and plot markers.
    const mapPoint=await page.locator('#snowMap').evaluate(el=>{
      const rect=el.getBoundingClientRect();
      for(let y=80;y<rect.height-35;y+=25) for(let x=70;x<rect.width-35;x+=25){
        if(document.elementFromPoint(rect.left+x,rect.top+y)===el) return {x,y};
      }
    });
    assert.ok(mapPoint,'visible map background for pin');
    await page.locator('#snowMap').click({position:mapPoint});
    await page.locator('.snow-pin-input').fill('belt pin');
    await page.locator('.snow-pin-save').click();
    await page.locator('#snowVerified').click();
    await page.waitForFunction(()=>window.testMap?._snowRow?.snowrecon_id==='RB-002');
    assert.equal(await page.locator('#snowNext').isDisabled(),true);
    await page.locator('#snowReset').click();
    await page.goto('https://land.test/index.html?plot=RB-001&reload=1#snowrecon-resort-belt?',{waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowMap .snow-pin');
    assert.equal(await page.locator('#snowNotes').inputValue(),'belt note');
    await page.locator('#triKeep').click();
    await page.locator('#snowBack').click();
    await page.locator('#triSkip').click();
    await page.getByText('Passed 1',{exact:true}).waitFor();
    console.log('Verified RB-001 marker, planner default, overlays, verified exclusion, notes, pins, Keep and Pass');
    await page.goto('https://land.test/index.html#snowrecon-landsale',{waitUntil:'domcontentloaded'});
    await page.locator('#salePanel h3').waitFor();
    assert.equal(await page.locator('#snowMap').count(),0);
    await selectRegion(page,'japan');
    await selectRegion(page,'landsale');
    await page.locator('#salePanel h3').waitFor();
    await page.locator('#snowHome').waitFor();
    await page.locator('#snowKeeps').click();
    await page.getByText('Keeps across all tabs', {exact:false}).waitFor();
    await page.locator('#snowListBack').click();
    await page.locator('#salePanel h3').waitFor();
    assert.equal(await page.locator('#snowMap').count(),0);
    console.log('Verified public sale deep link, tab navigation, Keeps round trip and no map');
    await page.goto('https://land.test/index.html?plot=RN-07#snowrecon-rankoshi?layers=opportunity',{waitUntil:'domcontentloaded'});
    await page.locator('#snowLayers').click();
    await page.locator('#snowOpportunity[aria-pressed="true"]').waitFor();
    const delta=page.locator('#snowSnowDelta');
    assert.equal(await delta.getAttribute('aria-pressed'),'false');
    await delta.click();
    await page.waitForFunction(()=>Number(document.querySelector('#snowSnowDelta')?.dataset.visible)>0);
    if(process.env.SNOWRECON_R89_SCREENSHOT){
      await page.locator('#snowLayerDone').click();
      await page.evaluate(()=>{ window.testMap.setZoom(12,{animate:false}); });
      await page.waitForFunction(()=>document.querySelector('#snowMap img.leaflet-tile-loaded'));
      await page.locator('#snowMap').screenshot({path:path.join(process.env.SNOWRECON_R89_SCREENSHOT,'delta.png')});
      await page.locator('#snowLayers').click();
    }
    await delta.click();
    console.log('Verified both snow normals, 13 site rows and opt-in snowDelta mesh rectangles');
    const gridShots=process.env.SNOW_GRID_EVIDENCE;
    if(gridShots) await page.locator('#snowLayerPanel').screenshot({path:path.join(gridShots,'layers.png')});
    await page.evaluate(()=>{
      window.previousGridMap=window.testMap;
      window.previousGridLayers=[];
      window.pendingGridFrames=[];
      window.testMap.eachLayer(layer=>{
        if(layer instanceof L.Canvas) window.pendingGridFrames.push(layer._redraw.bind(layer));
        if(layer instanceof L.LayerGroup && layer.getLayers().some(r=>r instanceof L.Rectangle && r.options.renderer instanceof L.Canvas))
          window.previousGridLayers.push(layer);
      });
    });
    await page.locator('#snowGridMode').selectOption('v2');
    await page.waitForFunction(()=>window.previousGridMap!==window.testMap);
    assert.ok(await page.evaluate(()=>window.previousGridLayers.length>0 &&
      window.previousGridLayers.every(layer=>layer.getLayers().length===0)));
    // Reproduce a late animation frame deterministically after the map was removed.
    assert.ok(await page.evaluate(()=>{
      for (const draw of window.pendingGridFrames) draw();
      return window.pendingGridFrames.length>0;
    }));
    await page.locator('#floorPreview:checked').waitFor({state:'attached'});
    await page.locator('#snow-section-opportunity > summary').click();
    await page.locator('#snow-section-opportunity[open] table').waitFor();
    assert.match(await page.locator('#snow-section-opportunity summary').innerText(),/open · v2/);
    assert.ok(await page.locator('#snow-section-opportunity td:last-child').first().isVisible());
    if(gridShots) await page.locator('#snow-section-opportunity').screenshot({path:path.join(gridShots,'summary.png')});
    console.log('Verified opportunity overlay, v2 preview and municipality summary');
    await page.setViewportSize({width:375,height:812});
    await page.addInitScript(()=>document.addEventListener('DOMContentLoaded',()=>{
      L.Map.addInitHook(function(){
        if(this.getContainer().closest('#decisionPanel')) window.reviewMap=this;
      });
    }));
    await page.goto('https://land.test/index.html#snowrecon-decisions',{waitUntil:'domcontentloaded'});
    await page.locator('#snowEvidence').click();
    const review=page.locator('#decisionPanel');
    await review.locator('[data-site="0"]').waitFor();
    assert.equal(await review.locator('[data-site]').count(),8);
    const exception=review.locator('#discretionReview');
    assert.match(await exception.innerText(),/Discretion · 0 included/);
    await exception.locator('summary').click();
    assert.match(await exception.innerText(),/149\.64 m — 0\.36 m under 150 m/);
    assert.match(await exception.innerText(),/Current snow unverified/);
    assert.equal(await exception.locator('[data-discretion="discretion"]').count(),0);
    assert.ok(await review.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await exception.locator('summary').click();
    const comparisons=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_floor_currency.json'))).sites;
    const conditional=comparisons.filter(row=>row.status==='conditional');
    assert.equal(conditional.length,8);
    for(const row of conditional){
      const chip=review.locator('[data-site]').filter({hasText:row.id}).locator('.normal-chip');
      const mark=row['G02-22'].verdict==='fail'?'✗':'✓';
      assert.equal(await chip.innerText(),`Snow line ✓ ${row['G02-12'].cm} cm G02-12 · ${mark} ${row['G02-22'].cm} cm G02-22`);
    }
    assert.equal(await review.locator('.normal-chip.short').count(),3);
    assert.equal(await review.locator('.snow-notice.hold').count(),3);
    assert.equal(await review.locator('.snow-notice.passes').count(),5);
    for(const row of conditional){
      const notice=review.locator('[data-site]').filter({hasText:row.id}).locator('.snow-notice');
      assert.ok((await notice.innerText()).includes(row['G02-22'].cm+' cm on 1991–2020'));
    }
    assert.match(await review.innerText(),/8 distinct conditional sites/);
    assert.match(await review.innerText(),/All 4 flagged sites require graded construction and failed straight lift fit/);
    assert.ok(await review.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await review.locator('[data-site="0"]').click();
    await review.locator('path[stroke-dasharray="9 6"]').first().waitFor({state:'attached'});
    assert.match(await review.innerText(),/HB-031/i);
    assert.match(await review.locator('.normal-chip.short').innerText(),/Snow line ✓ .*G02-12 · ✗ .*G02-22/);
    assert.match(await review.locator('.snow-notice.hold').innerText(),/140 cm/);
    if(process.env.SNOWRECON_R89_SCREENSHOT || process.env.SNOWRECON_R90_SCREENSHOT){
      await page.waitForFunction(()=>[...document.querySelectorAll('#decisionPanel .leaflet-tile-loaded')]
        .some(tile=>tile.naturalWidth && getComputedStyle(tile).opacity==='1'));
      await page.screenshot({path:path.join(process.env.SNOWRECON_R89_SCREENSHOT||process.env.SNOWRECON_R90_SCREENSHOT,'decision.png')});
    }
    const layers=review.locator('.lift-keys button');
    await review.locator('.snow-toolbar [aria-expanded]').click();
    assert.equal(await layers.count(),8);
    assert.equal(await review.locator('.cap-strip meter').count(),4);
    assert.match(await review.locator('.cap-t2').innerText(),/0.34 d[\s\S]*Yōtei/);
    for(const button of await layers.all()){
      const key=await button.getAttribute('data-layer');
      const startsOff=key==='rays' || key.startsWith('envelope');
      assert.equal(await button.getAttribute('aria-pressed'),String(!startsOff),key+' initial state');
      for(const expected of [startsOff,!startsOff]){
        await button.click();
        assert.equal(await button.getAttribute('aria-pressed'),String(expected),key+' after click');
      }
    }
    assert.ok(await page.evaluate(()=>{
      const m=window.reviewMap, z=m.getZoom(), start=m.getCenter();
      m.setZoom(z+1,{animate:false});
      m.panBy([40,20],{animate:false});
      return m.getZoom()===z+1 && m.getCenter().distanceTo(start)>0;
    }));
    await page.locator('#decisionNav button').last().click();
    assert.match(await review.innerText(),/HB-034/i);
    await page.goto('https://land.test/index.html?plot=HB-029#snowrecon-decisions',{waitUntil:'domcontentloaded'});
    await page.locator('#snowEvidence').click();
    await review.locator('.leaflet-container').waitFor();
    assert.match(await review.innerText(),/Capacity not measured/);
    assert.match(await review.innerText(),/Furano clear/);
    assert.match(await review.locator('.normal-chip').innerText(),/Snow line ✓ .*G02-12 · ✓ .*G02-22/);
    assert.match(await review.locator('.snow-notice.passes').innerText(),/Still passes on current normals.*122 cm/);
    console.log('Verified eight decision snow comparisons, three G02-22 warnings and individual card chips');
    assert.ok(await review.evaluate(el=>el.scrollWidth<=el.clientWidth));
    const currentCards=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_current_cards.json'))).cards;
    for(const row of currentCards){
      await page.goto('https://land.test/index.html?plot='+row.id+'#snowrecon-decisions',{waitUntil:'domcontentloaded'});
      await page.locator('#snowEvidence').click();
      await review.locator('.leaflet-container').waitFor();
      assert.ok((await review.innerText()).includes(row.id));
      if(row.floor_v1!=='pass' && row.floor_v2==='pass'){
        assert.match(await review.locator('.snow-notice.v2-only').innerText(),/v2 only/);
        assert.ok((await review.locator('.normal-chip.v2-only').innerText()).includes(row.cm+' cm'));
      }
      const neighbors=review.locator('.leaflet-parcelContext-pane canvas');
      await neighbors.waitFor();
      await review.page().waitForFunction(() => {
        const c=document.querySelector('.lift-map .leaflet-parcelContext-pane canvas');
        return c && c.getContext('2d').getImageData(0,0,c.width,c.height).data.some(v=>v);
      });
      const lotsToggle=review.locator('[data-layer="parcels"]');
      await lotsToggle.click();
      await neighbors.waitFor({state:"hidden"});
      await lotsToggle.click();
      await neighbors.waitFor();
      assert.equal(await review.locator('.cap-line:not(.cap-label)').count(),4);
      assert.ok(await review.evaluate(el=>el.scrollWidth<=el.clientWidth));
      await review.locator('.snow-toolbar [aria-expanded]').click();
      const track=review.locator('[data-layer="return_track"]');
      if(row.natural) assert.equal(await track.innerText(),'Natural return');
      await track.click();
      assert.equal(await track.getAttribute('aria-pressed'),'false');
      await track.click();
      if(process.env.SNOWRECON_R90_SCREENSHOT){
        await page.waitForFunction(()=>[...document.querySelectorAll('#decisionPanel .leaflet-tile-loaded')]
          .some(tile=>tile.naturalWidth && getComputedStyle(tile).opacity==='1'));
        await page.screenshot({path:path.join(process.env.SNOWRECON_R90_SCREENSHOT,row.id+'.png')});
      }
    }
    console.log('Verified current-normal decision maps at 375px',currentCards.length);
    await page.goto('https://land.test/index.html?plot=HB-021#snowrecon-decisions',{waitUntil:'domcontentloaded'});
    await page.locator('#snowEvidence').click();
    await review.locator('.snow-toolbar [aria-expanded]').click();
    await review.locator('[data-layer="envelopeT3"]').click();
    await review.locator('pattern[id^="capHatch"]').waitFor({state:'attached'});
    await page.goto('https://land.test/index.html?plot=HB-001#snowrecon-hokkaido-batch',{waitUntil:'domcontentloaded'});
    await page.locator('.cap-strip').waitFor();
    await page.locator('#snowLayers').click();
    for(const key of ['T1','T2','T3']){
      const box=page.locator('#snowEnvelope'+key);
      await box.click();
      assert.equal(await box.getAttribute('aria-pressed'),'true');
      await box.click();
    }
    await page.locator('#snowLayerDone').click();
    if (await page.locator('#snowFilters:not([open])').count()) await page.locator('#snowFilters > summary').click();
    await page.locator('#capAreas summary').click();
    await page.locator('#capAreas li').first().waitFor();
    const areas=page.locator('#capAreas li');
    assert.equal(await areas.count(),20);
    assert.match(await page.locator('#capAreas p').innerText(),/steep \/ floor \/ T-bar not screened/);
    assert.equal(await areas.filter({has:page.locator('.cap-overlap')}).count(),3);
    assert.match(await areas.nth(3).innerText(),/HB-001[\s\S]*HB-021/);
    assert.match(await areas.nth(8).innerText(),/HB-029 · 2 base \+ 16 expansion/);
    assert.match(await areas.nth(16).innerText(),/HB-007/);
    console.log('Verified HB overlaps at ranks 4, 9 and 17 and unscreened gates');
    await page.locator('#capAreas summary').click();
    await page.locator('#policyPanel > summary').click();
    await page.locator('#capDecision summary').click();
    assert.equal(await page.locator('#capDecision tbody tr').count(),13);
    console.log('Verified 375px decision and verified strips, quick controls and eight additional layers, permission hatch, zoom, pan, 20 search areas and 13 rider examples');
    // Decision previews now persist their layer choices across maps. Test the default here.
    await page.evaluate(()=>localStorage.removeItem('snowrecon_layers_v1'));
    const wholelotReview=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_discretion.json')));
    const panel92=page.locator('#snowrecon-discretion');
    await page.setViewportSize({width:375,height:812});
    for(const tier of ['discretion','unverified']){
      const r=wholelotReview.records.find(x=>x.tier===tier);
      await page.goto('https://land.test/index.html?discretion='+r.fingerprint+'#snowrecon-hokkaido-batch',
                      {waitUntil:'domcontentloaded'});
      await panel92.locator('.snow-steepness').waitFor({state:'attached'});
      assert.equal(await panel92.locator('path.dr-lot').count(),r.lots.length);
      assert.equal(await panel92.locator('path.dr-neighbor').count(),r.neighbors.length);
      assert.equal(await panel92.locator('path.dr-lot').first().getAttribute('stroke'),'#ffffff');
      const text=await panel92.innerText();
      assert.ok(text.includes(r.misses[0].shortfall.toFixed(2)+' m under'));
      assert.ok(text.includes(tier==='unverified'?'Unverified snow':'Included by discretion'));
      assert.doesNotMatch(text,/\b(verified|pass)\b/i);
      assert.equal(await panel92.locator('details').count(),tier==='unverified'?0:1);
      await panel92.locator('[data-layer=slope][aria-pressed=true]').click();
      assert.equal(await panel92.locator('.snow-steepness').count(),0);
      await panel92.locator('[data-layer=slope][aria-pressed=false]').click();
      await page.keyboard.press('Escape');
      await panel92.waitFor({state:'hidden'});
      assert.ok(!new URL(page.url()).searchParams.has('discretion'));
    }
    await page.locator('#dr-open').waitFor({state:'attached'});
    if (await page.locator('#snowFilters:not([open])').count()) await page.locator('#snowFilters > summary').click();
    await page.locator('#dr-open').click();
    await panel92.locator('.dr-card').waitFor();
    console.log('Verified discretion and snow holds, lots, neighbours, slope toggle, Escape and reopen');
    assert.deepEqual(errors,[]);
  } finally { await browser.close(); }
}
check().catch(e => { console.error(e); process.exitCode=1; });
