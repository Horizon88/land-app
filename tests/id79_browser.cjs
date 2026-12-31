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
      await page.goto('https://land.test/snowrecon_us/id79/index.html');
      await page.waitForSelector('article');
      assert.equal(await page.locator('article').count(),10);
      const card=page.locator('article').first();
      const text=await card.innerText();
      for(const label of ['discretion review: 0.04736328125 m short','149.95263671875','Exposure above return'])assert(text.includes(label));
      await card.getByText('Keep',{exact:true}).click();
      await card.getByText('Pass',{exact:true}).click();
      await card.locator('a').click();
      await page.waitForURL(/index.html#43N/);
      await page.reload();
      await page.waitForSelector('article.pinned');
      assert.equal(await page.locator('article.pinned button[aria-pressed=true]').innerText(),'Pass');
      await page.locator('#county').selectOption('Benewah');
      assert((await card.innerText()).includes('0.985595703125 m short'));
      await page.locator('#county').selectOption('');
      await page.locator('#group').selectOption('rest');
      assert((await card.innerText()).includes('Held · boundary'));
      await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
