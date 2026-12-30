const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve('docs');
const audit=require('../docs/snowrecon_us/sweetgrass/close.json');
const data=require('../docs/snowrecon_us/sweetgrass/sweetgrass.json');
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
      await page.goto('https://land.test/index.html?plot='+data.base_id+'#snowrecon-central-mt',{waitUntil:'domcontentloaded'});
      await page.waitForSelector('#sweetGrass select');
      assert.equal(await page.locator('#sweetGrass option').count(),9);
      const landChecks=async()=>{
        const check=await page.innerText('[data-sg-close]');
        for(const s of ['Recommended road layout · Base + East','442.446533203125 m','5.316185817208832 days',
          'Base + East + South','5.65356255232333 days','Steep terrain review · Base + North + East',
          '482.558837890625 m','5.068206391103926 days','212.82337649086293 m','SER-25-2022-0004','22.86 km','0.05228%','12 neighbours and 28 lidar comparisons']) assert.ok(check.includes(s),s);
        const text=await page.innerText('#sweetGrass');
        for(const value of ['Owner type · Private','same recorded owner on all five lots','project 56687',
          'base transfer unverified','easement terms unverified','Recording unverified','no mapped easement overlap',
          'Winter road access · unknown','Sale status · unknown']) assert.ok(text.includes(value),value);
        for(const url of [data.sources.exchange,...Object.values(data.sources.easements)])
          assert.equal(await page.locator('#sweetGrass a[href="'+url+'"]').count(),1);
      };
      await landChecks();
      for(const [id,row] of Object.entries(data.rows)){
        await page.selectOption('#sweetGrass select',id);
        const text=await page.textContent('#sweetGrass');
        assert.ok(text.includes(String(row.return_m)));
        assert.ok(text.includes(id==='base'?'Clears R0':audit.layouts[id]?.status==='confirmed_with_steep_review'?data.card.tier:'Fails R0'));
        assert.ok((await page.innerText('.snow-progress')).includes(data.base_id));
        assert.ok(await page.locator('.sg-return').count());
        assert.ok(await page.locator('.sg-lot').count()>=5);
        assert.ok(await page.locator('.sg-strip').count()>=4);
        if(row.descent) {
          assert.ok(text.includes(String(row.descent.vertical_m)));
          assert.ok(await page.locator('.sg-into-base').count());
        }
        if(id==='base-west'){
          assert.ok(await page.locator('.sg-overhead').count());
          assert.ok(text.includes('2N 12E §06'));
        }
        assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
      }
      for(const button of ['triKeep','triSkip','snowPinBtn']) assert.ok(await page.locator('#'+button).isVisible());
      await page.goto('https://land.test/index.html?plot='+data.card.snowrecon_id+'#snowrecon-central-mt',{waitUntil:'domcontentloaded'});
      await page.waitForSelector('.sg-cat',{state:'attached'});
      assert.equal(await page.inputValue('#sweetGrass select'),data.card.sweetGrass);
      assert.ok((await page.innerText('.snow-progress')).includes(data.card.snowrecon_id));
      await landChecks();
      const body=await page.innerText('body');
      for(const value of [data.card.tier,'100.97 m','January 2022','Recording unverified','50.33%','11.13%']) assert.ok(body.includes(value),value);
      for(const path of ['sg-loop','sg-return','sg-into-base','sg-overhead']) assert.ok(await page.locator('.'+path).count());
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
      await page.waitForSelector('#sweetGrass select');
      assert.match(await page.innerText('.snow-progress'),/Passed/);
      console.log(width,'nine configurations, cross-lot descents, exposure and base controls OK');
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
