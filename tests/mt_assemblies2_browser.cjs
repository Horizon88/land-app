const {waitForWhiteParcelRings} = require('./parcel_outlines.cjs');
// Run with Playwright from the repository root. No remote tiles or services.
const {chromium}=require('playwright');
const assert=require('node:assert/strict'), path=require('node:path'), fs=require('node:fs');
const root=path.resolve('docs'), origin='https://land.test/';
const {rows}=require('../docs/snowrecon_us/mt-assemblies-2/index.json');
const first=rows.find(r=>r.tier==='discretion')||rows[0];
const other=rows.find(r=>r.passed);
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
    await page.goto(origin+'index.html?plot='+row.snowrecon_id+'#snowrecon-mt-assemblies-2',{waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowPinBtn');
    assert.ok((await progress.innerText()).includes(row.snowrecon_id));
  }
  try{
    await open(first);
    await page.waitForSelector('#snowMap path[stroke="#ffffff"][stroke-width="3"]');
    await waitForWhiteParcelRings(page);
    await page.waitForSelector('.snow-steepness canvas',{state:'attached'});
    if(first.tier==='discretion'){
      const note=first.calibration.shortfall;
      const text=await page.innerText('#triageCard');
      assert.ok(text.includes(note.value+' m · '+(-note.margin)+' m short'));
      assert.ok(text.includes(first.vert_above_snowline_m+' m'));
    }
    if(await page.locator('#snowHint').isVisible()) await page.click('#snowHint');
    await page.click('#snowPinBtn');
    await page.locator('#snowMap').click({position:{x:170,y:121},force:true});
    await page.locator('.snow-pin-input').fill('Check access');
    await page.click('.snow-pin-save');
    await page.click('#triKeep');
    await open(other);
    assert.match(await page.innerText('#triageCard'),/Extension of an existing #240 pass site · ASM-MT-/);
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
