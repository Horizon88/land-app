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
      await page.goto('https://land.test/snowrecon_us/site93/index.html');
      await page.waitForSelector('svg polyline');
      await page.waitForSelector('#rows p',{state:'attached'});
      assert.equal(await page.locator('#rows p').count(),26);
      assert.equal(await page.locator('svg polyline').count(),2);
      assert((await page.locator('#park').innerText()).includes('2.1502685546875 m under 150 m'));
      assert((await page.locator('#madison').innerText()).includes('centroid'));
      for(const href of await page.locator('a').evaluateAll(links=>links.map(a=>a.href)))assert(fs.existsSync(path.join(root,new URL(href).pathname)),href);
      for(const id of ['park','grass','madison']){
        const card=page.locator('#'+id);
        for(const label of ['Keep','Pass','Pin'])await card.getByRole('button',{name:label}).click();
        await page.waitForURL('**/index.html#'+id);
        await page.reload();
        assert.equal(await card.locator('[aria-pressed=true]').innerText(),'Pass');
      }
      await page.waitForSelector('#rows p',{state:'attached'});
      await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert(!(await page.locator('main').innerText()).includes('undefined'));
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
