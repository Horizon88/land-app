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
    return /^\/index\.(html|json)$/.test(p)?route.fulfill({path:path.resolve('docs/snowrecon_us/lidar69'+p)}):route.abort()
   });
   await page.goto('https://land.test/index.html');
   await page.waitForSelector('#ut summary');
   assert.equal(await page.locator('#sites details').count(),13);
   assert.equal(await page.locator('#ut details').count(),25);
   for(const summary of await page.locator('summary').all()){
    await summary.click();
    assert.ok((await summary.locator('..').innerText()).includes('Getting there'));
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   assert.deepEqual(errors,[]);
   console.log(width,'verified 38 rows');await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
