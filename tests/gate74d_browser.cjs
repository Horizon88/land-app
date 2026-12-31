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
 if(!/^\/(docs\/snowrecon_us\/gate74d.html|data\/gate74d\/[\w-]+\.json(?:\.gz)?)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/gate74d.html');
 await page.waitForSelector('#lots details',{timeout:8000});
 for(const [id,count] of Object.entries({lots:42,nv:6,fits:9,prior:14})){
 assert.equal(await page.locator('#'+id+' details').count(),count);
 }
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 const body=await page.innerText('main');
 for(const term of ['1.780029296875','5.7373046875','0.39790288109729294','AK-0 unverified','482.558837890625','Rule 10 · unresolved','HTTP 504'])assert(body.includes(term),term);
 assert(!/undefined|NaN|pending_regate/.test(body));
 assert.equal(await page.innerText('#error'),'');
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
