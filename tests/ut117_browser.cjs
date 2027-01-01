const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 for(const width of [390,1280]){
 const page=await browser.newPage({viewport:{width,height:844}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',r=>{
 const u=new URL(r.request().url());
 if(u.host!=='land.test'||!u.pathname.startsWith('/docs/'))return r.abort();
 if(!require('node:fs').existsSync('.'+u.pathname))return r.fulfill({status:404});
  return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/report-ready/weber-230070012-triple-freeze.html');
 const rows=page.locator('article');
 await rows.first().waitFor({timeout:5000});
 assert.deepEqual(errors,[]);
 assert.equal(await rows.count(),17);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert(!/undefined|NaN|null/.test(await page.innerText('main')));
 for(const text of ['174.94580078125 m return','Rule 10 unresolved','2159.8490716530127','1967.115230905636','14,047','402.92725497880656','13,876','free_sources_exhausted','163.136962890625','134.17776362629957','493.316','2.576416015625'])assert((await page.innerText('main')).includes(text),text);
 for(const row of await rows.all())for(const text of ['High total · 230070012','Built flags · 230070012, 230070013'])assert((await row.innerText()).includes(text));
 assert.equal(await page.locator('table').last().locator('tbody tr').count(),41);
 assert.equal(await page.locator('article').filter({hasText:'Unmeasured'}).count(),0);
 assert.equal(await page.locator('article').filter({hasText:'Prior tie'}).count(),2);
 assert.equal(await page.locator('svg').count(),1);
 for(const name of ['Keep','Pin','Pass'])await rows.first().getByRole('button',{name}).click();
 await page.reload();await rows.first().waitFor();
 for(const [key,n] of [['Pinned',1],['Keep',0],['Pass',1],['All',17]]){
 await page.selectOption('select',key);assert.equal(await rows.count(),n);
 }
 assert((await rows.first().innerText()).includes('174.94580078125'));
 assert((await rows.last().innerText()).includes('High total'));
 assert.deepEqual(errors,[]);
 if(width===390){
   const link=page.locator('.dossier a.plot-open').first();
   await link.waitFor({timeout:5000});
   assert.match(await link.innerText(),/Open on map/);
   await link.click();
   await page.waitForSelector('#snowRegionTab',{timeout:10000});
   assert.equal(await page.locator('#snowRegionTab').inputValue(),'dossier-us-weber117');
   assert.match(await page.locator('.snow-progress').textContent(),/D-us-weber117-230070012-230070013-230070039/);
   await page.getByText('Not a lead · unranked survey',{exact:true}).waitFor({timeout:5000});
 }
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
