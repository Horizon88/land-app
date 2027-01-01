const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {
    for(const width of [390,1280]){
      const page=await browser.newPage({viewport:{width,height:850}});
      page.setDefaultTimeout(15000);
      const errors=[];
      page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
      await page.route('**/*',route=>{
        const u=new URL(route.request().url());
        if(u.origin!=='https://land.test') return route.abort();
        const file=path.resolve(root,'.'+u.pathname);
        if(!file.startsWith(root+path.sep)||!fs.existsSync(file)){
          errors.push(u.pathname);
          return route.fulfill({status:404});
        }
        return route.fulfill({path:file});
      });
      await page.goto('https://land.test/snowrecon_us/mt96/index.html');
      await page.locator('#map image').waitFor()
      assert.equal(await page.locator('#options p').count(),35)
      for (const name of ['Ski loop','Access','Site']){
        const btn=page.getByRole('button',{name,exact:true})
        await btn.click()
        assert.equal(await btn.getAttribute('aria-pressed'),'true')
        const paths=page.locator('polyline')
        const total=await paths.count()
        assert.ok(total>=15)
        await page.locator('#cat').uncheck()
        assert.equal(await paths.count(),total-2)
        await page.locator('#cat').check()
      }
      await page.locator('summary').click()
      assert.match(await page.locator('aside').first().innerText(),/not a lead/)
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
      for (const url of await page.locator('footer a').evaluateAll(as=>as.map(a=>a.href))){
        assert.equal(await page.evaluate(async u=>(await fetch(u)).status,url),200)
      }
      assert.deepEqual(errors,[])
      console.log(width,'ok')
      await page.close()
    }
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
