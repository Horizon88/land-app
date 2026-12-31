const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve('docs');
const handoff=require('../data/snowrecon_us_owner_travel/handoff.json');
const rows=Object.values(handoff).flatMap(x=>x.parents);
const benchmark='OBW-ID-D3FC52A63B4DA93F';
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {
    for(const width of [390,1280]){
      const page=await browser.newPage({viewport:{width,height:844}});
      const errors=[];
      page.on('pageerror',error=>errors.push(error.message));
      await page.route('**/*',route=>route.abort());
      await page.route('https://land.test/**',route=>{
        const file=path.resolve(root,'.'+new URL(route.request().url()).pathname);
        if(!file.startsWith(root+path.sep)||!fs.existsSync(file))return route.fulfill({status:404});
        return route.fulfill({path:file});
      });
      const visit=async id=>{
        const tab=id.startsWith('MT-')?'swan-bigbelt':'owner-blocks';
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),id,{timeout:12000});
        const panel=page.locator('[data-layout-comparison]');
        const text=await panel.innerText({timeout:5000});
        const layout=Object.values(handoff).find(x=>x.parents.includes(id));
        for(const part of [...layout.lots,'Getting there','major airport','city 100k+','pending (owned elsewhere)','Owner class']) assert.ok(text.includes(part),part);
        if(id===benchmark)assert.match(text,/Discretion only.*149\.9532470703125 m · 0\.0467529296875 m short/);
        if(id.startsWith('OBW-UT'))assert.match(text,/Steep terrain review/);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      };
      for(const id of rows)await visit(id);
      await visit(benchmark);
      await page.waitForSelector('#snowMap path.review-member');
      await page.locator('#snowPinBtn').click();
      await page.locator('#snowMap').click({position:{x:170,y:120},force:true});
      await page.locator('.snow-pin-input').fill('Review approach');
      await page.locator('.snow-pin-save').click();
      await page.locator('#triKeep').click();
      await page.locator('#triSkip').click();
      await page.reload({waitUntil:'domcontentloaded'});
      await page.waitForSelector('#snowKept');
      assert.equal(await page.innerText('#snowKept'),'Kept 1');
      assert.equal(await page.innerText('#snowPassed'),'Passed 1');
      await visit(benchmark);
      await page.waitForSelector('#snowMap .snow-pin');
      assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,benchmark),'Review approach');
      assert.deepEqual(errors,[]);
      await page.close();
      console.log(width,'px verified');
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
