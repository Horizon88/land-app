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
      await page.goto('https://land.test/snowrecon_us/id83/index.html');
      await page.waitForSelector('article');
      assert.equal(await page.locator('article').count(),6);
      const last=page.locator('article').last();
      assert.equal(await last.getAttribute('id'),'RP38N14E270010A');
      assert.match(await last.innerText(),/Not a lead: resort or club land/);
      assert.match(await last.innerText(),/2.030029296875/);
      const card=page.locator('article').first();
      assert((await card.innerText()).includes('1.72802734375'));
      for(const choice of ['Keep','Pass']){
        await card.getByText(choice,{exact:true}).click();
        await card.getByText('Pin',{exact:true}).click();
        await page.reload();
        await page.waitForSelector('article.pinned');
        assert.equal(await page.locator('article.pinned button[aria-pressed=true]').innerText(),choice);
      }
      await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
      assert.equal(await page.locator('svg').count(),6);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert.doesNotMatch(await page.locator('main').innerText(),/undefined|NaN/);
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
