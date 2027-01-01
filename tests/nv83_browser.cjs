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
 if(!/^\/(docs\/snowrecon_us\/nv83\/index.html|data\/nv83\/review.json)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/nv83/index.html');
 const rows=page.locator('article');
 await rows.first().waitFor({timeout:3000});
 assert.deepEqual(errors,[]);
 assert.equal(await rows.count(),7);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.equal(await rows.filter({hasText:'0 eligible for parcel lookup'}).count(),5);
 assert.equal(await rows.filter({hasText:'pending_lidar_final'}).count(),2);
 assert.equal(await page.locator('li').count(),200);
 assert(!/undefined|NaN|null/.test(await page.innerText('main')));
 for(const name of ['Keep','Pin','Pass'])await rows.first().getByRole('button',{name}).click();
 await page.reload();
 for(const [key,n] of [['Pinned',1],['Keep',0],['Pass',1],['All',7]]){
 await page.selectOption('#filter',key);
 assert.equal(await rows.count(),n);
 }
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
