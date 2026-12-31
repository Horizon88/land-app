const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 for(const width of [390,1280]){
 const page=await browser.newPage({viewport:{width,height:844}});
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',r=>{
 const u=new URL(r.request().url());
 if(!/^\/(docs\/snowrecon_us\/gate76d.html|data\/gate76d\/[\w-]+\.json(?:\.gz)?)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/gate76d.html');
 await page.waitForSelector('#changes details',{timeout:8000});
 for(const [id,count] of Object.entries({utah:4,nv:6,changes:6})){
 assert.equal(await page.locator('#'+id+' details').count(),count);
 }
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 const body=await page.innerText('main');
 for(const term of ['1.780029296875','5.7373046875','37.56396484375','AK-0 unverified','482.558837890625','Rule 10 · unresolved','HTTP 403','54.054931640625','801,890','3,805 of 3,805','614 new corridor probes'])assert(body.includes(term),term);
 assert(!/undefined|NaN|pending_regate/.test(body));
 assert.equal(await page.innerText('#error'),'');
 await page.click('#next');
 assert.match(await page.innerText('#page'),/^7–12/);
 await page.fill('#search','040570001');
 assert.equal(await page.locator('#changes details').count(),4);
 await page.fill('#search','');
 assert.equal(await page.locator('#changes summary').filter({hasText:'Discretion with steep review · Check avalanche exposure'}).count(),6);
 await page.selectOption('#held','hold');
 assert.match(await page.innerText('#page'),/of 60$/);
 assert.equal(await page.locator('#changes summary').filter({hasText:'Held · '}).count(),6);
 for(let i=0;i<9;i++)await page.click('#next');
 const excluded=page.locator('#changes details');
 assert.equal(await excluded.filter({hasText:'not a lead: resort or club land'}).count(),6);
 assert.equal(await excluded.filter({hasText:'Operating resort or private club land in land-screen.js'}).count(),6);
 assert.match(await page.innerText('#changes'),/3.47851881652878 m short/);
 await page.selectOption('#held','all');
 assert.match(await page.innerText('#page'),/of 577$/);
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
