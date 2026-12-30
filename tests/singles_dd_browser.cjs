const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const cards=require('../docs/snowrecon_us/singles-dd/cards.json');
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
          if(u.pathname.includes("singles-dd")) errors.push(u.pathname);
          return route.fulfill({status:404});
        }
        return route.fulfill({path:file});
      });
      for(const [id,record] of Object.entries(cards)){
        const tab=id.startsWith('NV-')?'nevada':id.startsWith('UT-')?'utah':id.startsWith('OBW-')?'owner-blocks':'fs-edge';
        console.log(width,id);
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        await page.waitForSelector('[data-singles-dd]',{timeout:12000});
        assert.equal(await page.locator('[data-singles-dd]').count(),record.length);
        for (const option of record) {
          const panel=page.locator('[data-singles-dd="'+option.key+'"]');
          const text=await panel.innerText();
          assert.ok(text.includes(option.heading));
          for(const line of option.lines)assert.ok(text.includes(line),line);
          assert.ok((await panel.locator('a').getAttribute('href')).endsWith(option.key+'.json'));
        }
        if(id.startsWith('OBW-'))await page.waitForSelector('[data-handoff-dd]');
        for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
