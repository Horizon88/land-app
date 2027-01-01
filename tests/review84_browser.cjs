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
      await page.goto('https://land.test/snowrecon_us/review84/index.html');
      await page.waitForSelector('article');
      assert.equal(await page.locator('article').count(),18);
      const card=page.locator('article').first();
      const text=await card.innerText();
      assert(text.includes('Getting there'));
      for(const b of ['Keep','Pass','Pin'])await card.getByText(b,{exact:true}).click();
      await page.waitForURL(/#comparison~/);
      await page.reload();
      await page.waitForSelector('article.pinned');
      assert.equal(await page.locator('article.pinned button[aria-pressed=true]').innerText(),'Pass');
      assert((await card.innerText()).includes('139.2060153968614'));
      for(const value of ['comparison','grass','land','missing','field']){
        await page.selectOption('#view',value);
        await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
        assert((await page.locator('article').first().innerText()).includes('Getting there'));
      }
      await page.selectOption('#view','grass');
      await page.fill('#q','40111720401010000');
      assert((await page.locator('article').first().innerText()).includes('442.446533203125'));
      for(const area of [page.locator('#summary'),page.locator('article').first()]){
        assert((await area.innerText()).includes('40111720401010000 · built on / high assessed value'));
      }
      await page.selectOption('#view','missing');
      await page.fill('#q','MT-U08');
      assert.equal(await page.locator('article').count(),1);
      assert((await page.locator('article').innerText()).includes('13117733101040000'));
      assert.equal(await page.locator('#excluded strong').filter({hasText:'not a lead: resort or club land'}).count(),4);
      assert.equal(await page.locator('#excluded button').count(),0);
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
