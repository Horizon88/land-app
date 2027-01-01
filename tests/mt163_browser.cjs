const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const root=path.resolve('docs/snowrecon_us/report-ready');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const width of [390,1280]){
   const page=await browser.newPage({viewport:{width,height:860}});
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',route=>{
    const file=path.basename(new URL(route.request().url()).pathname);
    return /^mt-43159405-(163\.html|(?:primary|alternative|[018])\.webp)$/.test(file)?route.fulfill({path:path.join(root,file)}):route.abort();
   });
   await page.goto('https://land.test/mt-43159405-163.html');
   for(const [i,days] of ['16.549615801234065','18.460137189640538','4.081928655629677','9.753691645594234','6.224866127581905'].entries()){
    await page.locator('#options button').nth(i).click();
    const card=page.locator('article:visible');
    assert.equal(await card.count(),1);
    assert.ok((await card.innerText()).includes(days));
    assert.ok(await card.locator('img').evaluate(x=>x.complete&&x.naturalWidth>400));
    for(const name of ['Keep','Pass','Pin']){
      const b=card.getByRole('button',{name});
      await b.click();
      assert.equal(await b.getAttribute('aria-pressed'),'true');
    }
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
   }
   const current=await page.innerText('body');
   const freeze=page.locator('h2').filter({hasText:'free_sources_exhausted'}).locator('xpath=following-sibling::table[1]');
   assert.equal(await freeze.locator('tbody tr').count(),10);
   assert.equal(await freeze.locator('th').nth(1).textContent(),'Reopen if');
   assert.ok(!current.includes('13 await lidar'));
   for (const witness of ['free_sources_exhausted','The road layer becomes readable','232113','181.16845703125','352.89999161346134','Withdrawn lands in Federal ownership','45804.620021632036']) assert.ok(current.includes(witness),witness);
   assert.equal(await page.locator('h2').filter({hasText:'Final 13 layouts'}).locator('xpath=following-sibling::table[1]//tbody/tr').count(),13);
   await page.locator('summary').click();
   const report=await page.innerText('body');
   for (const evidence of ['16.549615801234065','249.711181640625','8987.5974874852','132 after','no_record_found']) assert.ok(report.includes(evidence));
   assert.equal(await page.locator('details table:last-of-type tbody tr').count(),12);
   assert.doesNotMatch(await page.innerText('body'),/\b(?:undefined|NaN|null|lead)\b/i);
   await page.reload();
   assert.equal(await page.locator('.actions button[aria-pressed=true]').count(),10);
   assert.deepEqual(errors,[]);
   console.log(width,'five options and crossing tables verified');
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
