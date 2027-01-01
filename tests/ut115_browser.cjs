const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
 for(const width of [390,1280]){
 const page=await browser.newPage({viewport:{width,height:844}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',r=>{
 const u=new URL(r.request().url());
 if(!['/docs/snowrecon_us/ut115/index.html','/data/ut115/cards.json'].includes(u.pathname))return r.abort();
 return r.fulfill({path:path.resolve('.'+u.pathname)});
 });
 await page.goto('https://land.test/docs/snowrecon_us/ut115/index.html');
 const rows=page.locator('article');
 await rows.first().waitFor({timeout:5000});
 assert.deepEqual(errors,[]);
 assert.equal(await rows.count(),12);
 await page.locator('details').evaluateAll(rows=>rows.forEach(el=>el.open=true));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert(!/undefined|NaN|null/.test(await page.innerText('main')));
 for(const text of ['147.423583984375 m return','discretion review · 2.58 m short','2.576416015625 m short','Rule 10 unresolved','572.2997561002534 m outside'])assert((await rows.nth(1).innerText()).includes(text));
 for(const row of await rows.all())for(const text of ['High total · 230070012','Built-on flags · 230070012, 230070013','Rule 10 unresolved'])assert((await row.innerText()).includes(text));
 assert(!/short by -/.test(await page.innerText('main')));
 for(const name of ['Keep','Pin','Pass'])await rows.first().getByRole('button',{name}).click();
 await page.reload();await rows.first().waitFor();
 for(const [key,n] of [['Pinned',1],['Keep',0],['Pass',1],['All',12]]){
 await page.selectOption('select',key);assert.equal(await rows.count(),n);
 }
 assert((await rows.first().innerText()).includes('174.94580078125'));
 assert((await rows.last().innerText()).includes('High total'));
 assert.deepEqual(errors,[]);
 console.log(width,'OK');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
