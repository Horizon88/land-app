const {chromium} = require('playwright');
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict');
const root = path.resolve('docs');
const cards = require('../docs/snowrecon_us/exposure.json');
(async()=>{
  const browser = await chromium.launch({channel:'chrome'});
  try {
    for(const width of [390,1280]){
      const page=await browser.newPage({viewport:{width,height:844}});
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('**/*',route=>{
        const url=new URL(route.request().url());
        if(url.origin!=='https://land.test')return route.abort();
        const file=path.resolve(root,'.'+url.pathname);
        return file.startsWith(root+path.sep)&&fs.existsSync(file)?route.fulfill({path:file}):route.fulfill({status:404});
      });
      for(const [id,deck] of [['MT-4794AFC2C63919B1','owner-blocks'],['FSE-34-MT-26204E9DEC3F3986','fs-edge'],['UT-CACHE-16-086-0001--16-086-0009','utah']]){
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+deck,{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),id,{timeout:12000});
        const panel=page.locator('[data-us-exposure]');
        await panel.locator('summary').click({timeout:5000});
        const text=await panel.innerText();
        assert.ok(text.includes(cards[id].summary),id);
        assert.ok(text.includes('exposure figures, not a hazard rating'));
        for(const alt of cards[id].alternatives)assert.ok(text.includes(alt),alt);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        console.log(width,id);
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})();
