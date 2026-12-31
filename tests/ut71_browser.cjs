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
 if(!/^\/(docs\/snowrecon_us\/ut71.html|data\/ut71\/[\w-]+\.json(?:\.gz)?)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/ut71.html');
 await page.waitForSelector('article.review',{timeout:8000});
 await page.waitForFunction(()=>document.querySelector('canvas').width>300);
 assert.equal(await page.locator('article').count(),18);
 for(const [mode,count] of [['measured',8],['pending_lidar',10],['pairs',3]]){
 await page.selectOption('select',mode);
 assert.equal(await page.locator('article').count(),count);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert.match(await page.innerText('article'),/Airline airport/);
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 }
 assert.equal(await page.innerText('#error'),'');
 assert.match(await page.innerText('article.review'),/148.219970703125/);
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
