const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
(async()=>{
  const browser=await require('playwright').chromium.launch({channel:'chrome'});
  try {
    for(const width of [390,1280]){
      const page=await browser.newPage({viewport:{width,height:840}});
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('**/*',r=>{
        const u=new URL(r.request().url()), file=path.resolve(root,'.'+u.pathname);
        if(u.origin!=='https://land.test'||!file.startsWith(root+path.sep)||!fs.existsSync(file)) return r.abort();
        return r.fulfill({path:file});
      });
      await page.goto('https://land.test/index.html?plot=HON-028#snowrecon-honshu',{waitUntil:'domcontentloaded'});
      const panel=page.locator('#closedSearch');
      await panel.locator('summary').click();
      const content=await panel.innerText();
      assert.match(content,/4 tested here · none qualify/);
      assert.match(content,/15\.600000000000023 m relief/);
      assert.match(content,/19 windows remain unchecked/);
      assert.ok(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth&&document.body.scrollWidth<=innerWidth));
      assert.deepEqual(errors,[]);
      console.log('HON-028 closed search OK',width);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
