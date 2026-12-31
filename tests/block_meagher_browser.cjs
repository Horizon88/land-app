const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const root = path.resolve('docs');

const lines=require('../docs/snowrecon_us/block-meagher.json');
const rows=Object.keys(lines);
assert.equal(rows.length,2);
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
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+(id.startsWith('MT-')?'swan-bigbelt':'owner-blocks'),{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),id,{timeout:12000});
        const note=page.locator('[data-block-review]');
        await note.locator('summary').click();
        assert.ok(await note.isVisible());
        assert.ok((await note.innerText()).includes(lines[id]),id);
        if(id.startsWith('OBW-')){
          const story=await page.locator('.snow-story').first().innerText();
          assert.match(story,/1 m lidar return drops 149\.95 m, 0\.05 m short of 150 m/);
          assert.doesNotMatch(story,/150\.38|Failed intermediate checks|\d+\.\d{3,}/);
          assert.match(await note.innerText(),/return 149\.9532470703125 m — 0\.0467529296875 m under 150 m/);
          assert.match(story,/discretionary review only/);
          assert.doesNotMatch(story,/passed the terrain screen/);
          assert.ok(lines[id].includes('return 149.9532470703125 m'));
          assert.ok(lines[id].includes('0.0467529296875 m under 150 m'));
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
