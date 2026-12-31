const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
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
      const visit=async id=>{
        await page.goto('about:blank');
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-warners-east-cascades',{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),id);
        assert.match(await page.innerText('.land-lidar'),/DOGAMI 3 ft lidar/);
        const evidence=await page.innerText('[data-us-gap]');
        assert.match(evidence,/Same recorded entity/);
        assert.match(evidence,/1790\.0899658203125/);
        assert.doesNotMatch(evidence,/Common ownership unknown/);
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      };
      const single='WEC-41017-1710000000103', pair='WEC-41017-1710000000101-1710000000103';
      await visit(pair);
      assert.ok((await page.innerText('body')).includes('9.229808698154741'));
      await visit(single);
      assert.ok((await page.innerText('body')).includes('0.0686039786242305'));
      await page.click('#snowPinBtn');
      await page.click('#snowMap');
      await page.fill('.snow-pin-input','Check access');
      await page.click('.snow-pin-save');
      await page.click('#triKeep');
      await visit(single);
      await page.waitForSelector('.snow-pin');
      assert.match(await page.innerText('.snow-progress'),/Kept/);
      await page.click('.snow-pin');
      assert.equal(await page.innerText('.snow-pin-text'),'Check access');
      await page.click('#triSkip');
      await visit(single);
      assert.match(await page.innerText('.snow-progress'),/Passed/);
      await page.waitForSelector('.snow-pin');
      console.log(width,'Deschutes headers, keep, pass and saved pin OK');
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
