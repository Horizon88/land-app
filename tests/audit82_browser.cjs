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
      await page.goto('https://land.test/snowrecon_us/audit82/index.html');
      await page.waitForSelector('article');
      assert.equal(await page.locator('article').count(),18);
      const card=page.locator('article').first();
      const text=await card.innerText();
      assert(text.includes('Getting there'));
      for(const b of ['Keep','Pass','Pin'])await card.getByText(b,{exact:true}).click();
      await page.waitForURL(/#regional~/);
      await page.reload();
      await page.waitForSelector('article.pinned');
      assert.equal(await page.locator('article.pinned button[aria-pressed=true]').innerText(),'Pass');
      for(const value of ['original','audit','regional']){
        await page.selectOption('#view',value);
        await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      }
      await page.selectOption('#view','audit');
      await page.click('#last');
      const tail=await page.locator('article').evaluateAll(cards=>cards.map(c=>[c.id,c.querySelector('b').innerText,c.querySelector('p').innerText,c.querySelectorAll('button').length]));
      const excluded='not a lead: resort or club land';
      assert.equal(tail.length,18);
      assert(tail.slice(0,-5).every(r=>r[1]!==excluded));
      assert(tail.slice(-5).every(r=>r[1]===excluded && /Yellowstone Club|Madison pair/.test(r[2]) && !r[3]));
      assert(tail.slice(-5).some(r=>r[0]==='audit~25042535101010000+25042536101010000'));
      assert.equal(tail.slice(-5).filter(r=>r[0].includes('25033610101010000')).length,4);
      await page.fill('#q','MT-U08');
      assert.equal(await page.locator('article').count(),1);
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
