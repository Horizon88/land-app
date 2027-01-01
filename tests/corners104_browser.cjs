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
      await page.goto('https://land.test/snowrecon_us/corners104/index.html');
      const cards=page.locator('article');
      await cards.first().waitFor();
      assert.equal(await cards.count(),14);
      assert.equal(await page.locator('#batches tr').count(),20);
      assert.equal(await page.locator('#blocks tr').count(),19);
      const flags=(await page.locator('article,#excluded p').allTextContents()).map(t=>Number(t.includes('not a lead: resort or club land')));
      assert.deepEqual(flags,[...Array(14).fill(0),...Array(12).fill(1)]);
      assert.match(await cards.first().innerText(),/241.3802490234375/);
      assert.match(await page.locator('aside').innerText(),/1,215.5848864151455/);
      for(const link of await cards.getByRole('link').all())assert.match(await link.getAttribute('href'),/maps\?q=\d+\.\d+,-\d+\.\d+$/);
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
