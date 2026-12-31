const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');

(async()=>{
  const {default:cards}=await import('../docs/snowrecon_us/rule10-us34/cards.js');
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
          if(u.pathname.includes("rule10-us34")) errors.push(u.pathname);
          return route.fulfill({status:404});
        }
        return route.fulfill({path:file});
      });
      for(const [id,record] of Object.entries(cards)){
        const tab=id.startsWith('NV-')?'nevada':'warners-east-cascades';
        console.log(width,id);
        await page.goto('https://land.test/index.html?plot='+id+'#snowrecon-'+tab,{waitUntil:'domcontentloaded'});
        const panel=page.locator('[data-rule10-us34]');
        await panel.waitFor({timeout:12000});
        assert.equal(await panel.getAttribute('data-rule10-us34'),id);
        assert.match(await panel.innerText(),/Resort or club check · unresolved/);
        await panel.locator('summary').click();
        const text=await panel.innerText();
        for(const lot of Object.keys(record.lots))assert.ok(text.includes(lot),lot);
        assert.ok(text.includes('OpenStreetMap only'));
        assert.ok(text.includes('USFS special-use'));
        if(id.startsWith('NV-')) {
          assert.ok(text.includes('3 built-on flags'));
          assert.equal(await panel.locator('a[href$=".png"]').count(),3);
          assert.ok(text.includes('needs field check'));
          assert.ok(text.includes('NAIP 2024-09-24'));
          assert.ok(text.includes('class median unavailable'));
        } else {
          assert.ok(text.includes('2 assessment reviews'));
          assert.ok(text.includes('county class median per hectare'));
        }
        if(id.startsWith('WEC-')) for(const lot of ['1610000001011','1710000000101'])
          assert.ok(text.includes(lot+' · high assessed value, review improvements'));
        for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      await page.goto('https://land.test/index.html?plot=FSE-28-MT-BC5A753D7453A623#snowrecon-fs-edge',{waitUntil:'domcontentloaded'});
      const evidence=page.locator('[data-us-gap]').filter({hasText:'Jefferson'});
      await evidence.waitFor({timeout:12000});
      assert.match(await evidence.innerText(),/Same-project control/);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
