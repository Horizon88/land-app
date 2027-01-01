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
      await page.goto('https://land.test/snowrecon_us/queue113/index.html');
      await page.waitForSelector('article:visible');
      assert.equal(await page.locator('article:visible').count(),28);
      const card=page.locator('article:visible').first();
      assert.match(await card.innerText(),/RANK 15/);
      for(const choice of ['Keep','Pass']){
        await card.getByText(choice,{exact:true}).click();
        await card.getByText('Pin',{exact:true}).click();
        await page.reload();
        await page.waitForSelector('article.pinned');
        assert.equal(await page.locator('article.pinned button[aria-pressed=true]').innerText(),choice);
      }
      await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
      await page.locator('select:not(#region)').selectOption('saved');
      assert.equal(await page.locator('article:visible').count(),1);
      await page.locator('select:not(#region)').selectOption('all');
      assert.equal(await page.locator('#montana tbody tr').count(),42);
      await page.locator('#region').selectOption('queued');
      assert.equal(await page.locator('#montana tbody tr:visible').count(),6);
      await page.locator('#region').selectOption('done');
      assert.equal(await page.locator('#montana tbody tr:visible').count(),28);
      assert.match(await page.locator('#montana tbody tr:visible').first().innerText(),/done/);
      await page.locator('#region').selectOption('');
      await page.locator('#region').selectOption('excluded');
      assert.equal(await page.locator('#montana tbody tr:visible').count(),8);
      assert.match(await card.innerText(),/185.91955021579315/);
      assert.equal(await page.locator('[data-group=qualified]').count(),16);
      assert.equal(await page.locator('[data-group=no_R0_floor]').count(),12);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert.doesNotMatch(await page.locator('body').innerText(),/undefined|NaN/);
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
