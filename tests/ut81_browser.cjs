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
 if(!/^\/(docs\/snowrecon_us\/discretion-ut\/index.html|data\/ut81\/review.json)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/discretion-ut/index.html');
 const rows=page.locator('article');
 assert.deepEqual(errors,[]);
 assert.equal(await rows.count(),12);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.equal(await rows.filter({hasText:'Steep and avalanche warning'}).count(),12);
 const text=await page.innerText('main');
 assert(!/undefined|NaN|null/.test(text));
 assert.equal(await rows.filter({hasText:'discretion with steep review'}).count(),11);
 assert.equal(await rows.filter({hasText:'Rule 10 · unresolved'}).count(),11);
 assert.equal(await page.locator('li').filter({hasText:/not a lead: resort or club land.*Powder Mountain/}).count(),30);
 assert.match(await page.innerText('footer'),/not a lead: resort or club land/);
 assert.match(await rows.last().innerText(),/167.487060546875/);
 for(const name of ['Keep','Pin','Pass'])await rows.first().getByRole('button',{name}).click();
 await page.reload();
 for(const [key,n] of [['Pinned',1],['Keep',0],['Pass',1],['All',12]]){
 await page.selectOption('#filter',key);
 assert.equal(await rows.count(),n);
 }
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
