const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve('docs');
const wide=process.argv.includes('--windows');
const deck=wide?'owner-windows':'owner-blocks';
const {rows} = JSON.parse(fs.readFileSync(path.join(root,'snowrecon_us',deck,'layouts.json')));
const benchmark = wide ? rows.find(r=>r.cat_line.length && r.descent.length) : rows.find(r=>r.snowrecon_id==='MT-4794AFC2C63919B1');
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
        assert.ok(text.includes(row.tier)&&text.includes(String(row.return_m)));
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        return text;
      };
      for(const row of rows.filter(r=>r.tier==='discretion'&&!r.gates.steep.pass)){
        const warning=await visit(row);
        assert.ok(warning.includes('steep terrain review'));
        assert.ok(warning.includes((-row.shortfall.margin)+' m short of 150 m'));
      }
      if(wide){
        const linked=await visit(rows.find(r=>r.snowrecon_id==='CW-MT-25033610101010000'));
        assert.ok(linked.includes('Yellowstone Club'));
        const near=await visit(rows.find(r=>r.parcel==='25042535101010000 + 25042536101010000'));
        assert.ok(near.includes('Big Sky Resort')&&near.includes('steep terrain review'));
      }else{
        await visit(rows.find(r=>r.tier==='discretion'));
        await visit(rows.find(r=>!r.same_owner&&r.tier==='pass'));
      }
      const text=await visit(benchmark);
      if(!wide) for(const label of ['0.1783 m','70.097 m²','commercial development','sustained steep terrain']) assert.ok(text.includes(label),label);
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
