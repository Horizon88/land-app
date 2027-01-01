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
      await page.goto('https://land.test/snowrecon_us/reach109/index.html');
      const cards=page.locator('article')
      await page.waitForSelector('#views button[aria-pressed=true]')
      assert.equal(await cards.count(),35)
      assert.equal(await page.locator('#stops tr').count(),39)
      assert.equal(await page.locator('#targets tr').count(),6)
      assert.equal(await page.locator('#lots tr').count(),6)
      const captures=new Set()
      for(const name of ['Short loop','Original','Approach']){
        const tab=page.getByRole('button',{name,exact:true})
        await tab.click()
        assert.equal(await tab.getAttribute('aria-pressed'),'true')
        captures.add(await page.locator('canvas').evaluate(c=>c.toDataURL().length))
      }
      assert.equal(captures.size,3)
      await page.locator('#cat').uncheck()
      await page.locator('details summary').first().click()
      await page.locator('#which').selectOption('original')
      await page.locator('#cell').fill('1938')
      assert.match(await page.locator('#detail').innerText(),/aspect/)
      for(const link of await cards.getByRole('link').all())assert.match(await link.getAttribute('href'),/maps\?q=\d+\.\d+,-\d+\.\d+$/)
      const first=cards.first()
      await first.locator('summary').click()
      assert.match(await first.innerText(),/Airstrip/)
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
      await first.getByRole('button',{name:'Keep'}).click()
      await first.getByRole('button',{name:'Pass'}).click()
      await page.reload()
      await page.waitForSelector('#views button[aria-pressed=true]')
      assert.equal(await first.getByRole('button',{name:'Pass'}).getAttribute('aria-pressed'),'true')
      assert.match(await page.locator('aside').first().innerText(),/not a lead/)
      for(const u of await page.locator('footer a').evaluateAll(as=>as.map(a=>a.href)))assert.equal(await page.evaluate(async u=>(await fetch(u)).status,u),200)
      assert.deepEqual(errors,[])
      console.log(width,'ok')
      await page.close()
    }
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
