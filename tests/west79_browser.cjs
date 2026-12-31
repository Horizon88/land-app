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
      await page.goto('https://land.test/snowrecon_us/west79/index.html');
      await page.waitForSelector('article');
      assert.equal(await page.locator('section article').count(),29);
      assert.equal(await page.locator('section').first().locator('article').count(),4);
      await page.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));
      const text=await page.locator('body').innerText();
      for (const s of ['125.76123046875','-4.98779296875','Getting there','high value yes','avalanche exposure','7205.674837021686']) assert(text.includes(s),s);
      assert((await page.locator('article').last().innerText()).includes('not a lead: resort or club land'));
      await page.locator('article a').first().click();
      assert(page.url().includes('#MT-'));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert.deepEqual(errors,[]);
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
