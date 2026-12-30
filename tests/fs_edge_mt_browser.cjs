const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve('docs');
const deck='fs-edge';
const rows=['mt','id-counties'].flatMap(st=>JSON.parse(fs.readFileSync(path.join(root,'snowrecon_us',deck,st+'.json'))).rows);
const deep=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_us',deck,'deep-3.json')));
rows.push(deep.monte_cristo);
const benchmark=rows.find(v=>v.area.endsWith(', ID') && v.tier==='discretion');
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
        // A vertical SVG path has zero bounding-box width but a visible stroke.
        for(const selector of ['path.study-return','path.private-road']){
          const route=page.locator('#snowMap '+selector).first();
          await route.waitFor({state:'attached'});
          assert.ok(await route.evaluate(p=>p.getTotalLength()>0 && getComputedStyle(p).visibility==='visible' && Number(p.getAttribute('stroke-opacity'))>0));
        }
        const text=await page.innerText('#triageCard');
        assert.ok(text.includes(row.tier.replaceAll('_',' '))&&text.includes(String(row.return_m)));
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        return text;
      };
      for(const row of rows){
        console.log(width,row.snowrecon_id);
        const text=await visit(row);
        assert.ok(text.includes(row.block_id));
        if(row.snowrecon_id==='FSE-12-MT-E0EBF246D0D6F66C') assert.ok(text.includes('No ground outside mapped easements'));
        if(row.snowrecon_id==='FSE-6-MT-13EA6937E34E8E9D') assert.ok(text.includes('153.733154296875 m'));
        if(row.area.endsWith(', ID')){
          assert.ok(text.includes(row.lidar_followup));
          if(row.lots[0].startsWith("Boundary:")){
            assert.ok(row.lidar_audit.length>=3);
            for(const line of row.lidar_audit) assert.ok(text.includes(line),line);
          }
          for(const line of row.dd_lines||[]) assert.ok(text.includes(line),line);
        }
        if(deep.lines[row.snowrecon_id]){
          for(const line of deep.lines[row.snowrecon_id]) assert.ok(text.includes(line),line);
          if(row.snowrecon_id===deep.monte_cristo.snowrecon_id)assert.ok(text.includes('SR-39 seasonal closure'));
        }else if(row.area.endsWith(', MT') && row.tier==='pass' && row.lidar_class==='confirmed'){
          assert.equal(row.dd_lines.length,6);
          for(const line of row.dd_lines) assert.ok(text.includes(line),line);
          assert.ok(text.includes(row.dd_date));
          assert.ok(!text.includes('winter access and sale status unknown.'));
        }
        if(row.shortfall) assert.ok(text.includes((-row.shortfall.margin)+' m short of 150 m'));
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
