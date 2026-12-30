const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve('docs');
const deck='fs-edge';
const cards=require('../docs/snowrecon_us/fs-edge/mt-corners/cards.json');
const rows=require('../docs/snowrecon_us/fs-edge/mt.json').rows.filter(row=>cards[row.snowrecon_id]);
assert.equal(rows.length,9);
const benchmark=rows[0];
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
      const visit=async row=>{
        await page.goto('https://land.test/index.html?plot='+row.snowrecon_id+'#snowrecon-'+deck,{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),row.snowrecon_id);
        await page.waitForSelector('#snowMap path.review-member[stroke="#ffffff"]');
        const details=page.locator('[data-mt-corners]');
        await details.locator('summary').click();
        const text=await details.innerText();
        for(const line of cards[row.snowrecon_id].lines) assert.ok(text.includes(line),line);
        assert.ok((await details.locator('a').getAttribute('href')).endsWith('/'+row.snowrecon_id+'.json'));
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      };
      for(const row of rows){
        await visit(row);
        const travel=await page.locator('.snow-access').textContent();
        for(const label of ['Nearest strip','Public airport','Scheduled airline','Major hub','Town or city','City 50k+','City 100k+'])assert.ok(travel.includes(label),label);
      }
      await visit(benchmark);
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
      assert.equal(await page.evaluate(id=>SnowReconMap.exportObject().plots[id].pins[0].text,benchmark.snowrecon_id),'Review approach');
      assert.deepEqual(errors,[]);
      await page.close();
      console.log(width,'px verified');
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
