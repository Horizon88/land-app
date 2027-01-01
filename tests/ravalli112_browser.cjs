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
      await page.goto('https://land.test/snowrecon_us/report-ready/ravalli-163.html');
      const first=page.locator('article')
      assert.match(await first.innerText(), /terrain gates met .*open:/)
      assert.match(await first.getByText('Base pin').getAttribute('href'), /maps\?q=46\./)
      assert.equal(await page.locator('table').count(),9)
      assert.equal(await page.locator('table').last().locator('tbody tr').count(),7)
      assert.equal(await page.locator('table').nth(6).locator('tbody tr').count(),27)
      assert.equal(await page.locator('table').nth(7).locator('tbody tr').count(),23)
      assert.match(await first.innerText(),/8.511692958363282/)
      assert.equal(await page.locator('svg').count(),1)
      assert.doesNotMatch(await page.locator('body').innerText(),/lead/i)
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
      await first.getByRole('button',{name:'Keep'}).click()
      await first.getByRole('button',{name:'Pass'}).click()
      await page.reload()
      assert.equal(await first.getByRole('button',{name:'Pass'}).getAttribute('aria-pressed'),'true')
      for(const u of await page.locator('a').evaluateAll(as=>as.map(a=>a.href).filter(x=>x.startsWith('https://land.test'))))assert.equal(await page.evaluate(async u=>(await fetch(u)).status,u),200)
      assert.deepEqual(errors,[])
      console.log(width,'ok')
      await page.close()
    }
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
