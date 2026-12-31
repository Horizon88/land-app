const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const data=require('../docs/snowrecon_us/broadwater5.json');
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
      for(const [pid,note] of Object.entries(data.published)){
        await page.goto('https://land.test/index.html?plot='+pid+'#snowrecon-owner-blocks',{waitUntil:'domcontentloaded'});
        const body=await page.locator('[data-broadwater5-note]').innerText({timeout:12000});
        assert.ok(body.includes(note)&&body.includes(data.explanation));
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      }
      {
        const {site:id,lines}=data;
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-swan-bigbelt',{waitUntil:'domcontentloaded'});
        await page.getByText(/Broadwater alternative/).first().waitFor({timeout:10000});
        const panel=page.locator('[data-broadwater5]');
        await panel.locator('summary').click();
        const body=await panel.innerText();
        for(const layout of data.comparisons)assert.ok(body.includes(layout),layout);
        for(const line of [...lines,...Object.values(data.published),data.explanation,data.eastern]) assert.ok(body.includes(line),line);
        assert.ok((await page.innerText('.snow-progress')).includes(id));
        for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      }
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
      await page.getByText(/Broadwater alternative/).first().waitFor();
      assert.match(await page.innerText('.snow-progress'),/Passed/);
      console.log(width,'Broadwater forest-edge comparison, pins and decisions OK');
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
