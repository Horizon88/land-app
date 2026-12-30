const {chromium}=require('playwright');
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const root=path.resolve('docs'), prefix='../docs/snowrecon_us/wy-ranch/';
const original=require(prefix+'index.json'), delta=require(prefix+'rescreen.json');
async function check(browser,width){
  const page=await browser.newPage({viewport:{width,height:844},hasTouch:width===390});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{
    const url=new URL(route.request().url()),file=path.resolve(root,'.'+url.pathname);
    if(url.origin!=='https://land.test'||!file.startsWith(root+path.sep)||!fs.existsSync(file))return route.abort();
    return route.fulfill({path:file});
  });
  for(const w of delta.windows){
    const row=original.rows.find(r=>r.zone===w.name);
    await page.goto('https://land.test/index.html?plot='+row.snowrecon_id+'#snowrecon-wy-ranch',{waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowPinBtn',{timeout:10000});
    assert.ok((await page.innerText('.snow-progress')).includes(row.snowrecon_id));
    const text=await page.innerText('#triageCard');
    assert.ok(text.includes('Absaroka rescreen · report only'));
    assert.ok(text.includes(w.old_floor_m.toFixed(2)+' → '+w.new_floor_m.toFixed(2)+' m'));
    assert.ok(text.includes(w.eligible_band_parcels.length+' eligible parcels'));
    assert.ok(text.includes(row.tier+' · '+row.binding_gate));
    for(const id of ['triKeep','triSkip','snowPinBtn'])assert.ok(await page.locator('#'+id).isVisible());
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  }
  assert.deepEqual(errors,[]);
  await page.close();
  console.log(width,'both Absaroka windows and published tiers OK');
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try{for(const width of [390,1280])await check(browser,width);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
