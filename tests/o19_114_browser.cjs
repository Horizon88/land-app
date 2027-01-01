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
      await page.goto('https://land.test/snowrecon_us/report-ready/mt-o19-native.html');
      const first=page.locator('article')
      assert.match(await first.innerText(), /terrain gates met .*open:/)
      assert.match(await first.getByText('Base pin').getAttribute('href'), /maps\?q=46\./)
      assert.equal(await page.locator('article').count(),1)
      assert.equal(await page.locator('table').first().locator('tbody tr').count(),10)
      assert.match(await first.innerText(),/172.4990234375 m/)
      for(const name of ['Return head'])assert.match(await first.getByText(name).getAttribute('href'),/maps\?q=46\./)
      assert.match(await page.locator('body').innerText(),/start_below_floor/)
      assert.match(await first.innerText(),/11.299598532890144 modeled days/)
      for(const [heading,count] of [['Road records beyond',7],['Twelve additional',12]]){
        const section=page.getByRole('heading',{name:new RegExp(heading)})
        assert.equal(await section.locator('xpath=following-sibling::table[1]//tbody/tr').count(),count)
      }
      assert.match(await page.locator('body').innerText(),/46 queued layouts/)
      await page.locator('details summary').filter({hasText:'All crossing intervals'}).click()
      assert.equal(await page.locator('details[open] tbody tr').count(),100)
      assert.match(await page.locator('body').innerText(),/X43/)
      assert.equal(await page.locator('#floor').count(),1)
      assert.equal(await page.locator('svg').count(),1)
      assert.doesNotMatch(await page.locator('body').innerText(),/lead/i)
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
      await first.getByRole('button',{name:'Keep'}).click()
      await first.getByRole('button',{name:'Pass'}).click()
      await page.reload()
      assert.equal(await first.getByRole('button',{name:'Pass'}).getAttribute('aria-pressed'),'true')
      for(const u of await page.locator('a').evaluateAll(as=>as.map(a=>a.href).filter(x=>x.startsWith('https://land.test'))))assert.equal(await page.evaluate(async u=>(await fetch(u)).status,u),200)
      assert.match(await page.locator('body').innerText(),/free_sources_exhausted/)
      await page.getByText('Idaho continuation').click()
      assert.match(await page.locator('article').innerText(),/117.040771484375 m/)
      assert.equal(await page.locator('table').nth(1).locator('tbody tr').count(),15)
      assert.equal(await page.locator('article a[href*="maps?q=44."]').count(),4)
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
      for(const name of ['Keep','Pass'])await page.getByRole('button',{name}).click()
      await page.reload()
      assert.equal(await page.getByRole('button',{name:'Pass'}).getAttribute('aria-pressed'),'true')
      for(const u of await page.locator('a').evaluateAll(as=>as.map(a=>a.href).filter(x=>x.startsWith('https://land.test'))))assert.equal(await page.evaluate(async u=>(await fetch(u)).status,u),200)
      assert.deepEqual(errors,[])
      console.log(width,'ok')
      await page.close()
    }
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
