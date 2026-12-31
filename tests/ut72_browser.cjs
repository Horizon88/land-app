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
 if(!/^\/(docs\/snowrecon_us\/ut72.html|data\/ut7[12]\/[\w-]+\.json(?:\.gz)?)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/ut72.html');
 await page.waitForSelector('#follow details',{timeout:8000});
 assert.equal(await page.locator('article svg').count(),2);
 assert.equal(await page.locator('#extra details').count(),2);
 assert.equal(await page.locator('#follow details').count(),10);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 const body=await page.innerText('main');
 for (const term of ['Airline airport','16-022-0008','148.219970703125','5.7373046875','180.304931640625','6939','Rule 10 unresolved'])assert(body.includes(term),term);
 assert(!body.includes('pending_regate'));
 assert.equal((body.match(/Discretion review/gi)||[]).length,2);
 assert.equal((body.match(/Terrain gates unmet/gi)||[]).length,9);
 assert(!/undefined|NaN|no new lead|terrain shortfall|discretion only/i.test(body));
 assert.equal(await page.innerText('#error'),'');
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
