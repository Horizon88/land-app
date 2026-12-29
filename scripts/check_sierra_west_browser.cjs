const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try {
    for(const width of [390,1280]){
      const page=await browser.newPage({viewport:{width,height:870},hasTouch:true});
      const root=path.resolve('docs'),errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('https://land.test/**', route=>{
        const file=path.resolve(root,'.'+new URL(route.request().url()).pathname);
        return file.startsWith(root+path.sep)&&fs.existsSync(file)
          ? route.fulfill({path:file}):route.fulfill({status:404});
      });
      await page.goto('https://land.test/index.html#snowrecon-sierra-west',{waitUntil:'domcontentloaded'});
      for (const reload of [false,true]) {
        if (reload) await page.reload({waitUntil:'domcontentloaded'});
        await page.locator('#sierraResult').waitFor({timeout:18000});
        assert.match(await page.locator('#sierraResult').innerText(),/15 records screened/);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      console.log(width,'Sierra West result persisted');
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
