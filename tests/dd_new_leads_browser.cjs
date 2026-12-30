const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const cards=require('../docs/snowrecon_us/dd-new-leads.json');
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
      for(const [id,entry] of Object.entries(cards)){
        const tab=id.startsWith('OBW-')?'owner-blocks':id.startsWith('CW-')?'clearwater':id.startsWith('R2-')?'r2-shadow':
          id.startsWith('ASM-')?'mtidwy-assemblies':id.startsWith('W2-')?'west-us':
          ['MT-510D28D0A6A517B8','MT-4794AFC2C63919B1'].includes(id)?'central-mt':'swan-bigbelt';
        console.log(width,id,tab);
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        await page.waitForSelector('[data-dd-new]',{timeout:8000});
        assert.ok((await page.innerText('.snow-progress')).includes(id));
        const text=await page.innerText('[data-dd-new]');
        for(const line of entry.lines) assert.ok(text.includes(line),line);

        assert.equal(await page.locator('[data-dd-new] a').getAttribute('href'),'https://github.com/Horizon88/land-app/blob/main/data/snowrecon_us_due_diligence/'+id+'.json');
        for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
