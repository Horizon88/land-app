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
      await page.goto('https://land.test/snowrecon_us/return71/index.html');
      await page.waitForSelector('article');
      assert.match(await page.locator('#count').innerText(),/832 layouts/);
      await page.locator('#group').selectOption('ok');
      assert.match(await page.locator('article').first().innerText(),/121.91338469589891/);
      await page.locator('#state').selectOption('WY');
      assert.match(await page.locator('article').first().innerText(),/87.60280097355962/);
      await page.locator('#group').selectOption('ski');
      assert.equal(await page.locator('article').count(),4);
      await page.locator('section a').nth(1).click();
      await page.waitForSelector('article.pinned');
      assert.match(await page.locator('article.pinned').innerText(),/91.72036483576767/);
      await page.locator('#search').fill('18049607101010000');
      await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert.ok((await page.locator('article').first().innerText()).includes('Airstrip'));
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  }finally {await browser.close()}
})();
