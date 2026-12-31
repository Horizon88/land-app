const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const cards=require('../docs/snowrecon_us/easement-labels/cards.json');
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
          if(u.pathname.includes("easement-labels")) errors.push(u.pathname);
          return route.fulfill({status:404});
        }
        return route.fulfill({path:file});
      });
      for(const id of [...Object.keys(require('../docs/snowrecon_us/top-leads/cards.json')),
        'MT-4794AFC2C63919B1','ASM-MT-BC680900DA48F490','FSE-13-MT-E35FD609B5C6C5D3',
        'FSE-12-MT-E0EBF246D0D6F66C','FSE-19-MT-5C0A3CA49977601A','FSE-41-MT-8D1F445629539F15']){
        const record=cards[id];
        const tab=id.startsWith('ASM-')?'mtidwy-assemblies':id.startsWith('MT-')?'central-mt':id.startsWith('UT-')?'utah':id.startsWith('NV-')?'nevada':'fs-edge';
        console.log(width,id);
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        const panel=page.locator('[data-easement-label]');
        await panel.waitFor({timeout:12000});
        assert.equal(await panel.getAttribute('data-easement-label'),id);
        if(record.length>1) await panel.locator('summary').click();
        const text=await panel.innerText();
        for(const line of record)assert.ok(text.includes(line),line);
        if(id.startsWith('FSE-40-')||id.startsWith('UT-SUMMIT-'))
          assert.ok(!(await page.innerText('#triageCard')).includes('Mapped easement share 0.00%'));
        for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
