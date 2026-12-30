// Exercise both boroughs through Plot Swipe using local assets only.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const names=['fairbanks','anchorage'];
async function check(browser,width){
  const page=await browser.newPage({viewport:{width,height:844},hasTouch:width===390});
  const errors=[], seen=new Set();
  page.on('pageerror',err=>errors.push(err.message));
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());
    if(url.origin!=='https://land.test'||route.request().resourceType()==='image') return route.abort();
    const file=path.resolve(root,'.'+url.pathname);
    seen.add(url.pathname);
    if(file.startsWith(root+path.sep)&&fs.existsSync(file)) return route.fulfill({path:file});
    return route.fulfill({status:404});
  });
  try{
    const shards=names.map(name=>require('../docs/snowrecon_us/alaska/'+name+'.json'));
    const first=shards.flatMap(s=>s.rows)[0];
    const link='https://land.test/index.html'+(first?'?plot='+first.snowrecon_id:'')+'#snowrecon-alaska';
    await page.goto(link,{waitUntil:'domcontentloaded'});
    for(let n=0;n<2;n++){
      if(n) await page.reload({waitUntil:'domcontentloaded'});
      if(!first){
        await page.locator('#snowEmpty').waitFor();
        const empty=await page.locator('#snowEmpty').innerText();
        for(const shard of shards)assert.ok(empty.includes(shard.notice));
      } else {
        await page.locator('#snowPinBtn').waitFor();
        for(const id of ['triKeep','triSkip','snowPinBtn'])assert.ok(await page.locator('#'+id).isVisible());
        assert.ok((await page.innerText('#triageCard')).includes('terrain passes, snow floor not validated (AK-0)'));
      }
      for(const name of names)assert.ok(seen.has('/snowrecon_us/alaska/'+name+'.json'));
      assert.ok(await page.locator('#triageCard').evaluate(el=>el.scrollWidth<=el.clientWidth));
      assert.deepEqual(errors,[]);
      seen.clear();
    }
    const other=shards.flatMap(s=>s.rows)[1];
    const open=async row=>{
      await page.goto('https://land.test/index.html?plot='+row.snowrecon_id+'#snowrecon-alaska',{waitUntil:'domcontentloaded'});
      await page.waitForSelector('#snowPinBtn');
      assert.ok((await page.innerText('.snow-progress')).includes(row.snowrecon_id));
    };
    await page.waitForSelector('#snowMap path.review-member[stroke="#ffffff"]');
    // Wait for the packed index before checking the out-of-coverage fallback.
    await page.waitForSelector('#snowMap .leaflet-parcelContext-pane', {state:'attached'});
    await page.waitForSelector('#snowMap path.review-neighbors[stroke="#ffffff"]');
    await page.waitForSelector('.snow-steepness canvas',{state:'attached'});
    assert.ok((await page.innerText('#triageCard')).includes(shards[0].notice));
    if(await page.locator('#snowHint').isVisible()) await page.click('#snowHint');
    await page.click('#snowPinBtn');
    await page.locator('#snowMap').click({position:{x:170,y:121},force:true});
    await page.locator('.snow-pin-input').fill('Check access');
    await page.click('.snow-pin-save');
    await page.click('#triKeep');
    await open(other);
    await page.click('#triSkip');
    await page.reload({waitUntil:'domcontentloaded'});
    await open(first);
    assert.match(await page.innerText('.snow-progress'),/Kept/);
    await page.locator('.snow-pin').click();
    assert.equal(await page.locator('.snow-pin-text').innerText(),'Check access');
    await open(other);
    assert.match(await page.innerText('.snow-progress'),/Passed/);
    assert.deepEqual(errors,[]);
    const short=shards[1].rows.filter(r=>r.calibration.shortfall);
    assert.equal(short.length,5);
    for(const row of short){
      await open(row);
      const text=await page.innerText('#triageCard');
      assert.match(text,/Return 149.26 m · 0.74 m short of 150 m/);
      assert.doesNotMatch(text,/terrain passes/);
    }
    assert.deepEqual(errors,[]);
    console.log(width,'Alaska shards, boundaries, steepness, votes and pin persistence OK');
  } finally{await page.close();}
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try{for(const width of [390,1280])await check(browser,width);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
