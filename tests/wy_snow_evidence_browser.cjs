// Deep-link every diagnostic inside the normal Wyoming Plot Swipe tab.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path');
const root = path.resolve('docs');
const {rows} = require('../docs/snowrecon_us/wyoming/snow-evidence.json');

async function check(browser,width) {
  const page=await browser.newPage({viewport:{width,height:844},hasTouch:width===390});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*', route=>{
    const u=new URL(route.request().url()), file=path.resolve(root,'.'+u.pathname);
    if(u.origin!=='https://land.test'||!file.startsWith(root+path.sep)||!fs.existsSync(file))return route.abort();
    return route.fulfill({path:file});
  });
  for(const row of rows){
    const url='https://land.test/index.html?plot='+row.snowrecon_id+'#snowrecon-wyoming';
    await page.goto(url,{waitUntil:'domcontentloaded'});
    await page.waitForSelector('#snowPinBtn',{timeout:10000});
    assert.ok((await page.innerText('.snow-progress')).includes(row.snowrecon_id));
    const text=await page.innerText('#triageCard'), s=row.wy_snow;
    assert.ok(text.includes('Snow evidence: no qualifying fit (R0 n='+s.n0+', R2 n='+s.n2+')'));
    assert.ok(text.includes(s.nearest.id+' · '+s.nearest.snow_days.toFixed(1)+' vs 113 days'));
    assert.ok(text.includes(s.floor_needed_m.toFixed(2)+' m'));
    assert.ok(!text.includes('undefined'));
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    for(const id of ['triKeep','triSkip','snowPinBtn'])assert.ok(await page.locator('#'+id).isVisible());
  }
  assert.deepEqual(errors,[]);
  console.log(width,'six Wyoming snow cards OK');
  await page.close();
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try{for(const width of [390,1280])await check(browser,width);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
