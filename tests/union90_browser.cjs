const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const root=path.resolve('docs/snowrecon_us/union90');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:860}});
   await page.route('**/*',route=>{
    const file=new URL(route.request().url()).pathname.slice(1);
    return ['index.html','coverage.json'].includes(file)
     ? route.fulfill({path:path.join(root,file)}) : route.abort();
   });
   await page.goto('https://land.test/index.html');
   await page.waitForSelector('article');
   for(const [region,n] of [['Wyoming',23],['Eastern Oregon',6]]){
    await page.getByRole('button',{name:region}).click();
    assert.equal(await page.locator('article').count(),n);
    await page.locator('summary').evaluateAll(nodes=>nodes.forEach(n=>n.click()));
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    assert.doesNotMatch(await page.innerText('main'),/NaN|undefined/);
   }
   assert.match(await page.innerText('main'),/No R0 floor/);
   assert.equal(await page.locator('main a').first().getAttribute('href'),'../coverage88/index.html#review');
   console.log(width,'29 county cards and hashes');
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
