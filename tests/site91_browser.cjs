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
      await page.goto('https://land.test/snowrecon_us/site91/index.html');
      await page.waitForSelector('article');
      assert.equal(await page.locator('article').count(),5);
      for (const card of await page.locator('article').all()){
        const text=await card.innerText();
        assert(text.includes('STEEP TERRAIN REVIEW'));
        assert(text.includes('Getting there'));
      }
      assert.equal(await page.locator('#attempts details').count(),15);
      assert.equal((await page.locator('#excluded').textContent()).split('not a lead: resort or club land').length-1,20);
      assert(!(await page.locator('#attempts').innerText()).includes('not a lead: resort or club land'));
      for(const href of await page.locator('a').evaluateAll(links=>links.map(a=>a.href))){
        assert(fs.existsSync(path.join(root,new URL(href).pathname)),href);
      }
      for(const selector of ['header','#lot-25069429101010000','#lot-25059905101010000']){
        const copy=await page.locator(selector).innerText();
        for(const text of ['no upper terrain','6 stations (2013.82 m','7 stations (1946.95 m','190.15 m','25059905101010000','capacity','easement'])assert(copy.includes(text),text);
        assert(!copy.includes('PREFERRED'));
      }
      const card=page.locator('article').first();
      assert.equal(await page.locator("article svg polyline").count(),10);
      for(const b of ['Keep','Pass','Pin'])await card.getByText(b,{exact:true}).click();
      await page.waitForURL(/#lot-25069429101010000/);
      await page.reload();
      await page.waitForSelector('article.pinned');
      assert.equal(await page.locator('article.pinned button[aria-pressed=true]').innerText(),'Pass');
      await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert(!(await page.locator('main').innerText()).includes('undefined'));
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
