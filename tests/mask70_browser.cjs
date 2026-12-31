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
 if(!/^\/(docs\/snowrecon_us\/mask70.html|data\/snowrecon_us_mask70\/[\w-]+\.json)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/mask70.html');
 await page.waitForSelector('output:not(:empty)',{timeout:7000});
 assert.equal(await page.locator('article').count(),8);
 await page.selectOption('select','Southcentral');
 assert.match(await page.innerText('#count'),/1057 of 1394/);
 await page.locator('canvas').click();
 await page.locator('summary').first().click();
 assert.match(await page.innerText('article'),/Airline airport/);
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
