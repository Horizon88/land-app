const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const root=path.resolve('docs/snowrecon_us/mtfinish');
const data=require(path.join(root,'summary.json'));
const cards=[...data.ranks.filter(r=>r.status.startsWith('existing')),...data.cards];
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
   await page.waitForSelector('#results:not(:empty)');
   assert.equal(await page.locator('article').count(),cards.length);
   await page.locator('summary').evaluateAll(ns=>ns.forEach(n=>n.click()));
   const text=await page.innerText('main');
   assert.match(text,/172.4990234375 m/);
   assert.doesNotMatch(text,/undefined|NaN|null/);
   for(const [i,r] of cards.entries()){
    const card=page.locator('article').nth(i);
    assert.ok((await card.innerText()).includes(r.id.split('+').join(' + ')));
    assert.ok((await card.innerText()).includes(r.travel.major+' km'));
    for(const name of ['Keep','Pass','Pin']){
     const button=card.getByRole('button',{name});
     await button.evaluate(b=>b.click());
     assert.equal(await button.getAttribute('aria-pressed'),'true');
    }
   }
   for(const [value,count] of [["layouts",7],["ranks",45],["oregon",12]]){
    await page.selectOption("#view",value);
    assert.equal(await page.locator("#ledger details").count(),count);
    await page.locator("#ledger details").evaluateAll(ns=>ns.forEach(n=>n.open=true));
    assert.doesNotMatch(await page.innerText("#ledger"),/undefined|NaN|null/);
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   }
   assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   await page.reload();
   await page.waitForSelector('#results:not(:empty)');
   assert.equal(await page.locator('button[aria-pressed=true]').count(),2*cards.length);
   assert.deepEqual(errors,[]);
   console.log(width,'review blocks',cards.length);
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
