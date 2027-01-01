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
      await page.goto('https://land.test/snowrecon_us/sweetgrass-result/index.html');
      assert(await page.locator('img').evaluate(img=>img.complete&&img.naturalWidth>0));
      await page.locator('summary').click();
      assert.equal(await page.locator('details tr').count(),19);
      for(const href of await page.locator('a').evaluateAll(links=>links.map(a=>a.href))){
        const u=new URL(href);
        if(u.hostname==='land.test')assert(fs.existsSync(path.join(root,u.pathname)),href);
      }
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert.match(await page.locator('main p').last().innerText(),/Verdict — hold/);
      assert.doesNotMatch(await page.locator('main').innerText(),/pass|lead/i);
      assert.deepEqual(errors,[]);
      await page.evaluate(()=>window.scrollTo(0,0));
      await page.screenshot({path:'/tmp/sg95-'+width+'.png'});
      console.log(width,'OK');
      await page.close();
    }
  } finally {await browser.close()}
})();
