// Set SNOWRECON_R93_SCREENSHOTS=1 to refresh the evidence images.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright');
(async()=>{
 const docs=path.resolve('docs'), shots=path.join(docs,'evidence/run93'), file='snowrecon_g02_22_resume';
 const report=JSON.parse(fs.readFileSync(path.join(docs,file+'.json')));
 if(process.env.SNOWRECON_R93_SCREENSHOTS) fs.mkdirSync(shots,{recursive:true});
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
 const page=await browser.newPage({viewport:{width:375,height:812},hasTouch:true});
 const errors=[];page.on('pageerror',e=>errors.push(e.stack));
 await page.route('https://land.test/**',route=>{
   const f=path.resolve(docs,new URL(route.request().url()).pathname.slice(1));
   return f.startsWith(docs+path.sep)&&fs.existsSync(f)?route.fulfill({path:f}):route.fulfill({status:404});
 });
 await page.goto('https://land.test/'+file+'.html?evidence=1');
 await page.locator('table').waitFor();
 assert.equal(await page.locator('tr td:first-child').count(),8);
 assert.equal(await page.locator('.result').count(),report.sites.length);
 const counts=await page.locator('.counts b').allTextContents();
 assert.equal(+counts.at(-2),report.sites.filter(s=>!s.miss).length);
 assert.equal(+counts.at(-1),report.sites.filter(s=>s.miss).length);
 const otaru=await page.locator('details').filter({hasText:'小樽市'}).innerHTML();
 assert.match(otaru,/Additional trims[^<]*Discretion 1/);
 assert.match(otaru,/Additional trims[^<]*Find 1/);
 async function snap(key){
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=375));
   assert.deepEqual(errors,[]);
   if(process.env.SNOWRECON_R93_SCREENSHOTS) await page.screenshot({path:path.join(shots,key+'.png')});
 }
 await snap('overview');
 await page.locator('details summary').first().click();
 await page.locator('details').first().scrollIntoViewIfNeeded();
 await snap('gates');
 for(const s of report.sites){
   await page.goto('https://land.test/'+file+'.html?evidence=1#'+s.id);
   await page.locator('.lift-map .leaflet-tile-loaded').first().waitFor();
   await page.locator('.lift-map path').first().waitFor();
   await page.locator('path.surrounding-lots').waitFor();
   const lots=page.locator('[data-layer=parcels]');
   await lots.click();
   assert.equal(await lots.getAttribute('aria-pressed'),'false');
   assert.equal(await page.locator('path.surrounding-lots').count(),0);
   await lots.click();
   await page.locator('path.surrounding-lots').waitFor();
   if(s.miss){
     const text=await page.locator('p.warn').innerText();
     assert.ok(text.includes(s.miss.measured_m) && text.includes(s.miss.shortfall_m));
   }
   await page.locator('.leaflet-control-zoom-in').click();
   await page.locator('.leaflet-control-zoom-out').click();
   await page.waitForFunction(()=>[...document.querySelectorAll('.lift-map .leaflet-tile-loaded')].some(t=>t.naturalWidth&&getComputedStyle(t).opacity==='1'));
   await page.waitForFunction(()=>document.querySelectorAll('.lift-map .leaflet-tile-loaded').length>=4);
   if(process.env.SNOWRECON_R93_SCREENSHOTS) await page.waitForTimeout(900);
   await snap(s.id);
 }
 await page.goto('https://land.test/'+file+'.html?evidence=1#R93-1a6410910877');
 await page.locator('header small').filter({hasText:'R93-1a6410910877'}).waitFor();
 const map=page.locator('.lift-map');
 const lines=page.locator('[data-layer=rays]');
 for(const [width,height] of [[390,844],[1280,1000],[1440,1000],[1920,1000]]){
   await page.setViewportSize({width,height});
   const box=await map.boundingBox();
   const expectedWidth=width<1000?width-36:Math.min(1600,width*.94);
   const expectedHeight=width<1000?height*.42:Math.max(400,height*.96-270);
   assert.ok(Math.abs(box.width-expectedWidth)<1 && Math.abs(box.height-expectedHeight)<1,
     width+'px viewport: '+box.width+' × '+box.height);
   assert.equal(await lines.getAttribute('aria-pressed'),'false');
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 }
 const paths=map.locator('path[stroke="#80cfff"]');
 assert.equal(await paths.count(),0);
 await lines.click();
 assert.ok(await paths.count()>0);
 await lines.click();
 assert.equal(await paths.count(),0);
 assert.deepEqual(errors,[]);
 console.log('375px verified',report.sites.length,'decision maps, 8 town totals and gate details');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
