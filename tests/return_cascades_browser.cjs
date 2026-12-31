const {chromium}=require('playwright');
const path=require('node:path'), assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:850}});
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const file=new URL(route.request().url()).pathname.split('/').pop();
    return ['index.html','cards.json'].includes(file)?route.fulfill({path:path.resolve('docs/snowrecon_us/return-cascades',file)}):route.abort();
   });
   await page.goto('https://land.test/index.html');
   await page.waitForSelector('#details h2');
   assert.equal(await page.locator('option').count(),40);
   await page.click('#next');await page.click('#back');
   for(let i=0;i<40;i++){
    await page.selectOption('#pick',String(i));
    await page.locator('summary').click();
    assert.equal(await page.innerText('#count'),(i+1)+' of 40');
    assert.equal((await page.innerText('#details')).includes('resort or club land'),i>=31);
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    assert.ok((await page.locator('polyline').getAttribute('points')).length>100);
   }
   assert.deepEqual(errors,[]);
   console.log(width,'all 40 corridors');
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
