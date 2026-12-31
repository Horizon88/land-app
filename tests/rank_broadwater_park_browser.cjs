const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const data=require('../docs/snowrecon_us/rank-broadwater-park.json');
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try {
    for(const width of [390,1280]){
      const page=await browser.newPage({viewport:{width,height:850}});
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('**/*',route=>{
        const u=new URL(route.request().url());
        if(u.origin!=='https://land.test') return route.abort();
        if(u.pathname==='/data/snowrecon_us_r2_route_detail.json')
          return route.fulfill({path:path.resolve('data/snowrecon_us_r2_route_detail.json')});
        const file=path.resolve(root,'.'+u.pathname);
        if(!file.startsWith(root+path.sep)||!fs.existsSync(file)){
          errors.push(u.pathname);
          return route.fulfill({status:404});
        }
        return route.fulfill({path:file});
      });
      for(const [id,card] of Object.entries(data)){
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+card.tab,{waitUntil:'domcontentloaded'});
        const panel=page.locator('[data-rank-edge]');
        await panel.locator('summary').click({timeout:15000});
        const text=await panel.innerText();
        for(const line of [...card.lines,...card.comparisons])assert.ok(text.includes(line),line);
        assert.ok((await page.innerText('.snow-progress')).includes(id));
        for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
        await page.click('#snowPinBtn');
        await page.click('#snowMap');
        await page.fill('.snow-pin-input','Check the route');
        await page.click('.snow-pin-save');
        await page.click('#triKeep');
        await page.reload({waitUntil:'domcontentloaded'});
        await page.waitForSelector('.snow-pin');
        assert.match(await page.innerText('.snow-progress'),/Kept/);
        await page.click('.snow-pin');
        assert.equal(await page.innerText('.snow-pin-text'),'Check the route');
        await page.click('#triSkip');
        await page.reload({waitUntil:'domcontentloaded'});
        await panel.waitFor();
        assert.match(await page.innerText('.snow-progress'),/Passed/);
      }
      console.log(width,'Broadwater and Park forest-edge comparison, pins and decisions OK');
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
