const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:844}});
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const p=new URL(route.request().url()).pathname;
    return /^\/index\.(html|json)$/.test(p)?route.fulfill({path:path.resolve('docs/snowrecon_us/id73'+p)}):route.abort()
   });
   await page.goto('https://land.test/index.html');
   await page.waitForSelector('#rows summary');
   assert.equal(await page.locator('#rows summary').count(),40);
   assert.equal(await page.locator('.controls').count(),6);
   for(const a of await page.locator('#cards article').all()){
    assert.match(await a.innerText(),/Getting there/);
   }
   for(const summary of await page.locator('summary').all())await summary.click();
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   const buttons=page.locator('.controls').first().locator('button');
   for(const b of await buttons.all()){
    await b.click();
    assert.equal(await b.getAttribute('aria-pressed'),'true');
   }
   await page.reload();
   await page.waitForSelector('#rows summary');
   assert.deepEqual(await buttons.evaluateAll(bs=>bs.map(b=>b.getAttribute('aria-pressed'))),['false','true','true']);
   assert.deepEqual(errors,[]);
   console.log(width,'verified 40 rows, six reviews and saved pins');await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
