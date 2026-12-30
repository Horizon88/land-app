const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve('docs');
const deck='fs-edge';
const rows=['wa-south','ut','or','nv','id','wy'].flatMap(st=>JSON.parse(fs.readFileSync(path.join(root,'snowrecon_us',deck,st+'.json'))).rows);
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
        await page.waitForSelector('#snowMap path.study-return');
        await page.waitForSelector('#snowMap path.private-road');
        const text=await page.innerText('#triageCard');
        assert.ok(text.includes(row.tier.replaceAll('_',' '))&&text.includes(String(row.return_m)));
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        return text;
      };
      for(const row of rows){
        const text=await visit(row);
        assert.ok(text.includes(row.block_id));
        if(row.snowrecon_id===benchmark.snowrecon_id) assert.ok(text.includes(row.lidar_followup)&&text.includes('pending lidar'));
        if(row.block_basis){
          assert.ok(text.includes(row.block_basis) && !text.includes('Same-owner block'));
          assert.ok(text.includes(String(row.vertical_m)));
          if(row.tier==='near') assert.ok(text.includes(String(-row.margin)));
        }
        if(/-(ID|WY)-/.test(row.snowrecon_id)) assert.ok(row.lidar_followup && text.includes(row.lidar_followup));
        if(row.shortfall) assert.ok(text.includes((-row.shortfall.margin)+' m short of 150 m'));
        if(row.lidar_audit){
          for(const line of row.lidar_audit)assert.ok(text.includes(line),line);
          assert.ok(!text.includes('not checked (10 m only)'));
        }
        const travel=await page.locator('.snow-access').textContent();
        for(const label of ['Nearest strip','Public airport','Scheduled airline','Major hub','Town or city','City 50k+','City 100k+'])assert.ok(travel.includes(label),label);
      }
      await visit(benchmark);
      assert.match(await page.innerText('#forestEdgeNotice'),/Colorado .*13 of 15.*Monarch Mountain and Wolf Creek/);
      await page.locator('#snowPinBtn').click();
      await page.locator('#snowMap').click({position:{x:170,y:120},force:true});
      await page.locator('.snow-pin-input').fill('Review approach');
      await page.locator('.snow-pin-save').click();
      await page.locator('#triKeep').click();
      await visit(rows[1]);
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
