const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const root=path.resolve('docs/snowrecon_us/warners96');
const data=require(path.join(root,'summary.json'));
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:860}});
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const file=new URL(route.request().url()).pathname.slice(1);
    return ['index.html','summary.json'].includes(file)
     ? route.fulfill({path:path.join(root,file)}) : route.abort();
   });
   await page.goto('https://land.test/index.html');
   await page.waitForSelector('#blocked:not(:empty)');
   assert.equal(await page.locator('#ranges article').count(),2);
   assert.equal(await page.locator('#results article').count(),data.layouts.length);
   await page.locator('summary').evaluateAll(ns=>ns.forEach(n=>n.click()));
   const text=await page.innerText('main');
   assert.match(text,/22 Oregon layouts/);
   assert.match(text,/202 windows/);
   assert.match(text,/41029-401E000000200 · not a lead/);
   assert.doesNotMatch(text,/undefined|NaN|null/);
   for(const [i,r] of data.layouts.entries()){
    const card=page.locator('#results article').nth(i);
    assert.ok((await card.innerText()).includes(String(r.dogami.required)));
    assert.ok((await card.innerText()).includes(r.getting_there_km.major+' km'));
    for(const name of ['Keep','Pass','Pin']){
     const button=card.getByRole('button',{name});
     await button.click();
     assert.equal(await button.getAttribute('aria-pressed'),'true');
    }
   }
   assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   await page.reload();
   await page.waitForSelector('#blocked:not(:empty)');
   assert.equal(await page.locator('button[aria-pressed=true]').count(),2*data.layouts.length);
   assert.deepEqual(errors,[]);
   console.log(width,'pending layouts',data.layouts.length);
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
