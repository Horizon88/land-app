const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const root=path.resolve('docs/snowrecon_us/coverage88');
const data=require(path.join(root,'five.json'));
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:860}});
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const file=new URL(route.request().url()).pathname.slice(1);
    return ['index.html','five.json','summary.json'].includes(file)
     ? route.fulfill({path:path.join(root,file)}) : route.abort();
   });
   await page.goto('https://land.test/index.html');
   await page.waitForSelector('#card h2');
   assert.match(await page.innerText('#coverage'),/Wyoming/);
   assert.match(await page.innerText('#ranges'),/Elkhorns/);
   for(const [i,r] of data.entries()){
    if(i)await page.click('#next');
    await page.locator('#card summary').evaluateAll(nodes=>nodes.forEach(n=>n.click()));
    const txt=await page.innerText('#card');
    assert.ok(txt.includes(String(r.return_m)) && txt.includes(r.fit.stations[0]));
    assert.ok(txt.includes(String(r.getting_there_km.major)+' km'));
    assert.doesNotMatch(txt,/undefined|NaN/);
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    if(i<2){
     for(const id of ['keep','pass','pin']){
      await page.click('#'+id);
      assert.equal(await page.getAttribute('#'+id,'aria-pressed'),'true');
     }
    }
   }
   assert.ok(await page.isDisabled('#next'));
   assert.equal(await page.locator('#measurements summary').count(),17);
   await page.locator('#measurements summary').evaluateAll(nodes=>nodes.forEach(n=>n.click()));
   const results=await page.innerText('#measurements');
   assert.match(results,/204905-6400/);
   assert.match(results,/63.457763671875/);
   assert.doesNotMatch(results,/undefined|NaN/);
   assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   await page.reload();
   await page.waitForSelector('#card h2');
   assert.equal(await page.innerText('#saved'),'2 pinned');
   assert.equal(await page.getAttribute('#pass','aria-pressed'),'true');
   await page.click('#pin');
   await page.click('#next');
   assert.equal(await page.getAttribute('#pin','aria-pressed'),'true');
   await page.click('#prev');
   assert.equal(await page.getAttribute('#pin','aria-pressed'),'false');
   assert.deepEqual(errors,[]);
   console.log(width, data.length, 'cards, distances, choices and pins');
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
