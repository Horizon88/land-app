const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve('docs');
const deck='fs-edge';
const lines=require('../docs/snowrecon_us/lead-title-review.json');
const rows=['FSE-291-ID-49468D04D3066FF9','FSE-34-MT-26204E9DEC3F3986','FSE-309-WA-180C68A6D254C193'];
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
      for(const id of rows){
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-fs-edge',{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),id,{timeout:12000});
        const note=page.locator('[data-lead-title]');
        assert.ok(await note.isVisible());
        assert.ok((await note.innerText()).includes(lines[id]),id);
        if(id.startsWith('FSE-291-')){
          assert.ok(lines[id].includes('149.01953125 m return'));
          assert.ok(lines[id].includes('0.98046875 m under 150 m'));
        }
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
