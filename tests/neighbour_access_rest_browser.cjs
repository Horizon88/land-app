const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve('docs');
const sites=require('../data/snowrecon_us_neighbour_access_rest.json').sites;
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
      for(const id of Object.keys(sites)){
        const deck=id.startsWith('NV-')?'nevada':'fs-edge';
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+deck,{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),id,{timeout:12000});
        const text=await page.innerText('#triageCard');
        assert.ok(text.includes('Neighbour review'),id);
        const rows=sites[id].layouts;
        if(rows.length>1) assert.ok(text.includes(rows.length+' layouts'));
        if(rows[0].metrics) assert.ok(text.includes(String(rows[0].metrics.return_m)));
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        assert.ok((await page.textContent('.snow-access')).includes('Major hub'));
        console.log(width,id);
      }
      assert.deepEqual(errors,[]);
      await page.close();
      console.log(width,'px verified');
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
