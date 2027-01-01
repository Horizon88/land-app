const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 for(const width of [390,1280]){
 const page=await browser.newPage({viewport:{width,height:844}});
 const data=require('../data/ut88/review.json');
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',r=>{
 const u=new URL(r.request().url());
 if(!/^\/(docs\/snowrecon_us\/ut88\/index.html|data\/ut88\/review.json)$/.test(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/ut88/index.html');
 const rows=page.locator('article');
 await rows.first().waitFor({timeout:3000});
 assert.deepEqual(errors,[]);
 assert.equal(await rows.count(),46);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.equal(await rows.filter({hasText:'Terrain pass → fail'}).count(),2);
 assert.equal(await rows.filter({hasText:'pending_lidar'}).count(),0);
 assert.equal(await rows.filter({hasText:'Steep and avalanche warning'}).count(),44);
 assert.equal(await rows.filter({hasText:'Rule 10 · not a lead: resort or club land'}).count(),data.selected.filter(k=>data.options[k].reason).length);
 for(const [i,r] of Object.values(data.attention).entries()){
 const text=await rows.nth(i).innerText(),t=r.travel;
 assert(text.includes('Rule 10 · unknown'));
 assert(text.includes(`strip ${t.strip}, public ${t.public}, airline ${t.airline}, major ${t.major}, town ${t.town}, 50k ${t.city50k}, 100k ${t.city100k}`));
 }
 const flag=x=>x==null?'unknown':x?'yes':'no';
 for(const [i,key] of data.selected.entries()){
 const card=await rows.nth(i+2).innerText(), r=data.options[key];
 assert(card.includes(r.status));
 if(r.reason)assert(card.includes(r.reason));
 const t=r.travel;
 assert(card.includes(`strip ${t.strip}, public ${t.public}, airline ${t.airline}, major ${t.major}, town ${t.town}, 50k ${t.city50k}, 100k ${t.city100k}`));
 const expected=data.options[key].parts.map(k=>{
 const f=data.flags.checks[k].flags;
 return `${k.split('|').pop()} · Built-on ${flag(f.built)} · High value ${flag(f.high)} · Plat ${flag(f.plat)}`;
 });
 assert.deepEqual(await rows.nth(i+2).locator('.lot:visible').allInnerTexts(),expected);
 }
 for(const id of ['16-014-0002','230440010','220060005'])assert((await page.innerText('footer')).includes(id));
 assert(!/undefined|NaN|null/.test(await page.innerText('main')));
 for(const name of ['Keep','Pin','Pass'])await rows.first().getByRole('button',{name}).click();
 await page.reload();
 for(const [key,n] of [['Pinned',1],['Keep',0],['Pass',1],['All',46]]){
 await page.selectOption('#filter',key);
 assert.equal(await rows.count(),n);
 }
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
