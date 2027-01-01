const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 for(const width of [390,1280]){
 const page=await browser.newPage({viewport:{width,height:844}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',r=>{
 const u=new URL(r.request().url());
 if(!['/docs/snowrecon_us/ut114/index.html','/data/ut114/cards.json'].includes(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/ut114/index.html');
 const rows=page.locator('article');
 await rows.first().waitFor({timeout:5000});
 assert.deepEqual(errors,[]);
 assert.equal(await rows.count(),30);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert(!/undefined|NaN|null/.test(await page.innerText('main')));
 assert((await rows.nth(3).innerText()).includes('vertical short by 8.245498018618946'));
 assert((await rows.nth(1).innerText()).includes('Block · verified'));
 for(const text of ['discretion review · 2.58 m short','147.423583984375 m return','Rule 10 unresolved · lead blocked'])assert((await rows.nth(1).innerText()).includes(text));
 assert(!/short by -/.test(await page.innerText('main')));
 for(const name of ['Keep','Pin','Pass'])await rows.first().getByRole('button',{name}).click();
 await page.reload();await rows.first().waitFor();
 for(const [key,n] of [['Pinned',1],['Keep',0],['Pass',1],['All',30]]){
 await page.selectOption('select',key);assert.equal(await rows.count(),n);
 }
 assert((await rows.first().innerText()).includes('0.353759765625'));
 assert((await rows.last().innerText()).includes('high total'));
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
