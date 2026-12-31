const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {
    for(const width of [390,1280]){
      const page=await browser.newPage({viewport:{width,height:850}});
      page.setDefaultTimeout(90000);
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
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
      await page.goto('https://land.test/snowrecon_us/inholdings70/index.html');
      await page.waitForSelector('article');
      assert.equal(await page.locator('article').count(),12);
      await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert.match(await page.locator('article').first().innerText(),/103.78515625/);
      assert.match(await page.locator('article').last().innerText(),/RESORT OR CLUB LAND/i);
      await page.locator('nav').getByText('WY',{exact:true}).first().click();
      assert.equal(await page.locator('article:visible').count(),7);
      const a=page.locator('article:visible').first();
      await a.getByText('Keep').click();
      await a.getByText('Pass',{exact:true}).click();
      await a.getByText('Pin',{exact:true}).click();
      const id=await a.getAttribute('id');
      assert.ok(page.url().endsWith('#'+id));
      await page.reload();
      await page.waitForSelector('#'+id);
      assert.equal(await page.locator('#'+id+' button[aria-pressed=true]').innerText(),'Pass');
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
