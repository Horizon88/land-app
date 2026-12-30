const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const cards=require('../docs/snowrecon_us/lidar-mtwy.json');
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
      for(const [id,tab] of [['CW-MT-06060103101010000','clearwater'],['CW-MT-06090614101010000','clearwater'],['HG-WY-30142030001000','wy-sweep'],['W2-MT-06025613101010000','west-us'],['R2-MT-43159405101010000','r2-shadow']]){
        const check=cards[id];
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        await page.waitForFunction(id=>document.querySelector('.snow-progress')?.innerText.includes(id),id);
        await page.waitForSelector('#mtwyAudit:visible');
        const line=await page.innerText('#mtwyAudit');
        assert.ok(line.includes('diagnostic only'));
        if(check.status==='no_lidar') assert.ok(line.includes('10 m retained'));
        else {
          assert.ok(line.includes(check.return_m+' m return'));
          if(check.status==='weakened') assert.ok(line.includes('discretion only'));
          if(check.road) assert.ok(line.includes('private cat route to mapped road'));
          if(check.return_margin_m<0) assert.ok(line.includes(Math.abs(check.return_margin_m)+' m'));
        }
        for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
        console.log(width,id,line);
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
