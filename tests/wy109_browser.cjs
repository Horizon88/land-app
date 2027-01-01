const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const root=path.resolve('docs/snowrecon_us/wy109');
const data=require(path.join(root,'summary.json'));
const cards=data.cards;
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
   await page.waitForSelector('#regions:not(:empty)');
   assert.equal(await page.locator('#regions details').count(),50);
   await page.selectOption('#filter','WY');
   assert.equal(await page.locator('#regions details').count(),6);
   assert.equal(await page.locator('article').count(),cards.length);
   await page.locator('summary').evaluateAll(ns=>ns.forEach(n=>n.click()));
   const text=await page.innerText('main');
   assert.match(text,/Floor near miss · Five stations/);
   assert.match(text,/Five-station estimate only/);
   assert.match(text,/159.459716796875 m/);
   assert.match(text,/1847.9681680730362/);
   assert.doesNotMatch(text,/undefined|NaN|null/);
   for(const [i,r] of cards.entries()){
    const card=page.locator('article').nth(i);
    assert.ok((await card.innerText()).includes(r.id.split('+').join(' + ')));
    assert.ok((await card.innerText()).includes(r.getting_there_km.major+' km'));
    for(const name of ['Keep','Pass','Pin']){
     const button=card.getByRole('button',{name});
     await button.evaluate(b=>b.click());
     assert.equal(await button.getAttribute('aria-pressed'),'true');
    }
   }
   assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   await page.reload();
   await page.waitForSelector('#regions:not(:empty)');
   assert.equal(await page.locator('button[aria-pressed=true]').count(),2*cards.length);
   assert.deepEqual(errors,[]);
   console.log(width,'review blocks',cards.length);
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
