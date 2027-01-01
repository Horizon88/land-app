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
      await page.goto('https://land.test/snowrecon_us/park101/index.html');
      const cards=page.locator('article');
      await cards.first().waitFor();
      assert.equal(await cards.count(),9);
      assert.equal(await page.locator('tbody tr').count(),3);
      for(const link of await cards.getByRole('link').all())assert.match(await link.getAttribute('href'),/maps\?q=\d+\.\d+,-\d+\.\d+$/);
      assert.equal(await page.locator('#carbon article').count(),8);
      assert.match(await page.locator('#status').innerText(),/8 of 8 pending lidar/);
      assert.match(await page.locator('#carbon article').first().innerText(),/built, high value/);
      const first=cards.first();
      const keep=first.getByRole('button',{name:'Keep'}),pass=first.getByRole('button',{name:'Pass'});
      await keep.click();
      assert.equal(await keep.getAttribute('aria-pressed'),'true');
      await pass.click();
      assert.equal(await keep.getAttribute('aria-pressed'),'false');
      await page.reload();
      await pass.waitFor();
      assert.equal(await pass.getAttribute('aria-pressed'),'true');
      assert.match(await first.getByRole('link').getAttribute('href'),/^https:\/\/www.google.com\/maps\?q=/);
      await first.locator('summary').click();
      assert.match(await first.innerText(),/Airstrip/);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
