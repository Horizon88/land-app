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
 if(!/^\/(docs\/snowrecon_us\/nv78.html|data\/nv78\/report.json)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/nv78.html');
 const rows=page.locator('article');
 assert.deepEqual(errors,[]);
 assert.equal(await rows.count(),21);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.equal(await rows.filter({hasText:'Steep terrain and avalanche warning'}).count(),21);
 const text=await page.innerText('main');
 assert(!/undefined|NaN|null/.test(text));
 assert.equal(await page.locator('#excluded p').filter({hasText:'not a lead: resort or club land'}).count(),4);
 assert.equal(await page.locator('#groups li').count(),30);
 for(const id of ['16-014-0001','16-011-0005'])assert((await page.innerText('#groups')).includes(id+' + 16-014-0002 · pending'));
 assert.match(await rows.first().innerText(),/entity match no · full mailing match no/);
 assert.match(await rows.first().innerText(),/167.487060546875/);
 for(const name of ['Keep','Pin','Pass'])await rows.first().getByRole('button',{name}).click();
 await page.reload();
 for(const [key,n] of [['Pinned',1],['Keep',0],['Pass',1],['All',21]]){
 await page.selectOption('#filter',key);
 assert.equal(await rows.count(),n);
 }
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
