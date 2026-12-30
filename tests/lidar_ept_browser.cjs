const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const data=require('../docs/snowrecon_us/lidar-ept.json');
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
      let checked=0;
      for(const [id,entry] of Object.entries(data)){
        // #427 carries the Lewis card. Test it when its deck is installed.
        if(id.startsWith('FSE-289-WA-')&&!fs.existsSync(path.resolve(root,'snowrecon_us/fs-edge/wa-south.json')))continue;
        checked++;
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+(id.startsWith('PNW-')?'pnw-sweep':id.startsWith('WEC-')?'warners-east-cascades':id.startsWith('OBW')?'owner-blocks':id.startsWith('NV-')?'nevada':id.startsWith('R2-')?'r2-shadow':'fs-edge'),{waitUntil:'domcontentloaded'});
        await page.getByText(entry[0]).first().waitFor({timeout:15000});
        for(const line of entry)assert.ok((await page.innerText('body')).includes(line),id);
        assert.ok((await page.innerText('.snow-progress')).includes(id));
        for(const control of ['triKeep','triSkip','snowPinBtn'])assert.ok(await page.locator('#'+control).isVisible());
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      }
      assert.deepEqual(errors,[]);
      console.log(width,checked,'lidar evidence checks OK');
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
