// Run with Playwright from the repository root. No remote tiles or services.
const {chromium}=require('playwright');
const assert=require('node:assert/strict'), path=require('node:path'), fs=require('node:fs');
const root=path.resolve('docs'), origin='https://land.test/';
const {rejected:rows}=require('../docs/snowrecon_us/alaska/matsu.json');
const first=rows.find(r=>r.tier==='discretion')||rows[0];
const other=rows[1];
async function check(browser,width){
  const page=await browser.newPage({viewport:{width,height:844}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',r=>{
    const u=new URL(r.request().url()), file=path.resolve(root,'.'+u.pathname);
    if(!u.href.startsWith(origin)||r.request().resourceType()==='image') return r.abort();
    if(file.startsWith(root+path.sep)&&fs.existsSync(file)) return r.fulfill({path:file});
    return r.fulfill({status:404});
  });
  const progress=page.locator('.snow-progress');
  async function open(row){
    await page.goto(origin+'index.html?plot='+row.snowrecon_id+'#snowrecon-alaska',{waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowPinBtn');
    assert.ok((await progress.innerText()).includes(row.snowrecon_id));
  }
  try{
    await page.goto(origin+'index.html#snowrecon-alaska',{waitUntil:'domcontentloaded'});
    await page.locator('#snowRejected').waitFor({state:'attached'});
    if (await page.locator('details:not([open]):has(#snowRejected)').count())
      await page.locator('details:has(#snowRejected) > summary').click();
    await page.locator('#snowRejected').check();
    await page.waitForSelector('#snowPinBtn');
    await open(first);
    await page.waitForSelector('#snowMap path.review-member[stroke="#ffffff"]');
    await page.waitForSelector('#snowMap path.review-neighbors[stroke="#ffffff"]');
    await page.waitForSelector('.snow-steepness canvas',{state:'attached'});
    const text=await page.innerText('#triageCard');
    assert.ok(text.includes('2022 borough'));
    for(const row of rows){
      if(row!==first) await open(row);
      const card=await page.innerText('#triageCard');
      assert.ok(card.includes(row.parcels.length+' lots'));
      assert.ok(card.includes('Relief '+row.drop.toFixed(1)+' m'));
      assert.ok(card.includes('Return '+row.return_15_25_m.toFixed(1)+' m'));
      assert.doesNotMatch(card,/\d+\.\d{3,} m\b/);
    }
    await open(first);
    assert.ok(await page.locator('#triageCard').evaluate(el=>el.scrollWidth<=el.clientWidth));
    if(await page.locator('#snowHint').isVisible()) await page.click('#snowHint');
    await page.click('#snowPinBtn');
    await page.locator('#snowMap').click({position:{x:170,y:121},force:true});
    await page.locator('.snow-pin-input').fill('Check access');
    await page.click('.snow-pin-save');
    await page.click('#triKeep');
    await open(other);
    assert.match(await page.innerText('#triageCard'),/Southcentral · R0 unverified/);
    await page.click('#triSkip');
    await page.reload({waitUntil:'domcontentloaded'});
    await open(first);
    assert.match(await progress.innerText(),/Kept/);
    await page.locator('.snow-pin').click();
    assert.equal(await page.locator('.snow-pin-text').innerText(),'Check access');
    await open(other);
    assert.match(await progress.innerText(),/Passed/);
    assert.deepEqual(errors,[]);
    console.log(width,'Plot Swipe boundaries, steepness, decisions and pin OK');
  } finally {await page.close();}
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try{for(const width of [390,1280]) await check(browser,width);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
