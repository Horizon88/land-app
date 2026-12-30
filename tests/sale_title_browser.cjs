const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const minerals=require('../docs/snowrecon_us/subsurface.json');
const cards=require('../docs/snowrecon_us/sale-title.json');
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
      for(const [tab,id] of [
        ['owner-blocks','MB-49025805301010000-49025808401010000-49025817101010000'],
        ['fs-edge','FSE-19-MT-5C0A3CA49977601A'],
        ['owner-blocks','OBW-WA-1FC4FB98C61C6AB4'],
        ['clearwater','CW-ID-RP37N05E120001'],
        ['carson','NV-WASHOE-12601060--13001009'],
        ['central-mt','MT-4794AFC2C63919B1'],
        ['fs-edge','FSE-34-MT-26204E9DEC3F3986'],
        ['utah','UT-CACHE-17-006-0005'],
        ['owner-blocks','OBW-ID-F31914889A127C51'],
      ]){
        console.log(width,id);
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        await page.waitForSelector('[data-sale-title]',{timeout:12000});
        assert.ok((await page.innerText('.snow-progress')).includes(id));
        const text=await page.innerText('[data-sale-title]');
        assert.ok(text.includes("Minerals:"));
        for(const line of [...(cards[id]||[]),...minerals[id]]) assert.ok(text.includes(line),line);
        assert.ok((await page.locator('[data-sale-title] a').getAttribute('href')).endsWith(id+'.title.json'));
        for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
