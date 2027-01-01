const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 for(const width of [390,1280]){
 const page=await browser.newPage({viewport:{width,height:844}});
 const data=require('../data/nv90/review.json');
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',r=>{
 const u=new URL(r.request().url());
 if(!/^\/(docs\/snowrecon_us\/nv90\/index.html|data\/nv90\/review.json)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/nv90/index.html');
 const rows=page.locator('article');
 await rows.first().waitFor({timeout:3000});
 assert.deepEqual(errors,[]);
 assert.equal(await rows.count(),7);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.equal(await rows.filter({hasText:'steep terrain review'}).count(),3);
 assert.equal(await rows.filter({hasText:'Rule 10 · unresolved'}).count(),7);
 for(const [i,r] of Object.values(data.options).entries()){
 const card=await rows.nth(i).innerText(),t=r.travel;
 assert(card.includes(r.status)&&card.includes(String(r.lidar.inputs.return_15_25_m)));
 assert(card.includes(`strip ${t.strip}, public ${t.public}, airline ${t.airline}, major ${t.major}, town ${t.town}, 50k ${t.city50k}, 100k ${t.city100k}`));
 for(const key of r.parts){
 const id=key.split('|').pop(),f=data.indicators[id];
 assert(card.includes(id+' · Built-on '+f.building)&&card.includes('High value '+(f.high?'yes':'no')));
 }
 }
 for(const id of ['16-014-0002','230440010','220060005'])assert((await page.innerText('footer')).includes(id));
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
