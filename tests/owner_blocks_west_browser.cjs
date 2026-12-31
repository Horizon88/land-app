const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve('docs');
const {rows} = JSON.parse(fs.readFileSync(path.join(root,'snowrecon_us/owner-blocks/west/id/layouts.json')));
const benchmark = rows.find(r=>r.snowrecon_id==='OBW-ID-D3FC52A63B4DA93F');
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
        await page.goto('https://land.test/index.html?plot='+row.snowrecon_id+'#snowrecon-owner-blocks',{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),row.snowrecon_id);
        await page.waitForSelector('#snowMap path.review-member[stroke="#ffffff"]');
        await page.waitForSelector('#snowMap path.study-return');
        await page.waitForSelector('#snowMap path.private-road');
        const text=await page.innerText("#triageCard");
        assert.ok(text.toLowerCase().includes(row.tier)&&text.includes(String(row.return_m)),row.snowrecon_id+" "+row.tier+" "+row.return_m);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        return text;
      };
      const wa=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_us/owner-blocks/west/wa/layouts.json'))).rows;
      const review=await visit(wa.find(r=>r.tier==='steep terrain review'));
      assert.ok(review.includes('contiguity (no owner field)'));
      const ut=JSON.parse(fs.readFileSync(path.join(root,'snowrecon_us/owner-blocks/west/ut/layouts.json'))).rows;
      const rich=ut.find(r=>r.tier==='pass'&&!r.known_site_variant);
      for(const row of [rich,benchmark]){
        await visit(row);
        const panel=page.locator('[data-dd-new]');
        assert.equal(await panel.count(),1);
        const lines=await panel.innerText();
        for(const label of ['Winter road','Recorded owner type','Mapped easement coverage','Land exchange and deed restrictions','Sale status',
          row===rich?'common ownership unknown':'company or llc',row===rich?'16.91 km':'no verified plow connection']) assert.ok(lines.includes(label),label);
        assert.ok((await panel.locator('a').getAttribute('href')).endsWith(row.snowrecon_id+'.json'));
      }
      const text=await page.innerText("#triageCard");
      for(const label of ['149.95263671875 m','0.04736328125 m short','Same-owner block','weakened','149.9532470703125 m','0.0467529296875 m short','winter access',String(benchmark.vertical_m)]) assert.ok(text.includes(label),label);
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
