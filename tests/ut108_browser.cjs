const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 for(const width of [390,1280]){
 const page=await browser.newPage({viewport:{width,height:844}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',r=>{
 const u=new URL(r.request().url());
 if(!['/docs/snowrecon_us/ut108/index.html','/data/ut108/review.json','/data/ut108/nv.json','/data/ut108/width.json'].includes(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/ut108/index.html');
 const rows=page.locator('article');
 await rows.first().waitFor({timeout:5000});
 assert.deepEqual(errors,[]);
 assert.equal(await rows.count(),21);
 assert.equal(await rows.filter({hasText:'not a lead: resort or club land'}).count(),8);
 assert((await rows.last().innerText()).includes('mailing tuple'));
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert(!/undefined|NaN|null/.test(await page.innerText('main')));
 for(const name of ['Keep','Pin','Pass'])await rows.first().getByRole('button',{name}).click();
 await page.reload();await rows.first().waitFor();
 for(const [key,n] of [['Pinned',1],['Keep',0],['Pass',1],['All',21],['Nevada',11],['Excluded',8],['Summit',2]]){
 await page.selectOption('select',key);assert.equal(await rows.count(),n);
 }
 assert((await rows.first().innerText()).includes('189.287109375'));
 assert((await rows.last().innerText()).includes('822.3593132917268'));
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
